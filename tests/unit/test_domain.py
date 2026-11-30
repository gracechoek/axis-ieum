from datetime import date, timedelta

import pytest

from ieum.core import analytics, content, drafts, newsletter, ontology, pipeline, policy, sales, scoring, style
from ieum.storage import store
from ieum.settings import question_map
from ieum.connectors.customer_files import company_key
from ieum.core.records import build_registry


@pytest.fixture(scope="module")
def registry():
    return build_registry()


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "OUTBOX_DIR", tmp_path / "outbox")
    with store.connect(tmp_path / "test.db") as c:
        yield c


# 1. 통합 기록: 자료설명서와 원본 집계에 맞는지

def test_registry_counts_match_source(registry):
    people = registry.people.values()
    assert len(registry.people) == 283
    assert sum(len(p.attended_events) for p in people) == 250  # 자료설명서: 참석 건수 250건
    assert sum(len(p.attendances) > 1 for p in people) == 22
    assert sum(p.consent for p in people) == 214


def test_company_variants_collapse():
    assert {company_key(n) for n in ["(주)가나다", "가나다㈜", "주식회사 가나다", "가나다"]} == {"가나다"}


def test_every_question_is_mapped(registry):
    unmapped = [a.question for p in registry.people.values() for a in p.attendances
                if a.question and not a.question_id]
    assert unmapped == []
    known = set(registry.articles["article_no"])
    assert all(set(q["articles"]) <= known for q in question_map())


def test_contacts_match_by_name_and_company_not_name_alone(registry):
    # 동명이인이 있으면 연락 기록은 (이름, 회사)가 모두 맞는 사람에게만 붙어야 합니다.
    by_name = {}
    for p in registry.people.values():
        by_name.setdefault(p.name, []).append(p)
    pairs = [ps for ps in by_name.values() if len({p.company_key for p in ps}) > 1 and any(p.contacts for p in ps)]
    assert pairs, "동명이인 · 연락 기록이 있는 데이터여야 합니다"
    for ps in pairs:
        for p in ps:
            assert all(c.event_id in {a.event_id for a in p.attendances} for c in p.contacts)
    assert registry.unmatched_contacts.empty


# 2. 개인화 초안

def _drafts_for(registry, event_id):
    return drafts.compose_event(registry, event_id, pipeline.thanks_date(registry, event_id))


def test_no_marketing_content_without_consent(registry):
    for event_id in registry.events["event_id"]:
        for d in _drafts_for(registry, event_id):
            person = registry.people[d.email]
            if not person.consent:
                assert d.kind == drafts.KIND_THANKS_OPS
                assert d.article_no is None and "글 추천" not in d.tags


def test_absent_without_consent_gets_nothing(registry):
    for event_id in registry.events["event_id"]:
        emails = {d.email for d in _drafts_for(registry, event_id)}
        for p in registry.participants(event_id):
            a = p.attendance_for(event_id)
            if not a.attended and not p.consent:
                assert p.email not in emails


def test_question_is_answered_first(registry):
    for event_id in registry.events[~registry.events["form"].astype(bool)]["event_id"]:
        for d in _drafts_for(registry, event_id):
            if not d.question_id:
                continue
            q = content.question(d.question_id)
            assert q["text"] in d.body
            if q.get("needs_sales"):
                # 영업 사항은 마케팅본부가 답하지 않습니다 (2026-11-29 고객 통화): 답 대신 담당자 연락 안내
                assert q["answer"] not in d.body and "담당자가 내용을 확인한 뒤" in d.body
                assert "영업 답변 예정" in d.tags and "질문에 대한 답" not in d.subject
            else:
                assert q["answer"] in d.body and d.body.index(q["answer"]) < d.body.index("발표 자료")


def test_articles_are_published_before_send_date(registry):
    for event_id in registry.events["event_id"]:
        send_on = pipeline.thanks_date(registry, event_id)
        for d in drafts.compose_event(registry, event_id, send_on):
            if d.article_no:
                assert registry.article(d.article_no)["published_on"] <= send_on


def test_repeat_attendee_is_recognised(registry):
    p = next(p for p in registry.people.values() if {"E01", "E05"} <= set(p.attended_events))
    d = next(d for d in _drafts_for(registry, "E05") if d.email == p.email)
    assert "재참석" in d.tags and registry.event("E01")["event_name"] in d.body


def test_all_generated_drafts_pass_style_check(registry):
    for event_id in registry.events["event_id"]:
        for d in _drafts_for(registry, event_id):
            assert d.issues == [], (d.draft_id, d.issues)


