"""HTTP API. 화면(web/)은 이 API만 씁니다.

실행: make run  (= uvicorn ieum.api.app:app --port 8600, web/dist가 있으면 같은 포트에서 화면도 제공)
"""

import json
import os
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ieum.agents import llm as agent_llm
from ieum.agents.note_triage import triage_note
from ieum.agents.question_triage import triage_question
from ieum.core import analytics, content, ontology, pipeline, policy, sales, scoring, style
from ieum.connectors import registration_admin as integration
from ieum.storage import store
from ieum.settings import WEB_DIST, question_map, rules
from ieum.core.drafts import KIND_LABELS
from ieum.core.records import build_registry

DEMO_AS_OF = date(2026, 9, 30)  # 3분기 행사 6건이 모두 끝난 다음 날

app = FastAPI(title="이음러닝 행사 후속 관리 API")


def refresh():
    """신청·체크인·메모가 바뀌면 통합 기록과 점수 캐시를 다시 만듭니다 (엑셀 파싱은 캐시됨)."""
    global registry, cache
    with store.connect() as conn:
        registry = build_registry(form=store.form_data(conn))
    cache = pipeline.ScoreCache(registry)


refresh()


def _as_of(value: str | None) -> date:
    return date.fromisoformat(value) if value else DEMO_AS_OF


def _person_brief(email: str, as_of: date) -> dict:
    p = registry.people[email]
    s = cache.scores(as_of).get(email)
    return {"email": p.email, "name": p.name, "company": p.company, "title": p.title, "audience": p.audience,
            "consent": p.consent, "attended": len(p.attended_events), "interests": p.interests,
            "score": s.total if s else 0, "stage": s.stage_label if s else "-",
            "qualified": bool(s and s.qualified), "tier": s.tier if s else None, "tier_label": s.tier_label if s else None}


def _message_row(m: dict) -> dict:
    p = registry.people[m["email"]]
    return {
        "id": m["draft_id"], "event_id": m["event_id"], "kind": m["kind"], "kind_label": KIND_LABELS[m["kind"]],
        "name": p.name, "company": p.company, "title": p.title, "email": p.email, "consent": p.consent,
        "subject": m["subject"], "scheduled_on": m["scheduled_on"], "status": m["status"],
        "level": m.get("level"), "findings": [f.__dict__ for f in m.get("findings", [])],
        "tags": m["tags"], "relevance": analytics.relevance(m), "edited": bool(m["edited"]),
    }


# ── 개요 ───────────────────────────────────────────────────────────────

@app.get("/api/meta")
def meta():
    with store.connect() as conn:
        pending = pipeline.assess_all(conn, cache, store.drafts(conn, status="pending"))
        leads = store.handoffs(conn, status="open")
    return {
        "as_of_default": DEMO_AS_OF.isoformat(),
        "events": [{"id": e["event_id"], "name": e["event_name"], "date": e["event_date"].isoformat()}
                   for e in registry.events.sort_values("event_date").to_dict("records")],
        "badges": {"review": sum(m["level"] != policy.AUTO for m in pending),
                   "auto": sum(m["level"] == policy.AUTO for m in pending), "leads": len(leads)},
    }


@app.get("/api/overview")
def overview(as_of: str | None = None):
    d = _as_of(as_of)
    with store.connect() as conn:
        pending = pipeline.assess_all(conn, cache, store.drafts(conn, status="pending"))
        leads = store.handoffs(conn, status="open")
        reviewed = store.reviewed_answers(conn)
        result = {
            "as_of": d.isoformat(),
            "kpis": analytics.kpis(conn, registry, d),
            "lifecycle": analytics.lifecycle(conn, registry, d),
            "events": analytics.event_rows(conn, registry, d),
        }
    reasons = {}
    for m in pending:
        for f in m["findings"]:
            reasons.setdefault(f.code, {"code": f.code, "label": f.label, "level": f.level, "count": 0})["count"] += 1
    due_soon = [h for h in leads if 0 <= (date.fromisoformat(h["due_on"]) - d).days <= 2]
    overdue = [h for h in leads if date.fromisoformat(h["due_on"]) < d]
    result["attention"] = {
        "review": sorted(reasons.values(), key=lambda r: -r["count"]),
        "auto_ready": sum(m["level"] == policy.AUTO for m in pending),
        "leads_overdue": len(overdue), "leads_due_soon": len(due_soon),
        "answers_unreviewed": len(question_map()) - len(reviewed),
        "events_not_closed": [e["event_id"] for e in result["events"]
                              if e["stage"] == "not_started" and e["date"] < d.isoformat()],
    }
    result["health"] = analytics.data_health(registry)
    return result


