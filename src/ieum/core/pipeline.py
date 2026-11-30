"""여정 실행: 행사 종료 → 초안 → 정책 평가 → 승인 → 발송 기록 → 후속 글 → 리드 전달.

- 승인은 policy.assess가 위험 요인을 찾아 자동 / 검토 / 불가로 나눕니다.
- 후속 글(마케팅 메일)은 같은 사람의 다른 연락과 최소 간격을 지킵니다. 이미 신청한 다음 행사의
  감사 메일도 예정된 연락으로 봅니다(행사 일정은 미리 알 수 있으므로).
- 리드는 매일 다시 평가합니다. 설문은 행사 후 0~6일에 걸쳐 들어오기 때문입니다.
"""

from collections import defaultdict
from datetime import date, timedelta

from ieum.core import drafts as drafting
from ieum.core import policy, sales, scoring
from ieum.storage import store
from ieum.settings import OUTBOX_DIR, rules
from ieum.core.records import Registry

FOLLOWUP_OFFSET_DAYS = 14


def thanks_date(registry: Registry, event_id: str) -> date:
    return registry.event(event_id)["event_date"] + timedelta(days=rules()["trigger_offset_days"])


class ScoreCache:
    """날짜별 리드 점수 캐시. 같은 날짜의 초안을 평가할 때 점수를 다시 계산하지 않습니다."""

    def __init__(self, registry: Registry):
        self.registry, self._by_date = registry, {}

    def scores(self, as_of: date) -> dict[str, scoring.LeadScore]:
        if as_of not in self._by_date:
            self._by_date[as_of] = scoring.score_all(self.registry, as_of)
        return self._by_date[as_of]

    def qualified(self, as_of: date) -> set[str]:
        return {e for e, s in self.scores(as_of).items() if s.qualified}

    def review_sensitive(self, as_of: date) -> set[str]:
        """메일 내용이 영업 연락과 겹칠 수 있는 리드 (MQL 또는 영업 질문 외의 요청).
        영업 질문만 있는 사람은 메일이 '담당자가 연락드린다'고만 쓰므로 겹칠 위험이 없습니다."""
        sales_q = scoring.model()["triggers"]["sales_question"]
        return {e for e, s in self.scores(as_of).items()
                if s.stage == "mql" or any(t != sales_q for t in s.triggers)}


def assess_all(conn, cache: ScoreCache, messages: list[dict]) -> list[dict]:
    """메시지마다 정책 평가 결과(level, findings)를 붙입니다."""
    reviewed = store.reviewed_answers(conn)
    for m in messages:
        q = cache.review_sensitive(date.fromisoformat(m["scheduled_on"]))
        m["level"], m["findings"] = policy.assess(m, reviewed, q)
    return messages


def _articles_by_email(conn) -> dict[str, set[int]]:
    """사람별로 이미 보냈거나 보낼 예정인 글."""
    out = defaultdict(set)
    for d in store.drafts(conn):
        if d["article_no"] and d["status"] != "skipped":
            out[d["email"]].add(d["article_no"])
    return out


def close_event(conn, registry: Registry, event_id: str) -> dict:
    send_on = thanks_date(registry, event_id)
    composed = drafting.compose_event(registry, event_id, send_on, _articles_by_email(conn))
    saved = store.save_drafts(conn, composed, send_on)
    return {"step": "close", "event_id": event_id, "scheduled_on": send_on, "saved": saved}


def approve_auto(conn, cache: ScoreCache, event_id: str | None = None) -> int:
    pending = assess_all(conn, cache, store.drafts(conn, event_id, "pending"))
    ids = [m["draft_id"] for m in pending if m["level"] == policy.AUTO]
    store.set_status(conn, ids, "approved")
    return len(ids)


def send_approved(conn, event_id: str | None = None) -> int:
    approved = store.drafts(conn, event_id=event_id, status="approved")
    for d in approved:
        path = OUTBOX_DIR / d["event_id"] / f"{d['draft_id']}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"To: {d['email']}\nSubject: {d['subject']}\nDate: {d['scheduled_on']}\n\n{d['body']}\n",
                        encoding="utf-8")
    store.set_status(conn, [d["draft_id"] for d in approved], "sent")
    return len(approved)


def _touches_by_email(conn, registry: Registry) -> dict[str, list[date]]:
    """사람별 예정·발송된 연락 날짜. 신청한 행사의 감사 메일 예정일도 포함합니다."""
    touches = defaultdict(list)
    for d in store.drafts(conn):
        if d["status"] != "skipped":
            touches[d["email"]].append(date.fromisoformat(d["scheduled_on"]))
    for p in registry.people.values():
        for a in p.attendances:
            touches[p.email].append(thanks_date(registry, a.event_id))
    return touches


