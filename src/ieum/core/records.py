"""참가자 통합 기록: 행사별 명단, 설문, 후속 연락 기록을 사람 단위로 합칩니다.

사람을 구분하는 키는 이메일입니다. 명단에 동명이인이 10쌍 넘게 있으므로 이름으로는 합치지 않습니다.
후속 연락 기록에는 이메일이 없어서 (이름, 회사 키)로 찾습니다.
"""

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from ieum.connectors import customer_files as ingest
from ieum.connectors.customer_files import company_key
from ieum.settings import DATA_DIR, question_map, rules


@dataclass
class Attendance:
    event_id: str
    attended: bool
    question: str | None
    question_id: str | None


@dataclass
class SurveyAnswer:
    event_id: str
    responded_on: date | None
    satisfaction: int
    usefulness: int
    recommend: int
    helpful_part: str | None
    wanted_topic: str | None
    adoption: str | None
    wants_contact: bool


@dataclass
class Contact:
    event_id: str
    contacted_on: date | None
    method: str
    memo: str
    result: str


REQUEST_LABELS = {"quote": "견적 요청", "brochure": "소개서 요청", "meeting": "미팅 요청"}


@dataclass
class StaffNote:
    event_id: str
    created_on: date
    staff: str
    note: str
    follow_up: bool
    request: str | None = None      # 메모에서 찾은 명시적 요청: quote | brochure | meeting
    evidence: str | None = None     # 그 판단의 근거가 된 메모 속 문구


@dataclass
class Person:
    email: str
    name: str
    company: str
    company_key: str
    title: str
    audience: str | None
    consent: bool
    attendances: list[Attendance] = field(default_factory=list)
    surveys: list[SurveyAnswer] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)
    declared_interests: list[str] = field(default_factory=list)  # 표준 신청 양식에서 직접 고른 관심 주제
    consent_sales: bool | None = None                            # 영업 담당 연락 동의 (기존 명단에는 없음)
    staff_notes: list[StaffNote] = field(default_factory=list)

    @property
    def attended_events(self) -> list[str]:
        return [a.event_id for a in self.attendances if a.attended]

    @property
    def question_ids(self) -> list[str]:
        return [a.question_id for a in self.attendances if a.question_id]

    @property
    def interests(self) -> list[str]:
        """관심 주제. 사전 질문의 주제, 신청 양식에서 고른 주제, 설문에서 듣고 싶다고 한 주제 순."""
        topics = {q["id"]: q["topic"] for q in question_map()}
        ordered = [topics[qid] for qid in self.question_ids]
        ordered += self.declared_interests
        ordered += [s.wanted_topic for s in self.surveys if s.wanted_topic]
        return list(dict.fromkeys(ordered))

    @property
    def wants_contact(self) -> bool:
        return any(s.wants_contact for s in self.surveys)

    def attendance_for(self, event_id: str) -> Attendance | None:
        return next((a for a in self.attendances if a.event_id == event_id), None)


def audience_for(title: str | None) -> str | None:
    if not title:
        return None
    for rule in rules()["audience_by_title"]:
        if any(word in title for word in rule["match"]):
            return rule["audience"]
    return None


def question_id_for(text: str | None, triage: dict[str, str] | None = None) -> str | None:
    """질문 원문 → 19종 id. 원문이 그대로 같으면 바로, 아니면 질문 분류 에이전트가 확정한 결과(triage)를 씁니다."""
    if not text:
        return None
    text = text.strip()
    exact = next((q["id"] for q in question_map() if q["text"] == text), None)
    return exact or (triage or {}).get(text)


@dataclass
class Registry:
    events: pd.DataFrame
    articles: pd.DataFrame
    people: dict[str, Person]
    unidentified_survey: pd.DataFrame
    unmatched_contacts: pd.DataFrame
    accounts: dict[str, list[Person]] = field(default_factory=dict)  # 회사 키 → 그 회사의 연락처

    def __post_init__(self):
        self._events = {r["event_id"]: r for r in self.events.to_dict("records")}
        self._articles = {r["article_no"]: r for r in self.articles.to_dict("records")}
        if not self.accounts:
            for p in self.people.values():
                self.accounts.setdefault(p.company_key, []).append(p)

    def event(self, event_id: str) -> dict:
        return dict(self._events[event_id])

    def article(self, no: int) -> dict:
        return dict(self._articles[int(no)])

    def participants(self, event_id: str) -> list[Person]:
        return [p for p in self.people.values() if p.attendance_for(event_id)]


def upcoming_events() -> pd.DataFrame:
    """예정 행사 (config/upcoming_events.yaml). 표준 신청 양식과 QR 체크인으로 운영합니다."""
    import yaml
    from ieum.settings import CONFIG_DIR
    path = CONFIG_DIR / "upcoming_events.yaml"
    items = yaml.safe_load(path.read_text(encoding="utf-8"))["events"] if path.exists() else []
    return pd.DataFrame([{
        "event_id": e["event_id"], "event_name": e["event_name"], "event_date": pd.Timestamp(e["event_date"]).date(),
        "event_type": e["event_type"], "applied": 0, "attended": 0, "thanks_sent_on": None, "survey_count": 0,
        "note": None, "demo": bool(e.get("demo")), "form": True} for e in items])