# ── 행사 여정 ───────────────────────────────────────────────────────────

@app.get("/api/events")
def events():
    with store.connect() as conn:
        return analytics.event_rows(conn, registry)


@app.get("/api/events/{event_id}")
def event_detail(event_id: str):
    if event_id not in set(registry.events["event_id"]):
        raise HTTPException(404)
    with store.connect() as conn:
        row = next(r for r in analytics.event_rows(conn, registry) if r["event_id"] == event_id)
        msgs = [m for m in store.drafts(conn, event_id)]
    people = registry.participants(event_id)
    attended = [p for p in people if p.attendance_for(event_id).attended]

    def step(kind_set, label, when, audience):
        mine = [m for m in msgs if m["kind"] in kind_set]
        return {"label": label, "when": when, "audience": audience, "total": len(mine),
                "pending": sum(m["status"] == "pending" for m in mine),
                "approved": sum(m["status"] == "approved" for m in mine),
                "sent": sum(m["status"] == "sent" for m in mine),
                "skipped": sum(m["status"] == "skipped" for m in mine)}

    thanks_on = pipeline.thanks_date(registry, event_id)
    return {
        **row,
        "segments": {
            "attended": len(attended), "absent": len(people) - len(attended),
            "consent": sum(p.consent for p in attended), "asked": sum(bool(p.attendance_for(event_id).question)
                                                                      for p in attended),
            "repeat": sum(len(p.attended_events) > 1 for p in attended),
        },
        "steps": [
            step({"thanks"}, "감사 메일 · 맞춤", f"D+1 · {thanks_on}", "참석 · 수신 동의"),
            step({"thanks_ops_only"}, "감사 메일 · 운영 안내", f"D+1 · {thanks_on}", "참석 · 수신 미동의"),
            step({"absent_materials"}, "발표 자료 전달", f"D+1 · {thanks_on}", "불참 · 수신 동의"),
            step({"content_followup"}, "관심 주제 새 글", "D+14 (간격 정책 적용)", "참석 · 수신 동의 · 관심 신호 있음"),
        ],
    }


@app.post("/api/events/{event_id}/close")
def event_close(event_id: str):
    with store.connect() as conn:
        return pipeline.close_event(conn, registry, event_id)


@app.post("/api/events/{event_id}/followups")
def event_followups(event_id: str):
    with store.connect() as conn:
        return pipeline.schedule_followups(conn, registry, event_id)


# ── 검토함 ─────────────────────────────────────────────────────────────

@app.get("/api/messages")
def messages(event: str | None = None, status: str = "pending", level: str | None = None):
    with store.connect() as conn:
        rows = store.drafts(conn, event, None if status == "all" else status)
        rows = pipeline.assess_all(conn, cache, rows)
    rows = [r for r in rows if not level or r["level"] == level]
    order = {policy.BLOCK: 0, policy.REVIEW: 1, policy.AUTO: 2}
    rows.sort(key=lambda r: (order.get(r["level"], 3), r["scheduled_on"], r["event_id"]))
    return [_message_row(r) for r in rows]