# 3. 글쓰기 기준 검사

@pytest.mark.parametrize("text, code", [
    ("획기적인 과정을 소개합니다.", "banned_phrase"),
    ("이음진단을 소개합니다.", "product_name"),
    ("감사합니다!!", "exclamation"),
    ("자료를 보내 드려요. 확인해 주세요.", "tone"),
])
def test_style_catches_violations(text, code):
    body = f"안녕하세요.\n\n감사 인사를 드리려고 연락드립니다. {text}"
    assert code in {i.code for i in style.check("제목", body)}


def test_style_flags_more_than_one_request():
    body = "연락드립니다.\n\n설문에 참여해 주시면 감사하겠습니다. 일정을 알려 주시면 좋겠습니다."
    assert "too_many_requests" in {i.code for i in style.check("제목", body)}


# 4. 승인 정책과 발송

def _messages(conn, registry, event_id):
    return pipeline.assess_all(conn, pipeline.ScoreCache(registry), store.drafts(conn, event_id))


def test_unreviewed_answers_need_review(registry, conn):
    pipeline.close_event(conn, registry, "E05")
    with_q = [m for m in _messages(conn, registry, "E05") if m["question_id"]]
    answered = [m for m in with_q if "영업 답변 예정" not in m["tags"]]
    assert answered and all("unreviewed_answer" in {f.code for f in m["findings"]} for m in answered)
    assert all("unreviewed_answer" not in {f.code for f in m["findings"]} for m in with_q if m not in answered)
    for q in question_map():
        store.set_answer_reviewed(conn, q["id"], True)
    after = [m for m in _messages(conn, registry, "E05") if m["question_id"]]
    assert all("unreviewed_answer" not in {f.code for f in m["findings"]} for m in after)


def test_policy_levels():
    base = {"issues": [], "question_id": None, "tags": [], "email": "a@x"}
    assert policy.assess(base, set(), set())[0] == policy.AUTO
    assert policy.assess(base | {"tags": ["대상 독자 추정"]}, set(), set())[0] == policy.REVIEW
    assert policy.assess(base, set(), {"a@x"})[0] == policy.REVIEW
    assert policy.assess(base | {"issues": ["금지 표현"], "tags": ["대상 독자 추정"]}, set(), set())[0] == policy.BLOCK


