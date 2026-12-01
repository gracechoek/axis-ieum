"""지표 체계.

북극성 지표: 참석자 중 행사 후 48시간 안에 '자기 신호에 맞춘' 연락을 받은 비율.
선행 지표는 속도(첫 연락까지 걸린 날), 적합성(명시 신호 / 추정 / 일반), 도달(글 전달), 전환(리드, SLA)으로 나눕니다.
데이터 상태(신원 확인, 설문 식별)는 모든 지표의 전제이므로 따로 봅니다.
"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

from ieum.core import scoring
from ieum.storage import store
from ieum.settings import question_map
from ieum.core.drafts import KIND_FOLLOWUP, KIND_THANKS, KIND_THANKS_OPS
from ieum.connectors.customer_files import load_rosters
from ieum.core.records import REQUEST_LABELS, Registry

THANKS_KINDS = {KIND_THANKS, KIND_THANKS_OPS}
EXPLICIT_TAGS = {"질문 답변", "영업 답변 예정", "재참석", "행사 후기 글"}


SIMULATED_NOTE = "데모 시뮬레이션"


def is_simulated(lead: dict) -> bool:
    """데모에서 '기한 안에 연락했다고 가정'한 리드. 실제 성과가 아니므로 SLA 집계에서 뺍니다."""
    return bool(lead.get("note") and lead["note"].startswith(SIMULATED_NOTE))


def relevance(message: dict) -> str:
    """메시지가 어떤 신호로 맞춰졌는지: explicit(본인 신호) / inferred(직함 추정) / generic."""
    tags = message["tags"]
    if any(t in EXPLICIT_TAGS or t.startswith("관심 주제") for t in tags):
        return "explicit"
    if "대상 독자 추정" in tags:
        return "inferred"
    return "generic"


def _attendees(registry: Registry, event_id: str):
    return [p for p in registry.participants(event_id) if p.attendance_for(event_id).attended]


def targets() -> dict:
    from ieum.core.policy import policies
    return policies()["targets"]


def _first_touch_days(registry: Registry, event_id: str, thanks: list[dict]) -> int | None:
    if not thanks:
        return None
    first = min(date.fromisoformat(m["scheduled_on"]) for m in thanks)
    return (first - registry.event(event_id)["event_date"]).days


def event_rows(conn, registry: Registry, as_of: date | None = None) -> list[dict]:
    """행사별 운영 현황. as_of를 주면 그날까지 열린 행사만 (예정 행사는 성과에 넣지 않음)."""
    msgs = store.drafts(conn)
    leads = store.handoffs(conn)
    goal = targets()["first_touch_days"]
    rows = []
    for e in registry.events.sort_values("event_date").to_dict("records"):
        if as_of and e["event_date"] > as_of:
            continue
        eid = e["event_id"]
        mine = [m for m in msgs if m["event_id"] == eid]
        thanks = [m for m in mine if m["kind"] in THANKS_KINDS]
        sent_thanks = [m for m in thanks if m["status"] == "sent"]
        sent = [m for m in mine if m["status"] == "sent"]
        touch = _first_touch_days(registry, eid, thanks)
        rows.append({
            "event_id": eid, "name": e["event_name"], "date": e["event_date"].isoformat(), "type": e["event_type"],
            "applied": e["applied"], "attended": e["attended"],
            "first_touch_days": touch, "first_touch_on_target": touch is not None and touch <= goal,
            "messages": len(mine), "pending": sum(m["status"] == "pending" for m in mine),
            "sent": len(sent), "thanks_sent": len(sent_thanks),
            "explicit": sum(relevance(m) == "explicit" for m in sent_thanks),
            "mix": {k: sum(relevance(m) == k for m in sent) for k in ("explicit", "inferred", "generic")},
            "followups": sum(m["kind"] == KIND_FOLLOWUP for m in mine),
            "articles": sum(1 for m in mine if m["article_no"] and m["status"] == "sent"),
            "leads": sum(h["event_id"] == eid for h in leads),
            "survey_responses": e["survey_count"],
            "stage": ("not_started" if not [m for m in mine if m["kind"] in THANKS_KINDS | {KIND_FOLLOWUP}]
                      else "review" if any(m["status"] == "pending" for m in thanks)
                      else "nurture" if any(m["kind"] == KIND_FOLLOWUP and m["status"] != "sent" for m in mine)
                      else "complete"),
        })
    return rows


def kpis(conn, registry: Registry, as_of: date) -> dict:
    """운영 지표와 목표. 화면은 목표 대비로만 보여 줍니다."""
    t = targets()
    msgs = store.drafts(conn)
    sent = [m for m in msgs if m["status"] == "sent"]
    rows = event_rows(conn, registry, as_of)
    closed_events = [r for r in rows if r["first_touch_days"] is not None]
    attendees = sum(len(_attendees(registry, r["event_id"])) for r in closed_events)
    within_48h = len({(m["event_id"], m["email"]) for m in sent if m["kind"] in THANKS_KINDS and
                      (date.fromisoformat(m["scheduled_on"]) - registry.event(m["event_id"])["event_date"]).days <= 2
                      and relevance(m) == "explicit"})
    mix = Counter(relevance(m) for m in sent)
    leads = store.handoffs(conn)
    closed = [h for h in leads if h["status"] != "open" and not is_simulated(h)]
    on_time = [h for h in closed if h["contacted_on"] and h["contacted_on"] <= h["due_on"]]
    overdue = [h for h in leads if h["status"] == "open" and date.fromisoformat(h["due_on"]) < as_of]
    reached = {m["email"] for m in sent if m["article_no"]}
    return {
        "north_star": {"value": within_48h, "base": attendees, "target_pct": t["north_star_pct"],
                       "label": "48시간 안에 본인 신호에 맞춘 연락을 받은 참석 건"},
        "speed": {"median_days": median([r["first_touch_days"] for r in closed_events]) if closed_events else None,
                  "on_target": sum(r["first_touch_on_target"] for r in closed_events),
                  "events": len(closed_events), "target_days": t["first_touch_days"]},
        "relevance": {"explicit": mix["explicit"], "inferred": mix["inferred"], "generic": mix["generic"],
                      "total": len(sent), "target_pct": t["explicit_share_pct"]},
        "reach": {"articles_delivered": sum(1 for m in sent if m["article_no"]), "contacts_reached": len(reached)},
        "leads": {"total": len(leads), "triggers": sum(not h["reasons"][0].startswith("MQL") for h in leads),
                  "mql": sum(h["reasons"][0].startswith("MQL") for h in leads), "open": sum(h["status"] == "open" for h in leads),
                  "overdue": len(overdue), "sla_met": len(on_time), "closed": len(closed),
                  "simulated": sum(is_simulated(h) for h in leads)},
    }


def data_health(registry: Registry) -> dict:
    rosters = load_rosters()
    variants = defaultdict(set)
    for name, key in zip(rosters["company"], rosters["company_key"]):
        variants[key].add(name)
    survey_total = sum(len(p.surveys) for p in registry.people.values()) + len(registry.unidentified_survey)
    return {
        "registrations": len(rosters), "contacts": len(registry.people),
        "duplicates_merged": len(rosters) - len(registry.people),
        "companies": len(registry.accounts),
        "company_variants_merged": sum(len(v) - 1 for v in variants.values() if len(v) > 1),
        "survey_total": survey_total, "survey_identified": survey_total - len(registry.unidentified_survey),
        "unidentified_contact_requests": int(registry.unidentified_survey["wants_contact"].sum()),
        "questions_total": int(rosters["question"].notna().sum()), "question_types": len(question_map()),
        "schemas": 3, "survey_target_pct": targets()["survey_identified_pct"],
    }


def lifecycle(conn, registry: Registry, as_of: date) -> list[dict]:
    scores = scoring.score_all(registry, as_of)
    # 기준일까지 실제로 참석한 사람만 (예정 행사의 체크인은 세지 않음)
    attended = [s for e, s in scores.items() if scoring._attended_by(registry.people[e], registry, as_of)]
    leads = store.handoffs(conn)
    stage = Counter(s.stage for s in attended)
    return [
        {"key": "attendee", "label": "참석자", "count": len(attended)},
        {"key": "engaged", "label": "관여 (35점 이상)", "count": stage["engaged"] + stage["mql"]},
        {"key": "mql", "label": "MQL (55점 이상)", "count": stage["mql"]},
        {"key": "handoff", "label": "영업 전달 (MQL + 명시적 요청)", "count": len(leads)},
        {"key": "contacted", "label": "영업 연락 완료", "count": sum(h["status"] != "open" and not is_simulated(h) for h in leads)},
    ]


def content_gap(registry: Registry) -> dict:
    topic_of = {q["id"]: q["topic"] for q in question_map()}
    questions = Counter(topic_of[a.question_id] for p in registry.people.values()
                        for a in p.attendances if a.question_id)
    interest = Counter(s.wanted_topic for p in registry.people.values() for s in p.surveys if s.wanted_topic)
    interest += Counter(registry.unidentified_survey["wanted_topic"].dropna())
    supply = Counter(registry.articles["topic"])
    topics = [{"topic": t, "questions": questions[t], "interest": int(interest[t]), "articles": supply[t]}
              for t in supply if t != "행사 후기"]
    topics.sort(key=lambda r: -(r["questions"] + r["interest"]))
    aud = Counter(p.audience for p in registry.people.values() if p.attended_events)
    art = Counter(registry.articles[registry.articles["topic"] != "행사 후기"]["audience"])
    total_aud, total_art = sum(aud.values()), sum(art.values())
    audiences = [{"audience": a, "attendees": aud[a], "articles": art[a],
                  "attendee_share": round(aud[a] / total_aud * 100, 1),
                  "article_share": round(art[a] / total_art * 100, 1)} for a in aud]
    audiences.sort(key=lambda r: -r["attendees"])
    return {"topics": topics, "audiences": audiences}


def accounts(registry: Registry, as_of: date) -> list[dict]:
    scores = scoring.score_all(registry, as_of)
    out = []
    for key, members in registry.accounts.items():
        engaged = [m for m in members if m.attended_events]
        if len(members) < 2 or not engaged:
            continue
        ms = [scores[m.email] for m in members if m.email in scores]
        out.append({
            "account": members[0].company, "key": key, "contacts": len(members),
            "attendances": sum(len(m.attended_events) for m in members),
            "max_score": max((s.total for s in ms), default=0),
            "qualified": sum(s.qualified for s in ms),
            "members": [{"email": m.email, "name": m.name, "title": m.title,
                         "score": scores[m.email].total if m.email in scores else 0} for m in members],
        })
    return sorted(out, key=lambda a: (-a["qualified"], -a["max_score"], -a["attendances"]))


def timeline(conn, registry: Registry, person) -> list[dict]:
    """연락처 한 명의 활동 이력: 신청·참석, 메일, 설문, 개별 연락, 영업 전달."""
    from ieum.core import content
    items = []
    for a in person.attendances:
        ev = registry.event(a.event_id)
        items.append({"date": ev["event_date"].isoformat(), "type": "event",
                      "title": f"{ev['event_name']} {'참석' if a.attended else '신청 · 불참'}",
                      "detail": f"사전 질문 · {a.question}" if a.question else None})
    for m in store.drafts(conn):
        if m["email"] != person.email or m["status"] == "skipped":
            continue
        detail = []
        if m["question_id"]:
            detail.append(f"답변 · {content.question(m['question_id'])['answer']}")
        if m["article_no"]:
            detail.append(f"글 · {registry.article(m['article_no'])['title']}")
        items.append({"date": m["scheduled_on"], "type": "message", "status": m["status"],
                      "title": m["subject"], "detail": " / ".join(detail) or None, "message_id": m["draft_id"]})
    for s in person.surveys:
        items.append({"date": s.responded_on.isoformat() if s.responded_on else "", "type": "survey",
                      "title": "만족도 설문 응답",
                      "detail": f"만족도 {s.satisfaction}/5 · 도입 검토 {s.adoption} · 관심 주제 {s.wanted_topic or '-'}"
                                f"{' · 연락 희망' if s.wants_contact else ''}"})
    for c in person.contacts:
        items.append({"date": c.contacted_on.isoformat() if c.contacted_on else "", "type": "contact",
                      "title": f"개별 연락 · {c.method}", "detail": f"{c.memo} → {c.result}"})
    for n in person.staff_notes:
        items.append({"date": n.created_on.isoformat(), "type": "note",
                      "title": f"현장 메모, {n.staff}" + (", 후속 연락 약속" if n.follow_up else "")
                      + (f", 메모에서 {REQUEST_LABELS.get(n.request, n.request)} 확인" if n.request else ""), "detail": n.note})
    for h in store.handoffs(conn):
        if h["email"] == person.email:
            items.append({"date": h["created_on"], "type": "lead", "title": "영업 전달",
                          "detail": f"{', '.join(h['reasons'])} · 기한 {h['due_on']}"})
            if h["contacted_on"]:
                items.append({"date": h["contacted_on"], "type": "lead", "title": "영업 연락 완료",
                              "detail": h["note"]})
    return sorted(items, key=lambda i: i["date"], reverse=True)