@app.get("/api/messages/{message_id}")
def message_detail(message_id: str):
    with store.connect() as conn:
        rows = [m for m in store.drafts(conn) if m["draft_id"] == message_id]
        if not rows:
            raise HTTPException(404)
        m = pipeline.assess_all(conn, cache, rows)[0]
    d = date.fromisoformat(m["scheduled_on"])
    rationale = []
    if m["question_id"]:
        q = content.question(m["question_id"])
        rationale.append({"type": "question", "title": "사전 질문에 답함", "detail": q["text"]})
    if m["article_no"]:
        a = registry.article(m["article_no"])
        why = next((t for t in m["tags"] if t.startswith("관심 주제") or t in ("행사 후기 글", "대상 독자 추정")),
                   "질문과 같은 주제" if m["question_id"] else "")
        rationale.append({"type": "article", "title": f"글 추천 · {a['title']}",
                          "detail": f"{a['topic']} · {a['audience']} 대상 · {a['published_on']} 발행 · 근거: {why}"})
    if "재참석" in m["tags"]:
        rationale.append({"type": "repeat", "title": "재참석 인사", "detail": "이전 행사 참석 이력"})
    if not registry.people[m["email"]].consent:
        rationale.append({"type": "consent", "title": "수신 미동의", "detail": "운영 안내와 본인 질문에 대한 답만 포함"})
    if m["kind"] == "colleague_invite":
        acc = ontology.account_insight(registry.people[m["email"]].company_key, registry, d)
        gap = next((t.split(": ")[1] for t in m["tags"] if t.startswith("구매 위원회 공백")), None)
        rationale.append({"type": "ontology", "title": f"구매 위원회 공백 · {gap} 없음",
                          "detail": f"{acc['account']}의 참석자 역할: {', '.join(acc['roles']) or '-'}. "
                                    f"{gap}에 맞는 행사라 동반 참석을 요청합니다. 동료의 이름이나 참석 여부는 밝히지 않습니다."})
    for t in m["tags"]:
        if t.startswith("발송 간격"):
            rationale.append({"type": "frequency", "title": "발송 간격 정책", "detail": t})
    return {**_message_row(m), "body": m["body"], "rationale": rationale,
            "person": _person_brief(m["email"], d), "sent_at": m["sent_at"], "approved_at": m["approved_at"]}


class Edit(BaseModel):
    subject: str
    body: str


@app.put("/api/messages/{message_id}")
def message_edit(message_id: str, edit: Edit):
    issues = [i.message for i in style.check(edit.subject, edit.body)]
    with store.connect() as conn:
        store.update_draft(conn, message_id, edit.subject, edit.body, issues)
    return {"issues": issues}


@app.post("/api/messages/{message_id}/{action}")
def message_action(message_id: str, action: str):
    status = {"approve": "approved", "skip": "skipped", "reopen": "pending"}.get(action)
    if not status:
        raise HTTPException(400)
    with store.connect() as conn:
        rows = pipeline.assess_all(conn, cache, [m for m in store.drafts(conn) if m["draft_id"] == message_id])
        if action == "approve" and rows and rows[0]["level"] == policy.BLOCK:
            raise HTTPException(409, "글쓰기 기준 위반을 수정해야 승인할 수 있습니다.")
        store.set_status(conn, [message_id], status)
        store.audit(conn, "검토자", f"message.{action}", message_id)
    return {"ok": True, "status": status}


@app.post("/api/review/approve-auto")
def review_approve_auto(event: str | None = None):
    with store.connect() as conn:
        n = pipeline.approve_auto(conn, cache, event)
        store.audit(conn, "검토자", "review.approve_auto", event or "전체", {"approved": n})
        return {"approved": n}


@app.post("/api/review/send")
def review_send(event: str | None = None):
    with store.connect() as conn:
        n = pipeline.send_approved(conn, event)
        store.audit(conn, "검토자", "review.send", event or "전체", {"sent": n})
        return {"sent": n}


# ── 연락처 · 계정 ───────────────────────────────────────────────────────