def respect_gap(proposed: date, touches: list[date], gap: int) -> date:
    """proposed가 다른 연락과 gap일 안쪽이면, 겹치는 연락 gap일 뒤로 미룹니다."""
    when = proposed
    while True:
        clash = [t for t in touches if abs((when - t).days) < gap]
        if not clash:
            return when
        when = max(clash) + timedelta(days=gap)


def schedule_followups(conn, registry: Registry, event_id: str) -> dict:
    gap = policy.policies()["frequency"]["min_gap_days"]
    first = thanks_date(registry, event_id)
    planned = first + timedelta(days=FOLLOWUP_OFFSET_DAYS - rules()["trigger_offset_days"])
    touches = _touches_by_email(conn, registry)
    sent_articles = _articles_by_email(conn)
    composed, deferred = [], 0
    for person in registry.participants(event_id):
        when = respect_gap(planned, touches[person.email], gap)
        draft = drafting.compose_followup(person, event_id, registry, first, when, sent_articles[person.email])
        if draft is None:
            continue
        if when != planned:
            draft.tags.append(f"발송 간격 조정 {planned:%m-%d}→{when:%m-%d}")
            deferred += 1
        store.save_drafts(conn, [draft], when)
        touches[person.email].append(when)
        composed.append(draft)
    return {"step": "followup", "event_id": event_id, "scheduled_on": planned,
            "saved": len(composed), "deferred": deferred}


def sweep_leads(conn, registry: Registry, cache: ScoreCache, as_of: date) -> int:
    """기준을 처음 충족한 연락처를 영업으로 넘깁니다. 이미 넘긴 사람은 다시 넘기지 않습니다."""
    from ieum.core.scoring import model
    sent = defaultdict(list)
    for d in store.drafts(conn, status="sent"):
        if d["scheduled_on"] <= as_of.isoformat():
            sent[d["email"]].append(d)
    new = 0
    for h in sales.qualify(registry, as_of, model()["handoff_sla_days"], sent, cache.scores(as_of)):
        new += store.save_handoff(conn, h)  # 이미 넘긴 사람은 우선순위·사유만 갱신
    return new


def run_demo(conn, registry: Registry, auto_approve: bool = True) -> list[dict]:
    """3분기 행사 6건을 처음부터 돌립니다. auto_approve는 정책상 자동 승인 대상만 승인합니다."""
    cache, log = ScoreCache(registry), []
    past = registry.events[~registry.events["form"].astype(bool)]  # 예정 행사(표준 신청 양식)는 제외
    for event_id in past.sort_values("event_date")["event_id"]:
        for step in (close_event, schedule_followups):
            result = step(conn, registry, event_id)
            if auto_approve:
                result["approved"] = approve_auto(conn, cache, event_id)
                result["sent"] = send_approved(conn, event_id)
            log.append(result)
    start = past["event_date"].min()
    end = max(past["event_date"].max() + timedelta(days=FOLLOWUP_OFFSET_DAYS), date(2026, 9, 30))
    day, handed = start, 0
    while day <= end:
        handed += sweep_leads(conn, registry, cache, day)
        day += timedelta(days=1)
    log.append({"step": "leads", "through": end, "handoffs": handed})
    return log


def create_invites(conn, registry: Registry, event: dict, recommendations: list[dict], as_of: date) -> dict:
    """선택한 초대 추천을 검토함 초안으로 만듭니다. 발송 간격 정책을 지키고, 행사에 너무 임박하면 만들지 않습니다."""
    from ieum.core.ontology import ontology
    gap = policy.policies()["frequency"]["min_gap_days"]
    deadline = date.fromisoformat(event["date"]) - timedelta(days=ontology()["invite"]["min_days_before_event"])
    touches = _touches_by_email(conn, registry)
    saved, skipped = 0, []
    for rec in recommendations:
        email = rec["contact"]["email"]
        when = respect_gap(as_of, [t for t in touches[email] if t != date.fromisoformat(event["date"]) + timedelta(days=1)], gap)
        if when > deadline:
            skipped.append({"email": email, "reason": f"발송 간격 때문에 {when:%m-%d}로 밀려 행사에 너무 임박함"})
            continue
        draft = drafting.compose_invite(registry.people[email], rec, event, when)
        if when != as_of:
            draft.tags.append(f"발송 간격 조정 {as_of:%m-%d}→{when:%m-%d}")
        saved += store.save_drafts(conn, [draft], when)
        touches[email].append(when)
    return {"saved": saved, "skipped": skipped}
