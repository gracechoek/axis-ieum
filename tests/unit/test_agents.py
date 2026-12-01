"""에이전트(현장 메모, 사전 질문 분류), 연동 보안, 감사 기록.

LLM은 네트워크 없이 검증합니다: 제공자 클라이언트의 _post를 바꿔 끼워 각 API 문서 형식의 가짜 응답을 돌려줍니다.
"""

import json
import sqlite3
from datetime import date

import pytest

from ieum.agents import llm
from ieum.agents.llm import AnthropicClient, GeminiClient, OpenAIClient, describe, get_client
from ieum.agents.note_triage import NoteTriageAgent, rule_triage as note_rule, triage_note
from ieum.agents.question_triage import QuestionTriageAgent, rule_triage as question_rule, triage_question
from ieum.connectors import registration_admin as integration
from ieum.core import scoring
from ieum.core.records import StaffNote, build_registry, question_id_for
from ieum.settings import question_map
from ieum.storage import store


@pytest.fixture(scope="module")
def registry():
    return build_registry()


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "default_path", lambda: tmp_path / "t.db")
    with store.connect() as conn:
        yield conn


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    for k in ("LLM_PROVIDER", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
              "AGENT_MODEL", "AGENT_MODE", "OPENAI_STORE", "GEMINI_STORE", "IEUM_HOOK_SECRET"):
        monkeypatch.delenv(k, raising=False)


class Fake:
    """Anthropic 형식 응답을 순서대로 돌려주는 가짜 클라이언트."""
    provider, model = "fake", "fake-1"

    def __init__(self, *outputs):
        self.outputs = list(outputs)

    def create(self, system, messages, tools, max_tokens=1500):
        out = self.outputs.pop(0)
        if isinstance(out, dict) and "stop_reason" in out:
            return out
        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}


# 1. 현장 메모 분류

@pytest.mark.parametrize("note, want", [
    ("다음 주까지 견적서 보내 달라고 하심", "quote"),
    ("회사 소개서 메일로 요청", "brochure"),
    ("1월에 방문 미팅 원하심", "meeting"),
    ("소개서는 필요 없다고 하셨음", "none"),
    ("견적은 아직 아니라고 하심. 내년에 다시", "none"),
    ("세션이 좋았다고 함", "none"),
])
def test_note_rules_find_explicit_requests_and_respect_negation(note, want):
    out = note_rule(note)
    assert out["request"] == want
    if want != "none":
        assert out["evidence"] and out["evidence"] in note


def test_note_llm_output_must_quote_the_note(db):
    note = "팀장님이 견적 문의하심"
    ok = NoteTriageAgent().run({"note": note}, conn=db, client=Fake(
        {"request": "quote", "follow_up_promised": False, "evidence": "견적 문의하심", "reason": "견적"}))
    assert (ok.mode, ok.status, ok.output["request"]) == ("llm", "ok", "quote")
    # 메모에 없는 문구를 근거로 대면 버리고 규칙으로 처리합니다.
    bad = NoteTriageAgent().run({"note": note}, conn=db, client=Fake(
        {"request": "meeting", "follow_up_promised": True, "evidence": "다음 주 미팅", "reason": "추측"}))
    assert bad.status == "rejected" and bad.output["request"] == "quote" and "근거" in bad.note
    runs = store.agent_runs(db, "note_triage")
    assert [r["status"] for r in runs] == ["rejected", "ok"] and runs[0]["output"]["request"] == "quote"


def test_note_request_makes_p1_without_the_checkbox(registry):
    """'후속 연락 약속'을 체크하지 않았어도 메모에 요청이 있으면 P1입니다 (사례 4)."""
    p = next(p for p in registry.people.values() if p.attended_events and not p.contacts and not p.surveys)
    as_of = date(2026, 9, 30)
    before = scoring.score(p, registry, as_of)
    p.staff_notes.append(StaffNote(p.attended_events[-1], date(2026, 9, 20), "한서윤", "견적서 보내 달라고 하심",
                                   False, "quote", "견적서 보내 달라고 하심"))
    try:
        after = scoring.score(p, registry, as_of)
        assert before.tier != 1 and after.tier == 1
        assert any("현장 메모에서 견적 요청 확인" in s.label and "견적서" in s.label for s in after.signals)
    finally:
        p.staff_notes.pop()