@app.get("/api/contacts")
def contacts(q: str = "", stage: str | None = None, segment: str | None = None, as_of: str | None = None):
    d = _as_of(as_of)
    rows = [_person_brief(e, d) for e in registry.people]
    if q:
        rows = [r for r in rows if q in r["name"] or q in r["company"] or q in r["email"]]
    if stage:
        rows = [r for r in rows if r["stage"] == stage]
    if segment == "repeat":
        rows = [r for r in rows if r["attended"] > 1]
    elif segment == "no_consent":
        rows = [r for r in rows if not r["consent"]]
    elif segment == "qualified":
        rows = [r for r in rows if r["qualified"]]
    return sorted(rows, key=lambda r: (-r["score"], r["name"]))


@app.get("/api/contacts/{email}")
def contact_detail(email: str, as_of: str | None = None):
    if email not in registry.people:
        raise HTTPException(404)
    d = _as_of(as_of)
    p = registry.people[email]
    s = scoring.score(p, registry, d)
    with store.connect() as conn:
        tl = analytics.timeline(conn, registry, p)
    peers = [_person_brief(x.email, d) for x in registry.accounts.get(p.company_key, []) if x.email != email]
    return {**_person_brief(email, d),
            "score_detail": {"total": s.total, "fit": s.fit, "engagement": s.engagement, "stage": s.stage_label,
                             "signals": [x.__dict__ for x in s.signals], "triggers": s.triggers},
            "attendances": [{"event_id": a.event_id, "event": registry.event(a.event_id)["event_name"],
                             "date": registry.event(a.event_id)["event_date"].isoformat(),
                             "attended": a.attended, "question": a.question} for a in p.attendances],
            "timeline": tl, "peers": peers,
            "insight": ontology.person_insight(p, registry, d),
            "account_insight": ontology.account_insight(p.company_key, registry, d)}


@app.get("/api/accounts")
def accounts(as_of: str | None = None):
    d = _as_of(as_of)
    return [a | {"insight": ontology.account_insight(a["key"], registry, d)} for a in analytics.accounts(registry, d)]


# ── 리드 ───────────────────────────────────────────────────────────────

@app.get("/api/leads")
def leads(as_of: str | None = None):
    d = _as_of(as_of)
    with store.connect() as conn:
        rows = store.handoffs(conn)
    out = []
    for h in rows:
        p = registry.people[h["email"]]
        days = (date.fromisoformat(h["due_on"]) - d).days
        out.append({**h, "insight": ontology.person_insight(p, registry, d),
                    "account_insight": ontology.account_insight(p.company_key, registry, d),
                    "simulated": analytics.is_simulated(h), "name": p.name, "company": p.company, "title": p.title,
                    "event": registry.event(h["event_id"])["event_name"], "days_left": days,
                    "sla": ("met" if h["status"] != "open" and h["contacted_on"] <= h["due_on"] else
                            "late" if h["status"] != "open" else
                            "overdue" if days < 0 else "due_soon" if days <= 2 else "on_track")})
    return sorted(out, key=lambda r: (r["status"] != "open", r["priority"], r["days_left"]))


class Contacted(BaseModel):
    note: str = ""
    contacted_on: str | None = None


@app.post("/api/leads/{email}/{event_id}/contacted")
def lead_contacted(email: str, event_id: str, body: Contacted, as_of: str | None = None):
    with store.connect() as conn:
        store.close_handoff(conn, email, event_id, date.fromisoformat(body.contacted_on) if body.contacted_on
                            else _as_of(as_of), body.note)
    return {"ok": True}


# ── 콘텐츠 ─────────────────────────────────────────────────────────────

