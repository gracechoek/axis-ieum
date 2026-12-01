"""리드 전달: 점수 기준(MQL)이나 명시적 요청(트리거)을 처음 충족한 날 영업으로 넘깁니다.

SLA는 그 신호가 생긴 날부터 7일입니다. 문의로 이어진 사례는 모두 일주일 안에 관련 연락을 받았습니다.
카드에는 영업팀장이 요청한 네 가지(어느 행사, 무엇을 물었는지, 누가 어떤 답을 했는지, 설문 답변)와
점수 근거를 함께 담습니다.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from ieum.core import content, scoring
from ieum.core.records import Person, Registry


@dataclass
class Handoff:
    email: str
    event_id: str
    reasons: list[str]
    priority: int
    card: dict
    created_on: date
    due_on: date


def build_card(person: Person, lead: scoring.LeadScore, registry: Registry, sent: list[dict]) -> dict:
    questions = []
    for a in person.attendances:
        if not a.question:
            continue
        entry = {"event": registry.event(a.event_id)["event_name"], "question": a.question}
        if a.question_id:
            q = content.question(a.question_id)
            if q.get("needs_sales"):
                entry |= {"needs_sales": True, "sales_reason": q.get("sales_reason"), "reference": q["answer"],
                          "answered_by": "아직 답하지 않음 · 감사 메일에서 담당자 연락을 안내함"}
            else:
                entry |= {"answer": q["answer"], "answered_by": "마케팅본부 한서윤 (감사 메일)"}
            entry["next_articles"] = [registry.article(n)["title"] for n in q["articles"][1:]]
        questions.append(entry)
    return {
        "score": lead.total, "fit": lead.fit, "engagement": lead.engagement, "stage": lead.stage_label,
        "tier": lead.tier, "tier_label": lead.tier_label,
        "signals": [{"label": s.label, "points": s.points, "kind": s.kind} for s in lead.signals],
        "questions": questions,
        "surveys": [{"event": registry.event(s.event_id)["event_name"], "satisfaction": s.satisfaction,
                     "adoption": s.adoption, "wanted_topic": s.wanted_topic, "wants_contact": s.wants_contact}
                    for s in person.surveys],
        "prior_contacts": [f"{c.contacted_on} {c.method} · {c.memo} → {c.result}" for c in person.contacts],
        "staff_notes": [{"date": n.created_on.isoformat(), "staff": n.staff, "note": n.note, "follow_up": n.follow_up,
                         "request": n.request, "evidence": n.evidence}
                        for n in person.staff_notes],
        "consent_sales": person.consent_sales,
        "sent": [f"{d['scheduled_on']} {d['subject']}" for d in sent],
    }


def qualify(registry: Registry, as_of: date, sla_days: int, sent_by_email: dict[str, list[dict]],
            scores: dict[str, scoring.LeadScore] | None = None) -> list[Handoff]:
    scores = scores or scoring.score_all(registry, as_of)
    out = []
    for email, lead in scores.items():
        if not lead.qualified or lead.source_event is None:
            continue
        person = registry.people[email]
        if not lead.triggers and person.consent_sales is False:
            continue  # 영업 연락에 동의하지 않은 사람은 본인이 요청한 경우에만 넘깁니다
        reasons = list(lead.triggers) or [f"MQL · 점수 {lead.total}"]
        out.append(Handoff(
            email=email, event_id=lead.source_event, reasons=reasons, priority=lead.tier or 5,
            card=build_card(person, lead, registry, sent_by_email.get(email, [])),
            created_on=as_of, due_on=as_of + timedelta(days=sla_days)))
    return sorted(out, key=lambda h: (h.priority, -h.card["score"]))