def build_registry(data_dir=DATA_DIR, form: dict | None = None) -> Registry:
    """form: 표준 신청 양식 데이터 {"registrations": [...], "notes": [...]} (store에서 읽어 넘김)."""
    rosters = ingest.load_rosters(data_dir)
    events = ingest.load_events(data_dir).assign(demo=False, form=False)
    upcoming = upcoming_events()
    form = form or {"registrations": [], "notes": []}
    if len(upcoming):
        for col, fn in (("applied", lambda e: True), ("attended", lambda r: r["checked_in_at"])):
            upcoming[col] = [sum(1 for r in form["registrations"] if r["event_id"] == eid and fn(r))
                             for eid in upcoming["event_id"]]
        events = pd.concat([events, upcoming], ignore_index=True)
    rosters = rosters.merge(events[["event_id", "event_date"]], on="event_id")
    people: dict[str, Person] = {}
    # 가장 최근 명단의 소속과 직함을 대표값으로 씁니다.
    for row in rosters.sort_values("event_date").itertuples():
        person = people.get(row.email)
        if person is None:
            person = people[row.email] = Person(
                email=row.email, name=row.name, company=row.company, company_key=row.company_key,
                title=row.title, audience=None, consent=row.consent)
        person.company, person.title = row.company, row.title
        person.consent = row.consent  # 자료설명서: 같은 사람의 동의 값은 모든 명단에서 같음
        person.attendances.append(Attendance(
            row.event_id, row.attended, row.question, question_id_for(row.question)))
    for person in people.values():
        person.audience = audience_for(person.title)

    # 표준 신청 양식: 직접 고른 값(직무, 관심 주제, 동의)이 명단에서 추정한 값보다 우선합니다.
    event_dates = dict(zip(events["event_id"], events["event_date"]))
    for r in sorted(form["registrations"], key=lambda r: event_dates.get(r["event_id"])):
        person = people.get(r["email"])
        if person is None:
            person = people[r["email"]] = Person(
                email=r["email"], name=r["name"], company=r["company"], company_key=company_key(r["company"]),
                title=r["title"] or "", audience=None, consent=r["consent_marketing"])
        person.name, person.company, person.company_key = r["name"], r["company"], company_key(r["company"])
        if r["title"]:
            person.title = r["title"]
        # 신청 시스템이 직무를 보내 주면 그 값을, 없으면 직함에서 추정합니다.
        person.audience = r["role"] or audience_for(person.title) or person.audience
        person.consent, person.consent_sales = r["consent_marketing"], r["consent_sales"]
        person.declared_interests = list(dict.fromkeys(person.declared_interests + r["interests"]))
        person.attendances = [a for a in person.attendances if a.event_id != r["event_id"]]
        person.attendances.append(Attendance(r["event_id"], bool(r["checked_in_at"]), r["question"],
                                             question_id_for(r["question"], form.get("triage"))))
    for n in form["notes"]:
        if n["email"] in people:
            people[n["email"]].staff_notes.append(StaffNote(
                n["event_id"], date.fromisoformat(n["created_at"][:10]), n["staff"], n["note"], n["follow_up"],
                n.get("request"), n.get("evidence")))

    survey = ingest.load_survey(data_dir)
    identified = survey["email"].isin(people.keys())
    for row in survey[identified].itertuples():
        people[row.email].surveys.append(SurveyAnswer(
            row.event_id, row.responded_on, row.satisfaction, row.usefulness, row.recommend,
            row.helpful_part, row.wanted_topic, row.adoption, row.wants_contact))

    contacts = ingest.load_contacts(data_dir)
    by_name_company = {(p.name, p.company_key): p for p in people.values()}
    matched = []
    for row in contacts.itertuples():
        person = by_name_company.get((row.name, row.company_key))
        matched.append(person is not None)
        if person:
            person.contacts.append(Contact(row.event_id, row.contacted_on, row.method, row.memo, row.result))

    return Registry(
        events=events,
        articles=ingest.load_articles(data_dir),
        people=people,
        unidentified_survey=survey[~identified].reset_index(drop=True),
        unmatched_contacts=contacts[[not m for m in matched]].reset_index(drop=True),
    )


def to_frame(registry: Registry) -> pd.DataFrame:
    """통합 기록을 한 사람 한 줄의 표로 펼칩니다 (산출물 2: 통합 참가자 기록)."""
    rows = []
    for p in sorted(registry.people.values(), key=lambda p: (p.company_key, p.name)):
        rows.append({
            "이메일": p.email, "이름": p.name, "회사": p.company, "직함": p.title,
            "대상 독자": p.audience or "", "수신 동의": "동의" if p.consent else "미동의",
            "신청 행사": ", ".join(a.event_id for a in p.attendances),
            "참석 행사": ", ".join(p.attended_events),
            "참석 횟수": len(p.attended_events),
            "사전 질문": " / ".join(dict.fromkeys(a.question for a in p.attendances if a.question)),
            "관심 주제": ", ".join(p.interests),
            "설문 응답": len(p.surveys),
            "도입 검토": ", ".join(s.adoption for s in p.surveys if s.adoption),
            "연락 희망": "예" if p.wants_contact else "",
            "후속 연락": " / ".join(f"{c.contacted_on} {c.method}: {c.result}" for c in p.contacts),
        })
    return pd.DataFrame(rows)