@app.get("/api/content")
def content_library():
    asked = {}
    for p in registry.people.values():
        for a in p.attendances:
            if a.question_id:
                asked[a.question_id] = asked.get(a.question_id, 0) + 1
    with store.connect() as conn:
        reviewed = store.reviewed_answers(conn)
        used = {}
        for m in store.drafts(conn):
            if m["question_id"]:
                used[m["question_id"]] = used.get(m["question_id"], 0) + 1
    answers = [{"id": q["id"], "question": q["text"], "topic": q["topic"], "answer": q["answer"],
                "needs_sales": bool(q.get("needs_sales")), "sales_reason": q.get("sales_reason"),
                "asked": asked.get(q["id"], 0), "used": used.get(q["id"], 0), "reviewed": q["id"] in reviewed,
                "articles": [{"no": n, "title": registry.article(n)["title"],
                              "published_on": registry.article(n)["published_on"].isoformat()} for n in q["articles"]]}
               for q in question_map()]
    answers.sort(key=lambda a: -a["asked"])
    arts = registry.articles.sort_values("published_on", ascending=False).to_dict("records")
    for a in arts:
        a["published_on"] = a["published_on"].isoformat()
    return {"answers": answers, "gap": analytics.content_gap(registry), "articles": arts}


class Review(BaseModel):
    reviewed: bool


@app.post("/api/content/answers/{question_id}/review")
def answer_review(question_id: str, body: Review):
    with store.connect() as conn:
        store.set_answer_reviewed(conn, question_id, body.reviewed)
    return {"ok": True}


# ── 분석 · 정책 ─────────────────────────────────────────────────────────

@app.get("/api/analytics")
def analytics_view(as_of: str | None = None):
    d = _as_of(as_of)
    with store.connect() as conn:
        return {"kpis": analytics.kpis(conn, registry, d), "events": analytics.event_rows(conn, registry, d),
                "lifecycle": analytics.lifecycle(conn, registry, d), "gap": analytics.content_gap(registry),
                "health": analytics.data_health(registry), "accounts": analytics.accounts(registry, d)[:12],
                "segments": ontology.segments(registry, d, {h["email"] for h in store.handoffs(conn)})}


@app.get("/api/ontology/graph")
def ontology_graph(as_of: str | None = None):
    return ontology.graph(registry, _as_of(as_of), cache.scores(_as_of(as_of)))


@app.get("/api/policies")
def policies():
    return {"approval": policy.policies()["approval"]["rules"], "frequency": policy.policies()["frequency"],
            "targets": policy.policies()["targets"], "ontology": ontology.schema(), "integration": integration_schema(),
            "consent": policy.policies()["consent"], "scoring": scoring.model(),
            "style": rules()["style"], "sender": rules()["sender"]}


# ── 신청 · 체크인 · 직원 메모 ─────────────────────────────────────────────

ROLE_LABELS = {  # 신청 양식의 직무 선택지 → 대상 독자(구매 역할 판단에 씀)
    "경영진": "대표 · 임원", "HR 담당자": "HR · 인사", "교육 담당자": "교육 담당", "DX 담당자": "DX · 혁신",
    "IT 담당자": "IT · 정보보안", "개발팀장": "개발 · 데이터", "현업 팀장": "현업 부서",
}


def _stamp(as_of: str | None) -> str:
    """현장 기록 시각. 데모에서는 화면의 기준일을 '오늘'로 씁니다."""
    from datetime import datetime
    return f"{_as_of(as_of).isoformat()}T{datetime.now():%H:%M:%S}"


def _form_events() -> list[dict]:
    df = registry.events[registry.events["form"].astype(bool)].sort_values("event_date")
    return [{"id": e["event_id"], "name": e["event_name"], "date": e["event_date"].isoformat(),
             "type": e["event_type"], "demo": bool(e["demo"])} for e in df.to_dict("records")]


class IntegrationPayload(BaseModel):
    source: str = "이음러닝 신청 어드민"
    rows: list[dict]


def _verify(raw: bytes, signature: str | None) -> None:
    """IEUM_HOOK_SECRET이 있으면 서명을 요구합니다. 없으면 개발, 데모 모드로 통과시킵니다."""
    if not integration.verify_signature(raw, signature, os.environ.get("IEUM_HOOK_SECRET")):
        raise HTTPException(401, "서명이 맞지 않습니다. X-Signature: sha256=<HMAC-SHA256(본문, IEUM_HOOK_SECRET)>")