def test_note_without_request_changes_nothing(registry):
    p = next(p for p in registry.people.values() if p.attended_events and not p.contacts and not p.surveys)
    as_of = date(2026, 9, 30)
    before = scoring.score(p, registry, as_of)
    p.staff_notes.append(StaffNote(p.attended_events[-1], date(2026, 9, 20), "한서윤", "세션이 좋았다고 함", False))
    try:
        assert scoring.score(p, registry, as_of).tier == before.tier
    finally:
        p.staff_notes.pop()


# 2. 사전 질문 분류

def test_question_rules_never_auto_apply_a_wrong_kind():
    """규칙만으로는 다른 표현의 질문을 잘 못 맞춥니다. 대신 확신도가 낮아 자동 적용되지 않아야 합니다."""
    out = question_rule("보고서 자동화를 처음 시작할 때 무엇부터 하나요?")
    assert out["confidence"] < store.TRIAGE_AUTO_CONFIDENCE
    same = question_rule(question_map()[0]["text"])
    assert same["question_id"] == question_map()[0]["id"] and same["confidence"] == 1.0


def test_question_rules_flag_sales_words():
    assert question_rule("우리 회사 규모에 맞는 견적을 받아볼 수 있을까요?")["needs_sales"] is True
    assert question_rule("다른 회사는 생성형 AI 사용 금지 정책을 어떻게 풀었나요?")["needs_sales"] is False


def test_question_kind_decides_needs_sales_not_the_model(db):
    """종류가 정해지면 영업 여부는 설정(question_map.yaml)이 정합니다."""
    sales_q = next(q for q in question_map() if q.get("needs_sales"))
    out, mode, run_id = triage_question("교육 효과를 숫자로 보여 줄 수 있나요?", conn=db, client=Fake(
        {"question_id": sales_q["id"], "needs_sales": False, "confidence": 0.9, "reason": "같은 뜻"}))
    assert mode == "llm" and out["question_id"] == sales_q["id"] and out["needs_sales"] is True and run_id


def test_question_llm_may_use_the_kinds_tool(db):
    agent = QuestionTriageAgent()
    tool_call = {"stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": "t1", "name": "list_question_kinds", "input": {}}]}
    res = agent.run({"question": "직급별 활용 수준 비교 자료가 있나요?"}, conn=db, client=Fake(
        tool_call, {"question_id": "q11", "needs_sales": False, "confidence": 0.85, "reason": "수준 비교"}))
    assert res.status == "ok" and res.output["question_id"] == "q11"
    tool_turn = next(t for t in res.trace if t["role"] == "tool")
    assert len(json.loads(tool_turn["content"][0]["content"])) == len(question_map())   # 도구 결과(19종)가 기록에 남음


def test_question_llm_invalid_kind_falls_back(db):
    res = QuestionTriageAgent().run({"question": "견적을 받아볼 수 있나요?"}, conn=db,
                                    client=Fake({"question_id": "q99", "needs_sales": True, "confidence": 2, "reason": ""}))
    assert res.status == "rejected" and res.output["needs_sales"] is True and res.mode == "llm"


def test_confirmed_triage_feeds_personalisation(db):
    text = "다른 회사는 AI 사용 금지를 어떻게 풀었나요?"
    assert question_id_for(text) is None
    store.save_question_triage(db, text, "q07", False, 0.6, "비슷함", "rule", None)
    assert text not in store.form_data(db)["triage"]                     # 확신도 낮음: 검수 전에는 쓰지 않음
    store.review_question_triage(db, text, "q07", False)
    assert store.form_data(db)["triage"][text] == "q07"
    assert question_id_for(text, store.form_data(db)["triage"]) == "q07"
    store.save_question_triage(db, "비슷한 다른 질문", "q10", False, 0.9, "같은 뜻", "llm", None)
    assert store.form_data(db)["triage"]["비슷한 다른 질문"] == "q10"     # 확신도 높음: 바로 씀


