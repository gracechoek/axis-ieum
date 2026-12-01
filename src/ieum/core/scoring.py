"""리드 점수와 생애주기 단계.

점수는 기준일(as_of)까지 일어난 신호만으로 계산합니다. 나중 행사의 참석이나 나중에 들어온 설문을
미리 세지 않습니다. 모든 점수는 근거(breakdown)와 함께 나가므로 영업 담당이 "왜 이 사람인지"를 바로 봅니다.
"""

from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

import yaml

from ieum.settings import CONFIG_DIR
from ieum.core.records import Person, Registry

_ONSITE_REQUEST = ("견적", "소개서")


@lru_cache
def model() -> dict:
    return yaml.safe_load((CONFIG_DIR / "scoring.yaml").read_text(encoding="utf-8"))


@dataclass
class Signal:
    label: str
    points: int
    kind: str  # fit | engagement | trigger


@dataclass
class LeadScore:
    email: str
    total: int
    fit: int
    engagement: int
    stage: str
    stage_label: str
    signals: list[Signal] = field(default_factory=list)
    triggers: list[str] = field(default_factory=list)
    source_event: str | None = None
    tier: int | None = None          # 고객 우선순위 P1~P5 (가장 강한 신호 기준)
    tier_label: str | None = None

    @property
    def qualified(self) -> bool:
        return bool(self.triggers) or self.stage == "mql"


def _attended_by(person: Person, registry: Registry, as_of: date) -> list[str]:
    return [e for e in person.attended_events if registry.event(e)["event_date"] <= as_of]


def account_peers(person: Person, registry: Registry, as_of: date) -> list[Person]:
    return [p for p in registry.accounts.get(person.company_key, [])
            if p.email != person.email and _attended_by(p, registry, as_of)]


def score(person: Person, registry: Registry, as_of: date) -> LeadScore:
    from ieum.core.content import question
    m = model()
    signals: list[Signal] = []
    attended = _attended_by(person, registry, as_of)
    eng = m["engagement"]

    fit = m["fit"]["audience"].get(person.audience or "", 0)
    if fit:
        label = "대표·임원 (의사결정자)" if person.audience == "경영진" else f"직무: {person.audience}"
        signals.append(Signal(label, fit, "fit"))
    if attended:
        signals.append(Signal(f"행사 참석 {len(attended)}회", eng["attended_once"], "engagement"))
    if len(attended) >= 2:
        signals.append(Signal("2회 이상 참석", eng["repeat_attendance"], "engagement"))
    asked = [a for a in person.attendances if a.question and a.event_id in attended]
    if asked:
        signals.append(Signal("구체적 사전 질문", eng["asked_question"], "engagement"))
    surveys = [s for s in person.surveys if s.responded_on and s.responded_on <= as_of]
    positive = None
    if surveys:
        signals.append(Signal("설문 응답", eng["survey_responded"], "engagement"))
        best = max((eng["adoption"].get(s.adoption, 0), s.adoption) for s in surveys)
        if best[0]:
            positive = best[1]
            signals.append(Signal(f"도입 검토: {best[1]}", best[0], "engagement"))
    if attended and account_peers(person, registry, as_of):
        signals.append(Signal("같은 회사의 다른 참석자 있음", eng["account_peers"], "engagement"))

    t = m["triggers"]
    onsite = (any(c.contacted_on and c.contacted_on <= as_of and any(w in c.memo for w in _ONSITE_REQUEST)
                  for c in person.contacts))
    staff = any((n.follow_up or n.request) and n.created_on <= as_of for n in person.staff_notes)
    contact = any(s.wants_contact for s in surveys)
    sales_q = any(a.question_id and question(a.question_id).get("needs_sales") for a in asked)
    triggers = ([t["onsite_request"]] if onsite else []) + ([t["staff_follow_up"]] if staff else []) \
        + ([t["contact_request"]] if contact else []) + ([t["sales_question"]] if sales_q else [])
    for trig in triggers:
        signals.append(Signal(trig, 0, "trigger"))
    from ieum.core.records import REQUEST_LABELS
    for n in person.staff_notes:
        if n.request and n.created_on <= as_of:
            quote = f" (메모: \"{n.evidence}\")" if n.evidence else ""
            signals.append(Signal(f"현장 메모에서 {REQUEST_LABELS.get(n.request, n.request)} 확인{quote}", 0, "trigger"))

    # 고객 우선순위: 가장 강한 신호 하나로 P1~P5를 정합니다.
    tier = (1 if onsite or staff else 2 if contact else 3 if positive else 4 if asked
            else 5 if len(attended) >= 2 or person.audience == "경영진" else None)

    fit_total = sum(s.points for s in signals if s.kind == "fit")
    eng_total = sum(s.points for s in signals if s.kind == "engagement")
    total = min(100, fit_total + eng_total)
    stage = next(s for s in m["stages"] if total >= s["min"])
    source = max(attended, key=lambda e: registry.event(e)["event_date"]) if attended else None
    return LeadScore(person.email, total, fit_total, eng_total, stage["key"], stage["label"],
                     signals, triggers, source, tier, m["tiers"].get(tier) if tier else None)


def score_all(registry: Registry, as_of: date) -> dict[str, LeadScore]:
    """기준일까지 한 번이라도 행사에 신청한 사람 전원."""
    return {p.email: score(p, registry, as_of) for p in registry.people.values()
            if any(registry.event(a.event_id)["event_date"] <= as_of for a in p.attendances)}