def _triage_new_questions(conn, rows: list[dict]) -> list[dict]:
    """19종과 글자가 다른 사전 질문을 분류해 둡니다. 확신도가 낮으면 검수 대기로 남습니다."""
    from ieum.core.records import question_id_for
    done = []
    for text in dict.fromkeys((r.get("question") or "").strip() for r in rows):
        if not text or question_id_for(text) or store.question_triage(conn, text):
            continue
        out, mode, run_id = triage_question(text, conn=conn)
        store.save_question_triage(conn, text, out["question_id"], out["needs_sales"], float(out["confidence"]),
                                   out.get("reason", ""), mode, run_id)
        done.append({"question": text, **out, "mode": mode,
                     "applied": bool(out["question_id"]) and out["confidence"] >= store.TRIAGE_AUTO_CONFIDENCE})
    return done


@app.post("/api/integrations/registrations/{event_id}")
async def receive_registrations(event_id: str, request: Request, as_of: str | None = None,
                                x_signature: str | None = Header(None),
                                idempotency_key: str | None = Header(None)):
    """기존 신청 시스템의 트리거. 신청 명단을 받아 연락처에 합치고 입장 코드, QR 주소를 돌려줍니다.

    - X-Signature: IEUM_HOOK_SECRET이 설정되어 있으면 필수 (HMAC-SHA256)
    - Idempotency-Key: 같은 키로 다시 보내면 처음 응답을 그대로 돌려줍니다 (재시도 안전)
    """
    raw = await request.body()
    _verify(raw, x_signature)
    body = IntegrationPayload(**json.loads(raw or b"{}"))
    return _receive(event_id, body, as_of, idempotency_key)


def _receive(event_id: str, body: IntegrationPayload, as_of: str | None, idempotency_key: str | None = None) -> dict:
    if event_id not in {e["id"] for e in _form_events()}:
        raise HTTPException(404, "연동된 예정 행사가 아닙니다.")
    key = f"{event_id}:{idempotency_key}" if idempotency_key else None
    with store.connect() as conn:
        if key and (prev := store.idempotent_response(conn, key)):
            return prev | {"replayed": True}
        result = integration.receive(conn, event_id, body.rows, body.source, _stamp(as_of))
        result["triaged_questions"] = _triage_new_questions(conn, body.rows)
        store.audit(conn, body.source, "integration.registrations", event_id,
                    {"rows": len(body.rows), "triaged": len(result["triaged_questions"])})
        if key:
            store.remember_response(conn, key, result)
    refresh()
    return result


@app.post("/api/integrations/demo/{event_id}")
def simulate_registrations(event_id: str, as_of: str | None = None):
    """데모: 기존 신청 시스템이 명단을 보낸 것처럼 시뮬레이션합니다."""
    return _receive(event_id, IntegrationPayload(source="이음러닝 신청 어드민 (데모 시뮬레이션)",
                                                 rows=integration.demo_rows(registry)), as_of)


@app.get("/api/integrations/schema")
def integration_schema():
    return {"fields": integration.FIELDS, "endpoint": "/api/integrations/registrations/{event_id}",
            "returns": "참가자별 입장 코드(code)와 QR 주소(ticket_url) — 기존 시스템의 참가 확정 메일에 넣습니다."}


def _registration_view(reg: dict) -> dict:
    import segno
    ev = registry.event(reg["event_id"])
    return {**reg, "event": {"id": reg["event_id"], "name": ev["event_name"], "date": ev["event_date"].isoformat()},
            "role_label": ROLE_LABELS.get(reg["role"] or registry.people[reg["email"]].audience or "", "-"),
            "qr_svg": segno.make(f"IEUM:{reg['token']}", error="m").svg_inline(scale=6, dark="#0E1612", border=2)}


@app.get("/api/registrations/{token}")
def registration_detail(token: str):
    with store.connect() as conn:
        reg = store.registration(conn, token)
    if not reg:
        raise HTTPException(404)
    return _registration_view(reg)