def test_triaged_question_reaches_the_registry(db, monkeypatch):
    """신청 시스템에서 온 새 질문이 분류를 거쳐 개인화(질문 id)까지 이어집니다."""
    text = "다른 회사는 AI 사용 금지를 어떻게 풀었나요?"
    integration.receive(db, "E07", [{"name": "새 참가자", "email": "new@acme.example", "company": "(주)에이크미",
                                     "title": "팀장", "question": text, "consent_marketing": True}], "test", "2026-10-01")
    store.save_question_triage(db, text, "q07", False, 0.95, "같은 뜻", "llm", None)
    reg = build_registry(form=store.form_data(db))
    assert reg.people["new@acme.example"].attendance_for("E07").question_id == "q07"


# 3. 저장소, 연동 보안, 감사 기록

def test_old_database_gets_new_note_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE staff_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL, email TEXT NOT NULL, "
                "staff TEXT NOT NULL, note TEXT NOT NULL, follow_up INTEGER NOT NULL, created_at TEXT NOT NULL)")
    old.execute("INSERT INTO staff_notes (event_id, email, staff, note, follow_up, created_at) "
                "VALUES ('E07','a@b.example','한서윤','메모',0,'2026-10-22')")
    old.commit()
    old.close()
    with store.connect(path) as conn:
        n = store.notes(conn)[0]
        assert n["request"] is None and "evidence" in n
        store.add_note(conn, "E07", "a@b.example", "한서윤", "견적 요청", False, "2026-10-23", "quote", "견적 요청", "rule")
        assert store.notes(conn)[0]["request"] == "quote"


def test_signature_is_required_only_when_secret_is_set():
    body = json.dumps({"rows": []}).encode()
    assert integration.verify_signature(body, None, None)                    # 개발, 데모
    sig = integration.sign(body, "s3cret")
    assert integration.verify_signature(body, sig, "s3cret")
    assert not integration.verify_signature(body, None, "s3cret")
    assert not integration.verify_signature(body + b" ", sig, "s3cret")      # 본문이 바뀌면 거부
    assert not integration.verify_signature(body, integration.sign(body, "other"), "s3cret")


def test_idempotency_and_audit(db):
    store.remember_response(db, "E07:abc", {"created": 3})
    store.remember_response(db, "E07:abc", {"created": 99})                  # 처음 응답이 남습니다
    assert store.idempotent_response(db, "E07:abc") == {"created": 3}
    store.audit(db, "검토자", "review.send", "E01", {"sent": 12})
    e = store.audit_log(db)[0]
    assert (e["actor"], e["action"], e["detail"]["sent"]) == ("검토자", "review.send", 12)


# 4. LLM 제공자 (네트워크 없이 요청, 응답 형식 검증)

class Recorder:
    def __init__(self, responses):
        self.responses, self.payloads, self.urls, self.headers = list(responses), [], [], []

    def __call__(self, url, payload, headers):
        self.urls.append(url)
        self.payloads.append(json.loads(json.dumps(payload)))
        self.headers.append(headers)
        return self.responses.pop(0)


FINAL = {"question_id": "q07", "needs_sales": False, "confidence": 0.9, "reason": "같은 뜻"}


def test_openai_tool_loop_passes_reasoning_back_and_disables_store(db):
    client = OpenAIClient("sk-test")
    rec = Recorder([
        {"status": "completed", "output": [
            {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "enc"},
            {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "list_question_kinds", "arguments": "{}"}]},
        {"status": "completed", "output": [{"type": "message", "role": "assistant",
                                            "content": [{"type": "output_text", "text": json.dumps(FINAL)}]}]},
    ])
    client._post = rec
    res = QuestionTriageAgent().run({"question": "사용 금지 정책 사례?"}, conn=db, client=client)
    assert (res.mode, res.status, res.output["question_id"]) == ("llm", "ok", "q07")
    first, second = rec.payloads
    assert rec.urls[0].endswith("/v1/responses") and rec.headers[0]["Authorization"] == "Bearer sk-test"
    assert first["store"] is False and first["include"] == ["reasoning.encrypted_content"]
    assert [i.get("type", i.get("role")) for i in second["input"]] == ["user", "reasoning", "function_call", "function_call_output"]