def test_blocked_message_cannot_be_approved_via_api(registry, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from ieum.api import app as api
    db = tmp_path / "api.db"
    monkeypatch.setattr(store, "default_path", lambda: db)
    with store.connect() as c:
        pipeline.close_event(c, registry, "E05")
        m = store.drafts(c, "E05")[0]
        body = m["body"] + " 놓치지 마세요!!"
        store.update_draft(c, m["draft_id"], m["subject"], body, [i.message for i in style.check(m["subject"], body)])
    client = TestClient(api.app)
    assert client.post(f"/api/messages/{m['draft_id']}/approve").status_code == 409
    assert client.get(f"/api/messages/{m['draft_id']}").json()["level"] == "block"


def test_approved_drafts_are_not_overwritten(registry, conn):
    pipeline.close_event(conn, registry, "E05")
    first = store.drafts(conn, "E05")[0]
    store.set_status(conn, [first["draft_id"]], "approved")
    pipeline.close_event(conn, registry, "E05")
    assert store.drafts(conn, "E05", "approved")[0]["draft_id"] == first["draft_id"]


def test_followup_never_repeats_an_article_and_respects_gap(registry, conn):
    for q in question_map():
        store.set_answer_reviewed(conn, q["id"], True)
    pipeline.run_demo(conn, registry)
    by_email = {}
    for d in store.drafts(conn):
        by_email.setdefault(d["email"], []).append(d)
    gap = policy.policies()["frequency"]["min_gap_days"]
    for email, ds in by_email.items():
        arts = [d["article_no"] for d in ds if d["article_no"]]
        assert len(arts) == len(set(arts)), email
        follow = [date.fromisoformat(d["scheduled_on"]) for d in ds if d["kind"] == "content_followup"]
        others = [date.fromisoformat(d["scheduled_on"]) for d in ds if d["kind"] != "content_followup"]
        for f in follow:
            assert all(abs((f - o).days) >= gap for o in others), email


def test_respect_gap_moves_past_clashes():
    d = date(2026, 7, 23)
    assert pipeline.respect_gap(d, [date(2026, 7, 24)], 7) == date(2026, 7, 31)
    assert pipeline.respect_gap(d, [date(2026, 7, 1)], 7) == d


# 5. 리드 점수와 영업 전달

def test_score_ignores_future_signals(registry):
    # E02(07-23)와 E03(08-13)에 모두 참석한 사람: 7/26에는 1회, 8/20에는 2회로 셉니다.
    p = next(p for p in registry.people.values() if {"E02", "E03"} <= set(p.attended_events) and len(p.attended_events) == 2)
    early = scoring.score(p, registry, date(2026, 7, 26))
    late = scoring.score(p, registry, date(2026, 8, 20))
    assert "행사 참석 1회" in {s.label for s in early.signals}
    assert "행사 참석 2회" in {s.label for s in late.signals}
    assert early.total < late.total


def test_contact_requests_are_handed_off_from_the_response_date(registry, conn):
    pipeline.run_demo(conn, registry)
    leads = {h["email"]: h for h in store.handoffs(conn)}
    for p in registry.people.values():
        for s in p.surveys:
            if s.wants_contact:
                h = leads[p.email]
                assert h["priority"] <= 2                               # P1(현장 요청) 또는 P2(설문 연락 희망)
                assert date.fromisoformat(h["created_on"]) <= s.responded_on
                assert (date.fromisoformat(h["due_on"]) - date.fromisoformat(h["created_on"])).days == 7


def test_each_contact_is_handed_off_once(registry, conn):
    pipeline.run_demo(conn, registry)
    emails = [h["email"] for h in store.handoffs(conn)]
    assert len(emails) == len(set(emails))


def test_handoff_card_explains_the_score(registry):
    h = sales.qualify(registry, date(2026, 9, 30), 7, {})[0]
    assert {"signals", "questions", "surveys", "prior_contacts"} <= set(h.card)
    assert sum(s["points"] for s in h.card["signals"]) >= min(h.card["score"], 100)


def test_tiers_follow_client_priority_order(registry):
    """고객 기준: 현장·메일 요청 > 설문 연락 희망 > 도입 긍정 > 구체적 질문 > 재참석·의사결정자."""
    d = date(2026, 9, 30)
    for p in registry.people.values():
        sc = scoring.score(p, registry, d)
        surveys = [s for s in p.surveys if s.responded_on and s.responded_on <= d]
        if any(s.wants_contact for s in surveys) and sc.tier is not None:
            assert sc.tier <= 2
        if sc.tier == 4:
            assert not any(s.adoption in ("예", "검토 중") for s in surveys) and not any(s.wants_contact for s in surveys)
    # 같은 사람이라면 구체적 질문(15)이 2회 이상 참석(10)보다, 도입 긍정(20~30)이 질문보다 무겁습니다.
    eng = scoring.model()["engagement"]
    assert eng["adoption"]["검토 중"] > eng["asked_question"] > eng["repeat_attendance"]


def test_sales_questions_are_handed_off(registry):
    d = date(2026, 9, 30)
    sales_q = scoring.model()["triggers"]["sales_question"]
    for p in registry.people.values():
        asked = [a for a in p.attendances if a.attended and a.question_id
                 and content.question(a.question_id).get("needs_sales")]
        if asked and scoring._attended_by(p, registry, d):
            assert sales_q in scoring.score(p, registry, d).triggers


# 6. 지표

def test_simulated_lead_closures_are_excluded_from_sla(registry, conn):
    pipeline.run_demo(conn, registry)
    h = store.handoffs(conn)[0]
    store.close_handoff(conn, h["email"], h["event_id"], date.fromisoformat(h["due_on"]),
                        analytics.SIMULATED_NOTE + ": 가정")
    k = analytics.kpis(conn, registry, date(2026, 9, 30))["leads"]
    assert k["closed"] == 0 and k["simulated"] == 1


# 7. 표준 신청 양식 · QR 체크인 · 직원 메모

def test_integration_checkin_note_flow(tmp_path, monkeypatch):
    """기존 신청 시스템이 명단을 보냄 → 입장 코드 · QR 반환 → 체크인 → 직원 메모 → 영업 전달."""
    from fastapi.testclient import TestClient
    from ieum.api import app as api
    monkeypatch.setattr(store, "default_path", lambda: tmp_path / "api.db")
    api.refresh()
    c = TestClient(api.app)
    row = {"name": "신규 참가자", "email": "New@acme.example", "company": "(주)에이크미", "title": "인사팀장",
           "question": None, "consent_marketing": True}
    assert c.post("/api/integrations/registrations/E01", json={"rows": [row]}).status_code == 404   # 지난 행사는 연동 대상 아님
    r = c.post("/api/integrations/registrations/E07", json={"rows": [row]}).json()
    assert r["created"] == 1 and r["tickets"][0]["code"] and "/ticket/" in r["tickets"][0]["ticket_url"]
    again = c.post("/api/integrations/registrations/E07", json={"rows": [row | {"consent_sales": False}]}).json()
    assert again["created"] == 0 and again["updated"] == 1 and again["tickets"][0]["code"] == r["tickets"][0]["code"]
    code = r["tickets"][0]["code"]
    first = c.post("/api/checkin/E07?as_of=2026-10-22", json={"code": code}).json()
    assert first["first_check_in"] and not c.post("/api/checkin/E07?as_of=2026-10-22", json={"code": code.lower()}).json()["first_check_in"]
    person = api.registry.people["new@acme.example"]
    assert person.audience == "HR 담당자"                    # 직무가 없으면 직함에서 추정
    assert person.attendance_for("E07").attended and person.consent_sales is False
    assert c.get("/api/onsite").json()[0]["last_sync"]["received"] == 1
    # 영업 연락 미동의여도 현장에서 약속한 후속 연락은 본인 요청이므로 전달합니다.
    assert c.post("/api/notes/E07?as_of=2026-10-22", json={"email": "new@acme.example", "note": "견적 요청", "follow_up": True}).json()["handed_off"]
    lead = next(l for l in c.get("/api/leads?as_of=2026-10-22").json() if l["email"] == "new@acme.example")
    assert lead["priority"] == 1 and lead["due_on"] == "2026-10-29"
    assert c.post("/api/register/E07", json=row).status_code in (404, 405)   # 자체 신청 양식은 없음


def test_declared_interest_avoids_inferred_targeting(registry):
    p = next(p for p in registry.people.values() if not p.interests and p.consent and p.attended_events)
    p.declared_interests = ["교육 효과 측정"]
    try:
        d = drafts.compose(p, p.attended_events[0], registry, date(2026, 9, 30))
        assert "대상 독자 추정" not in d.tags
    finally:
        p.declared_interests = []


# 8. 온톨로지

def test_ontology_mappings_cover_the_data(registry):
    o = ontology.ontology()
    assert all(ontology.industry_of(p.company)[0] for p in registry.people.values())
    assert {q["id"] for q in question_map()} == set(o["question_stages"])
    assert set(registry.articles["topic"]) - {"행사 후기"} == set(o["topic_products"])
    assert set(o["buying_roles"]) == {p.audience for p in registry.people.values()}


def test_insight_paths_explain_the_stage(registry):
    d = date(2026, 9, 30)
    for p in registry.people.values():
        i = ontology.person_insight(p, registry, d)
        if i["stage"]:
            assert i["stage_paths"] and all(path[-1]["node"] in ontology.ontology()["stage_order"] for path in i["stage_paths"])
            assert i["stage"] in {path[-1]["node"] for path in i["stage_paths"]}
        for prod in i["products"]:
            assert all(path[-1]["node"] == prod["product"] for path in prod["paths"])


def test_next_action_never_discourages_contact(registry, conn):
    # 연락 여부는 리드 기준이 정하고, 온톨로지는 접근 방식만 제안합니다 (연락을 요청한 사람에게 '연락 보류'를 권하지 않음).
    pipeline.run_demo(conn, registry)
    for h in store.handoffs(conn):
        action = ontology.person_insight(registry.people[h["email"]], registry, date(2026, 9, 30))["next_action"]
        assert "연락보다" not in action and "보류" not in action


def test_buying_committee_gaps(registry):
    complete = [a for a in (ontology.account_insight(k, registry, date(2026, 9, 30)) for k in registry.accounts)
                if a["committee_complete"]]
    assert complete and all(set(a["roles"]) >= {"후원자", "구매자"} and a["action"] is None for a in complete)
    gaps = [ontology.account_insight(k, registry, date(2026, 9, 30)) for k, v in registry.accounts.items() if len(v) > 1]
    for a in gaps:
        if a["roles"] and not a["committee_complete"]:
            assert a["action"] and a["missing_core"]


def test_upcoming_event_is_not_in_results_before_it_happens(registry, conn):
    """예정 행사(E07)의 체크인은 그 이전 기준일의 성과·생애주기에 들어가지 않습니다."""
    from ieum.core.records import build_registry
    newcomer = next(p for p in registry.people.values() if not p.attended_events and p.audience)
    form = {"registrations": [{"event_id": "E07", "email": newcomer.email, "name": newcomer.name, "company": newcomer.company,
                               "title": newcomer.title, "role": newcomer.audience, "interests": [], "question": None,
                               "consent_marketing": True, "consent_sales": True, "checked_in_at": "2026-10-22T13:40:00"}],
            "notes": []}
    reg = build_registry(form=form)
    assert reg.people[newcomer.email].attendance_for("E07").attended
    assert analytics.lifecycle(conn, reg, date(2026, 9, 30))[0]["count"] == 232
    assert analytics.lifecycle(conn, reg, date(2026, 10, 23))[0]["count"] == 233
    assert "E07" not in {r["event_id"] for r in analytics.event_rows(conn, reg, date(2026, 9, 30))}


E07 = {"id": "E07", "name": "CEO 인사이트 특강 (대구)", "type": "대표 특강", "date": "2026-10-22"}


def _recs(registry, registered=frozenset(), as_of=date(2026, 9, 30)):
    leads = {e for e, sc in scoring.score_all(registry, as_of).items() if sc.qualified}
    return ontology.invite_recommendations(registry, as_of, E07, leads, set(registered))


def test_invite_recommendations_follow_the_rules(registry):
    rec = _recs(registry)
    assert rec["roles"] == ["후원자"] and rec["items"]
    assert len({i["key"] for i in rec["items"]}) == len(rec["items"])              # 한 회사에 한 명
    for i in rec["items"]:
        p = registry.people[i["contact"]["email"]]
        assert p.consent and scoring._attended_by(p, registry, date(2026, 9, 30))
        assert i["missing_role"] == "후원자" and i["contact"]["buying_role"] != "후원자"
        assert i["qualified"] or i["stage"] in ("검토", "결정")
        assert i["paths"][0][-1]["node"] == E07["name"]                             # 근거: 계정 → 빠진 역할 → 맞는 행사
    first = rec["items"][0]["contact"]["email"]
    assert first not in {i["contact"]["email"] for i in _recs(registry, {first})["items"]}  # 이미 신청한 사람 제외


def test_invite_drafts_pass_style_and_hide_colleagues(registry):
    for i in _recs(registry)["items"]:
        d = drafts.compose_invite(registry.people[i["contact"]["email"]], i, E07, date(2026, 9, 30))
        assert d.issues == [] and d.kind == "colleague_invite"
        assert i["account"] not in d.body                                           # 회사 동료 정보를 드러내지 않음


def test_invites_respect_gap_and_event_deadline(registry, conn):
    pipeline.run_demo(conn, registry)
    items = _recs(registry)["items"]
    late = pipeline.create_invites(conn, registry, E07, items, date(2026, 10, 20))   # 행사 3일 전보다 늦음
    assert late["saved"] == 0 and len(late["skipped"]) == len(items)
    ok = pipeline.create_invites(conn, registry, E07, items, date(2026, 9, 30))
    assert ok["saved"] > 0
    gap = policy.policies()["frequency"]["min_gap_days"]
    for d in store.drafts(conn, "E07"):
        others = [date.fromisoformat(x["scheduled_on"]) for x in store.drafts(conn) if x["email"] == d["email"] and x["draft_id"] != d["draft_id"]]
        assert all(abs((date.fromisoformat(d["scheduled_on"]) - o).days) >= gap for o in others)


# 9. 뉴스레터

def test_newsletter_only_goes_to_consenting_people_and_matches_topic(registry):
    segments = newsletter.build_issue(registry, date(2026, 9, 1), date(2026, 9, 30))
    recipients = [e for s in segments for e in s.recipients]
    assert len(recipients) == len(set(recipients)) == 214
    for s in segments:
        if s.topic != newsletter.GENERAL:
            assert all(a["topic"] == s.topic for a in s.articles)


def test_ontology_graph_matches_lead_criteria():
    """그래프의 리드 표시는 리드 기준과 같고, 기준일 이후 행사 참석자는 들어가지 않습니다."""
    from datetime import date
    from ieum.core import ontology, scoring
    from ieum.core.records import build_registry
    reg = build_registry()
    d = date(2026, 9, 30)
    scores = scoring.score_all(reg, d)
    g = ontology.graph(reg, d, scores)
    ids = {n["id"] for n in g["nodes"]}
    assert all(e["s"] in ids and e["t"] in ids for e in g["edges"])
    leads = {n["props"]["email"] for n in g["nodes"] if n["cls"] == "Contact" and n["props"]["lead"]}
    assert leads == {e for e, s in scores.items() if s.qualified}
    early = ontology.graph(reg, date(2026, 7, 1), scoring.score_all(reg, date(2026, 7, 1)))
    assert sum(n["cls"] == "Contact" for n in early["nodes"]) < sum(n["cls"] == "Contact" for n in g["nodes"])