@app.get("/api/onsite")
def onsite():
    out = []
    with store.connect() as conn:
        for e in _form_events():
            regs = store.registrations(conn, e["id"])
            ns = store.notes(conn, e["id"])
            out.append({**e, "registered": len(regs), "checked_in": sum(bool(r["checked_in_at"]) for r in regs),
                        "notes": len(ns), "follow_ups": sum(n["follow_up"] for n in ns),
                        "last_sync": store.last_integration(conn, e["id"])})
    return out


@app.get("/api/onsite/{event_id}")
def onsite_detail(event_id: str, as_of: str | None = None):
    d = _as_of(as_of)
    with store.connect() as conn:
        regs = store.registrations(conn, event_id)
        ns = store.notes(conn, event_id)
    note_count = {}
    for n in ns:
        note_count[n["email"]] = note_count.get(n["email"], 0) + 1
    return {
        "event": next((e for e in _form_events() if e["id"] == event_id), None),
        "attendees": [{"token": r["token"], "code": r["code"], "name": r["name"], "company": r["company"],
                       "title": r["title"], "role_label": ROLE_LABELS.get(registry.people[r["email"]].audience or "", "-"),
                       "email": r["email"],
                       "checked_in_at": r["checked_in_at"], "notes": note_count.get(r["email"], 0),
                       "prior_events": [registry.event(a.event_id)["event_name"]
                                        for a in registry.people[r["email"]].attendances
                                        if a.attended and a.event_id != event_id],
                       "score": cache.scores(d).get(r["email"]).total if cache.scores(d).get(r["email"]) else 0}
                      for r in regs],
        "notes": [{**n, "name": registry.people[n["email"]].name if n["email"] in registry.people else n["email"]}
                  for n in ns],
    }


def _invites(event_id: str, d: date) -> dict:
    event = next((e for e in _form_events() if e["id"] == event_id), None)
    if not event:
        raise HTTPException(404)
    with store.connect() as conn:
        registered = {r["email"] for r in store.registrations(conn, event_id)}
        leads = {h["email"] for h in store.handoffs(conn)} | {e for e, sc in cache.scores(d).items() if sc.qualified}
        drafted = {m["email"]: m["status"] for m in store.drafts(conn, event_id) if m["kind"] == "colleague_invite"}
    rec = ontology.invite_recommendations(registry, d, event, leads, registered)
    for item in rec["items"]:
        item["draft_status"] = drafted.get(item["contact"]["email"])
    return rec


@app.get("/api/onsite/{event_id}/invites")
def invite_recommendations(event_id: str, as_of: str | None = None):
    return _invites(event_id, _as_of(as_of))


class InviteRequest(BaseModel):
    emails: list[str]


@app.post("/api/onsite/{event_id}/invites")
def create_invites(event_id: str, body: InviteRequest, as_of: str | None = None):
    d = _as_of(as_of)
    rec = _invites(event_id, d)
    chosen = [i for i in rec["items"] if i["contact"]["email"] in set(body.emails) and not i["draft_status"]]
    with store.connect() as conn:
        return pipeline.create_invites(conn, registry, rec["event"], chosen, d)


class CheckIn(BaseModel):
    code: str  # QR 내용(IEUM:토큰) 또는 6자리 코드


@app.post("/api/checkin/{event_id}")
def checkin(event_id: str, body: CheckIn, as_of: str | None = None):
    key = body.code.strip().removeprefix("IEUM:")
    with store.connect() as conn:
        reg = store.registration(conn, key)
        if not reg or reg["event_id"] != event_id:
            raise HTTPException(404, "이 행사의 신청 정보를 찾지 못했습니다.")
        first = store.check_in(conn, reg["token"], _stamp(as_of))
        reg = store.registration(conn, reg["token"])
    refresh()
    p = registry.people[reg["email"]]
    prior = [registry.event(a.event_id)["event_name"] for a in p.attendances if a.attended and a.event_id != event_id]
    with store.connect() as conn:
        prev_notes = store.notes(conn, email=reg["email"])
    return {"first_check_in": first, "registration": {k: reg[k] for k in ("token", "name", "company", "title", "email",
                                                                           "checked_in_at", "question")},
            "role_label": ROLE_LABELS.get(reg["role"] or registry.people[reg["email"]].audience or "", "-"), "prior_events": prior,
            "interests": p.interests, "notes": prev_notes}