def test_gemini_keeps_thought_signature(db):
    client = GeminiClient("g-key")
    model_turn = {"role": "model", "parts": [
        {"functionCall": {"name": "list_question_kinds", "args": {}}, "thoughtSignature": "sig-abc"}]}
    rec = Recorder([{"candidates": [{"content": model_turn}]},
                    {"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(FINAL)}]}}]}])
    client._post = rec
    res = QuestionTriageAgent().run({"question": "사용 금지 정책 사례?"}, conn=db, client=client)
    assert res.status == "ok"
    first, second = rec.payloads
    assert rec.headers[0]["x-goog-api-key"] == "g-key" and first["store"] is False
    assert "parameters" not in first["tools"][0]["functionDeclarations"][0]     # 인자 없는 도구
    assert second["contents"][1] == model_turn


def test_provider_error_falls_back_to_rules(db):
    client = AnthropicClient("a-key")

    def boom(*a):
        raise llm.LLMError("HTTP 529 overloaded")
    client._post = boom
    out, mode, run_id = triage_note("견적 요청하심", conn=db, client=client)
    assert out["request"] == "quote" and mode == "llm"
    assert store.agent_runs(db)[0]["status"] == "error"


def test_provider_selection(monkeypatch):
    assert get_client() is None and describe()["mode"] == "rule"
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    assert isinstance(get_client(), GeminiClient)
    monkeypatch.setenv("OPENAI_API_KEY", "o")
    assert isinstance(get_client(), OpenAIClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    assert isinstance(get_client(), AnthropicClient)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert isinstance(get_client(), OpenAIClient)
    monkeypatch.setenv("AGENT_MODE", "rule")
    assert get_client() is None
    monkeypatch.delenv("AGENT_MODE")
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    assert get_client() is None and "값 오류" in describe()["detail"]


# 5. API (FastAPI가 설치된 환경에서만)

def test_api_note_detects_request_and_hands_off(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from ieum.api import app as api
    monkeypatch.setattr(store, "default_path", lambda: tmp_path / "api.db")
    api.refresh()
    c = TestClient(api.app)
    row = {"name": "신규 참가자", "email": "new@acme.example", "company": "(주)에이크미", "title": "인사팀장",
           "question": "다른 회사는 AI 사용 금지를 어떻게 풀었나요?", "consent_marketing": True}
    r = c.post("/api/integrations/registrations/E07", json={"rows": [row]}, headers={"Idempotency-Key": "k1"}).json()
    assert r["created"] == 1 and r["triaged_questions"][0]["question"] == row["question"]
    again = c.post("/api/integrations/registrations/E07", json={"rows": [row]}, headers={"Idempotency-Key": "k1"}).json()
    assert again["replayed"] and again["created"] == 1
    c.post("/api/checkin/E07?as_of=2026-10-22", json={"code": r["tickets"][0]["code"]})
    out = c.post("/api/notes/E07?as_of=2026-10-22",
                 json={"email": "new@acme.example", "note": "소개서 보내 달라고 하심", "follow_up": False}).json()
    assert out["detected"] == "brochure" and out["handed_off"] and out["mode"] == "rule"
    lead = next(l for l in c.get("/api/leads?as_of=2026-10-22").json() if l["email"] == "new@acme.example")
    assert lead["priority"] == 1
    actions = [e["action"] for e in c.get("/api/audit").json()["entries"]]
    assert "note.add" in actions and "integration.registrations" in actions
    assert c.get("/api/agents").json()["llm"]["mode"] == "rule"


def test_api_rejects_unsigned_requests_when_secret_is_set(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from ieum.api import app as api
    monkeypatch.setattr(store, "default_path", lambda: tmp_path / "api.db")
    monkeypatch.setenv("IEUM_HOOK_SECRET", "s3cret")
    api.refresh()
    c = TestClient(api.app)
    body = json.dumps({"rows": []}).encode()
    assert c.post("/api/integrations/registrations/E07", content=body).status_code == 401
    ok = c.post("/api/integrations/registrations/E07", content=body,
                headers={"X-Signature": integration.sign(body, "s3cret"), "Content-Type": "application/json"})
    assert ok.status_code == 200