class Note(BaseModel):
    email: str
    note: str
    follow_up: bool = False
    staff: str = "한서윤"


@app.post("/api/notes/{event_id}")
def add_note(event_id: str, body: Note, as_of: str | None = None):
    if not body.note.strip():
        raise HTTPException(422, "메모 내용을 입력해 주세요.")
    note = body.note.strip()
    with store.connect() as conn:
        out, mode, run_id = triage_note(note, conn=conn, subject=f"{event_id}/{body.email}")
        request_kind = out["request"] if out["request"] != "none" else None
        store.add_note(conn, event_id, body.email, body.staff, note, body.follow_up, _stamp(as_of),
                       request_kind, out.get("evidence") or None, mode, run_id)
        store.audit(conn, body.staff, "note.add", f"{event_id}/{body.email}",
                    {"follow_up": body.follow_up, "request": request_kind, "mode": mode})
    refresh()
    handed = False
    if body.follow_up or request_kind:
        # 현장 약속은 바로 영업으로 넘깁니다 (사례 4: 3주 뒤 연락해서 놓침).
        d = _as_of(as_of)
        with store.connect() as conn:
            for h in sales.qualify(registry, d, scoring.model()["handoff_sla_days"], {}, cache.scores(d)):
                if h.email == body.email and not store.has_handoff(conn, h.email):
                    store.save_handoff(conn, h)
                    handed = True
    return {"ok": True, "handed_off": handed, "detected": request_kind, "evidence": out.get("evidence") or None,
            "follow_up_promised": out.get("follow_up_promised", False), "mode": mode, "run_id": run_id}


# ── 에이전트, 감사 기록 ────────────────────────────────────────────────

class QuestionIn(BaseModel):
    question: str


class TriageReview(BaseModel):
    text: str
    question_id: str | None = None
    needs_sales: bool


@app.get("/api/agents")
def agents_status():
    with store.connect() as conn:
        return {"llm": agent_llm.describe(), "runs": store.agent_runs(conn, limit=30),
                "question_triage": store.question_triage(conn), "auto_confidence": store.TRIAGE_AUTO_CONFIDENCE}


@app.post("/api/agents/question-triage")
def agents_question_triage(body: QuestionIn):
    """새 사전 질문 하나를 분류해 검수 대기 목록에 넣습니다."""
    text = body.question.strip()
    if not text:
        raise HTTPException(422, "질문을 입력해 주세요.")
    with store.connect() as conn:
        out, mode, run_id = triage_question(text, conn=conn)
        store.save_question_triage(conn, text, out["question_id"], out["needs_sales"], float(out["confidence"]),
                                   out.get("reason", ""), mode, run_id)
    return {**out, "mode": mode, "run_id": run_id}


@app.post("/api/agents/question-triage/review")
def agents_question_review(body: TriageReview):
    """사람이 분류를 확정합니다. 확정한 결과는 확신도와 관계없이 개인화에 씁니다."""
    if body.question_id and body.question_id not in {q["id"] for q in question_map()}:
        raise HTTPException(422, "없는 질문 종류입니다.")
    with store.connect() as conn:
        if not store.question_triage(conn, body.text):
            raise HTTPException(404, "분류 기록이 없는 질문입니다.")
        store.review_question_triage(conn, body.text, body.question_id, body.needs_sales)
        store.audit(conn, "검토자", "triage.review", body.text[:80], {"question_id": body.question_id})
    refresh()
    return {"ok": True}


@app.get("/api/audit")
def audit(limit: int = 100):
    with store.connect() as conn:
        return {"entries": store.audit_log(conn, limit)}


# ── 화면 ───────────────────────────────────────────────────────────────

DIST = WEB_DIST
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        target = DIST / path
        return FileResponse(target if path and target.is_file() else DIST / "index.html")
