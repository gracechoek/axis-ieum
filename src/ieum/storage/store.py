"""승인 상태, 답변 검수, 영업 전달 기록을 보관합니다.

저장소는 두 가지입니다 (ADR D34).
- 기본: SQLite 파일 (var/state). 로컬 개발, 테스트, Docker.
- IEUM_DATABASE_URL이 있으면 Postgres (Supabase). 서버리스(Vercel)처럼 파일이 남지 않는 곳.
SQL은 두 쪽에서 모두 도는 표준 문법만 씁니다 (UPSERT는 ON CONFLICT, 새 id는 RETURNING).

초안 상태: pending(승인 대기) → approved(승인) → sent(발송 기록), 또는 skipped(보내지 않음).
"""

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from ieum.settings import STATE_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts (
    draft_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    email TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    article_no INTEGER,
    question_id TEXT,
    tags TEXT NOT NULL,
    issues TEXT NOT NULL,
    scheduled_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    edited INTEGER NOT NULL DEFAULT 0,
    approved_at TEXT,
    sent_at TEXT
);
CREATE TABLE IF NOT EXISTS answer_reviews (
    question_id TEXT PRIMARY KEY,
    reviewed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS registrations (
    token TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    event_id TEXT NOT NULL,
    email TEXT NOT NULL,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    title TEXT,
    role TEXT,
    interests TEXT NOT NULL,
    question TEXT,
    consent_ops INTEGER NOT NULL,
    consent_marketing INTEGER NOT NULL,
    consent_sales INTEGER,
    created_at TEXT NOT NULL,
    checked_in_at TEXT,
    UNIQUE (event_id, email)
);
CREATE TABLE IF NOT EXISTS integration_log (
    id {PK},
    event_id TEXT NOT NULL,
    source TEXT NOT NULL,
    received INTEGER NOT NULL,
    created INTEGER NOT NULL,
    updated INTEGER NOT NULL,
    received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS staff_notes (
    id {PK},
    event_id TEXT NOT NULL,
    email TEXT NOT NULL,
    staff TEXT NOT NULL,
    note TEXT NOT NULL,
    follow_up INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_runs (
    id {PK},
    agent TEXT NOT NULL,
    mode TEXT NOT NULL,              -- llm | rule
    status TEXT NOT NULL,            -- ok | rejected | fallback | error
    subject TEXT,
    output TEXT,
    trace TEXT,
    note TEXT,
    started_at TEXT NOT NULL,
    ms INTEGER
);
CREATE TABLE IF NOT EXISTS question_triage (
    text TEXT PRIMARY KEY,           -- 질문 원문 (공백 정리)
    question_id TEXT,                -- question_map의 id, 맞는 게 없으면 NULL
    needs_sales INTEGER NOT NULL,
    confidence REAL NOT NULL,
    reason TEXT,
    mode TEXT NOT NULL,
    reviewed INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id {PK},
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS idempotency (
    key TEXT PRIMARY KEY,
    response TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
    email TEXT NOT NULL,
    event_id TEXT NOT NULL,
    reasons TEXT NOT NULL,
    priority INTEGER NOT NULL,
    card TEXT NOT NULL,
    created_on TEXT NOT NULL,
    due_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    contacted_on TEXT,
    note TEXT,
    PRIMARY KEY (email, event_id)
);
"""


def default_path() -> Path:
    return STATE_DIR / "ieum.db"


def database_url() -> str | None:
    return os.environ.get("IEUM_DATABASE_URL") or None


@contextmanager
def connect(path: Path | None = None):
    url = None if path else database_url()
    if url:
        conn = _PgConnection(url)
        try:
            yield conn
        finally:
            conn.close()
        return
    path = path or default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # 자동 커밋: 화면에서 st.rerun()이 블록을 예외로 빠져나가도 쓴 내용이 남도록 합니다.
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA.replace("{PK}", "INTEGER PRIMARY KEY AUTOINCREMENT"))
    _migrate(conn, {r[1] for r in conn.execute("PRAGMA table_info(staff_notes)")})
    try:
        yield conn
    finally:
        conn.close()


TABLES = ("drafts", "answer_reviews", "registrations", "integration_log", "staff_notes", "agent_runs",
          "question_triage", "audit_log", "idempotency", "handoffs")


def reset() -> None:
    """데모 상태를 처음부터. SQLite는 파일을 지우고, Postgres는 테이블을 지웁니다."""
    url = database_url()
    if not url:
        default_path().unlink(missing_ok=True)
        return
    conn = _PgConnection(url)
    try:
        for t in TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {t}")
    finally:
        conn.close()
    _PgConnection._ready.discard(url)


class _PgConnection:
    """psycopg 연결을 sqlite3와 같은 모양(execute, ? 자리표시자, 이름으로 읽는 행)으로 씁니다.

    Supabase는 서버리스에서 연결 풀러(Supavisor, 6543 포트, transaction 모드)를 쓰므로 준비된 문장을 끕니다.
    스키마는 프로세스마다 한 번만 확인합니다.
    """

    _ready: set[str] = set()

    def __init__(self, url: str):
        import psycopg
        from psycopg.rows import dict_row
        self._conn = psycopg.connect(url, autocommit=True, row_factory=dict_row, prepare_threshold=None)
        if url not in _PgConnection._ready:
            for stmt in SCHEMA.replace("{PK}", "BIGSERIAL PRIMARY KEY").split(";"):
                if stmt.strip():
                    self._conn.execute(stmt)
            # Supabase는 public 스키마를 REST API로 엽니다. RLS를 켜 두면 정책이 없는 한 anon 키로 읽을 수 없고,
            # 이 앱은 테이블 소유자로 접속하므로 영향이 없습니다.
            for t in TABLES:
                self._conn.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
            have = {r["column_name"] for r in self._conn.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'staff_notes'")}
            _migrate(self, have)
            _PgConnection._ready.add(url)

    def execute(self, sql: str, params=()):
        return self._conn.execute(_to_pg(sql), tuple(params))

    def close(self):
        self._conn.close()


def _to_pg(sql: str) -> str:
    """sqlite 자리표시자(?)를 psycopg 자리표시자(%s)로. 문자열 안의 %는 %%로 둡니다."""
    return re.sub(r"\?", "%s", sql.replace("%", "%%"))


TRIAGE_AUTO_CONFIDENCE = 0.8   # 이 이상이면 검수 전에도 개인화에 씁니다. 낮으면 검수 후에만.
_NOTE_COLUMNS = {"request": "TEXT", "evidence": "TEXT", "ai_mode": "TEXT", "ai_run": "INTEGER"}


def _migrate(conn, have: set[str]) -> None:
    """이미 만든 DB에도 새 열을 더합니다 (CREATE TABLE IF NOT EXISTS는 열을 추가하지 않음)."""
    for col, kind in _NOTE_COLUMNS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE staff_notes ADD COLUMN {col} {kind}")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def save_drafts(conn, drafts, scheduled_on: date) -> int:
    """승인 대기 초안을 저장합니다. 이미 승인·발송된 초안은 덮어쓰지 않습니다."""
    saved = 0
    for d in drafts:
        row = conn.execute("SELECT status FROM drafts WHERE draft_id = ?", (d.draft_id,)).fetchone()
        if row and row["status"] != "pending":
            continue
        conn.execute(
            "INSERT INTO drafts (draft_id, event_id, email, name, kind, subject, body, "
            "article_no, question_id, tags, issues, scheduled_on) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT (draft_id) DO UPDATE SET event_id=excluded.event_id, email=excluded.email, "
            "name=excluded.name, kind=excluded.kind, subject=excluded.subject, body=excluded.body, "
            "article_no=excluded.article_no, question_id=excluded.question_id, tags=excluded.tags, "
            "issues=excluded.issues, scheduled_on=excluded.scheduled_on, status='pending', edited=0, "
            "approved_at=NULL, sent_at=NULL",
            (d.draft_id, d.event_id, d.email, d.name, d.kind, d.subject, d.body, d.article_no,
             d.question_id, json.dumps(d.tags, ensure_ascii=False),
             json.dumps([i.message for i in d.issues], ensure_ascii=False), scheduled_on.isoformat()))
        saved += 1
    return saved


def drafts(conn, event_id: str | None = None, status: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM drafts WHERE 1=1", []
    if event_id:
        sql, args = sql + " AND event_id = ?", args + [event_id]
    if status:
        sql, args = sql + " AND status = ?", args + [status]
    rows = conn.execute(sql + " ORDER BY event_id, kind, name", args).fetchall()
    return [dict(r) | {"tags": json.loads(r["tags"]), "issues": json.loads(r["issues"])} for r in rows]


def update_draft(conn, draft_id: str, subject: str, body: str, issues: list[str]) -> None:
    conn.execute("UPDATE drafts SET subject = ?, body = ?, issues = ?, edited = 1 "
                 "WHERE draft_id = ? AND status = 'pending'",
                 (subject, body, json.dumps(issues, ensure_ascii=False), draft_id))


def set_status(conn, draft_ids: list[str], status: str) -> None:
    stamp = {"approved": "approved_at", "sent": "sent_at"}.get(status)
    for draft_id in draft_ids:
        if stamp:
            conn.execute(f"UPDATE drafts SET status = ?, {stamp} = ? WHERE draft_id = ?",
                         (status, _now(), draft_id))
        else:
            conn.execute("UPDATE drafts SET status = ? WHERE draft_id = ?", (status, draft_id))


def reviewed_answers(conn) -> set[str]:
    return {r["question_id"] for r in conn.execute("SELECT question_id FROM answer_reviews")}


def set_answer_reviewed(conn, question_id: str, reviewed: bool) -> None:
    if reviewed:
        conn.execute("INSERT INTO answer_reviews (question_id, reviewed_at) VALUES (?, ?) "
                     "ON CONFLICT (question_id) DO UPDATE SET reviewed_at=excluded.reviewed_at", (question_id, _now()))
    else:
        conn.execute("DELETE FROM answer_reviews WHERE question_id = ?", (question_id,))


def save_handoff(conn, handoff) -> bool:
    """새 리드면 저장하고 True. 이미 넘긴 사람이면 더 강한 신호가 들어온 경우 우선순위·사유·카드를 갱신합니다.
    연락 기한은 처음 넘긴 날 기준을 유지합니다 (한 사람에 리드 하나)."""
    row = conn.execute("SELECT priority FROM handoffs WHERE email = ?", (handoff.email,)).fetchone()
    reasons = json.dumps(handoff.reasons, ensure_ascii=False)
    card = json.dumps(handoff.card, ensure_ascii=False, default=str)
    if row:
        conn.execute("UPDATE handoffs SET reasons = ?, priority = CASE WHEN priority < ? THEN priority ELSE ? END, card = ? WHERE email = ?",
                     (reasons, handoff.priority, handoff.priority, card, handoff.email))
        return False
    conn.execute("INSERT INTO handoffs (email, event_id, reasons, priority, card, created_on, due_on) "
                 "VALUES (?,?,?,?,?,?,?)",
                 (handoff.email, handoff.event_id, reasons, handoff.priority, card,
                  handoff.created_on.isoformat(), handoff.due_on.isoformat()))
    return True


def has_handoff(conn, email: str) -> bool:
    return conn.execute("SELECT 1 FROM handoffs WHERE email = ?", (email,)).fetchone() is not None


def handoffs(conn, status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM handoffs" + (" WHERE status = ?" if status else "")
    rows = conn.execute(sql + " ORDER BY priority, due_on", (status,) if status else ()).fetchall()
    return [dict(r) | {"reasons": json.loads(r["reasons"]), "card": json.loads(r["card"])} for r in rows]


def close_handoff(conn, email: str, event_id: str, contacted_on: date, note: str) -> None:
    conn.execute("UPDATE handoffs SET status = 'contacted', contacted_on = ?, note = ? "
                 "WHERE email = ? AND event_id = ?", (contacted_on.isoformat(), note, email, event_id))


# ── 신청 · 체크인 · 직원 메모 ────────────────────────────────────────────

def _code(token: str) -> str:
    """입구에서 QR이 안 읽힐 때 직원이 직접 입력하는 6자리 코드."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 헷갈리는 0/O, 1/I 제외
    n = int(token, 16)
    return "".join(alphabet[(n >> (5 * i)) & 31] for i in range(6))


def save_registration(conn, event_id: str, form: dict) -> dict:
    """같은 행사에 같은 이메일로 다시 신청하면 내용을 갱신하고 QR은 그대로 둡니다."""
    import hashlib
    email = form["email"].strip().lower()
    row = conn.execute("SELECT token FROM registrations WHERE event_id = ? AND email = ?", (event_id, email)).fetchone()
    token = row["token"] if row else hashlib.sha1(f"{event_id}:{email}:reg".encode()).hexdigest()[:12]
    values = (event_id, email, form["name"].strip(), form["company"].strip(), (form.get("title") or "").strip() or None,
              form.get("role"), json.dumps(form.get("interests") or [], ensure_ascii=False),
              (form.get("question") or "").strip() or None, int(form.get("consent_ops", True)),
              int(form.get("consent_marketing", False)),
              None if form.get("consent_sales") is None else int(form["consent_sales"]))
    if row:
        conn.execute("UPDATE registrations SET event_id=?, email=?, name=?, company=?, title=?, role=?, interests=?, "
                     "question=?, consent_ops=?, consent_marketing=?, consent_sales=? WHERE token=?", values + (token,))
    else:
        conn.execute("INSERT INTO registrations (event_id, email, name, company, title, role, interests, question, "
                     "consent_ops, consent_marketing, consent_sales, token, code, created_at) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", values + (token, _code(token), _now()))
    return registration(conn, token)


def _reg_row(r) -> dict:
    return dict(r) | {"interests": json.loads(r["interests"]), "consent_ops": bool(r["consent_ops"]),
                      "consent_marketing": bool(r["consent_marketing"]),
                      "consent_sales": None if r["consent_sales"] is None else bool(r["consent_sales"])}


def registration(conn, token_or_code: str) -> dict | None:
    key = token_or_code.strip()
    r = conn.execute("SELECT * FROM registrations WHERE token = ? OR code = ?", (key.lower(), key.upper())).fetchone()
    return _reg_row(r) if r else None


def registrations(conn, event_id: str | None = None) -> list[dict]:
    sql = "SELECT * FROM registrations" + (" WHERE event_id = ?" if event_id else "") + " ORDER BY created_at"
    return [_reg_row(r) for r in conn.execute(sql, (event_id,) if event_id else ())]


def check_in(conn, token: str, at: str | None = None) -> bool:
    """체크인. 이미 체크인했으면 False (두 번 기록하지 않음). at: 기록 시각 (데모에서는 기준일)."""
    cur = conn.execute("UPDATE registrations SET checked_in_at = ? WHERE token = ? AND checked_in_at IS NULL",
                       (at or _now(), token))
    return cur.rowcount == 1


def add_note(conn, event_id: str, email: str, staff: str, note: str, follow_up: bool, at: str | None = None,
             request: str | None = None, evidence: str | None = None, ai_mode: str | None = None,
             ai_run: int | None = None) -> int:
    """request: 메모에서 찾은 명시적 요청(quote, brochure, meeting). evidence는 메모 안의 근거 문구."""
    cur = conn.execute("INSERT INTO staff_notes (event_id, email, staff, note, follow_up, created_at, request, evidence, "
                       "ai_mode, ai_run) VALUES (?,?,?,?,?,?,?,?,?,?) RETURNING id",
                       (event_id, email, staff, note, int(follow_up), at or _now(), request, evidence, ai_mode, ai_run))
    return cur.fetchone()["id"]


# ── 에이전트, 감사 기록 ─────────────────────────────────────────────────

def save_agent_run(conn, agent: str, mode: str, status: str, subject: str | None, output, trace, note: str | None,
                   started_at: str, ms: int) -> int:
    cur = conn.execute("INSERT INTO agent_runs (agent, mode, status, subject, output, trace, note, started_at, ms) "
                       "VALUES (?,?,?,?,?,?,?,?,?) RETURNING id",
                       (agent, mode, status, subject, json.dumps(output, ensure_ascii=False, default=str),
                        json.dumps(trace, ensure_ascii=False, default=str), note, started_at, ms))
    return cur.fetchone()["id"]


def agent_runs(conn, agent: str | None = None, limit: int = 50) -> list[dict]:
    sql, args = "SELECT * FROM agent_runs", []
    if agent:
        sql, args = sql + " WHERE agent = ?", [agent]
    rows = conn.execute(sql + " ORDER BY id DESC LIMIT ?", args + [limit]).fetchall()
    return [dict(r) | {"output": json.loads(r["output"] or "null"), "trace": json.loads(r["trace"] or "[]")} for r in rows]


def save_question_triage(conn, text: str, question_id: str | None, needs_sales: bool, confidence: float,
                         reason: str, mode: str, run_id: int | None) -> None:
    conn.execute("INSERT INTO question_triage (text, question_id, needs_sales, confidence, reason, mode, run_id, created_at) "
                 "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(text) DO UPDATE SET question_id=excluded.question_id, "
                 "needs_sales=excluded.needs_sales, confidence=excluded.confidence, reason=excluded.reason, "
                 "mode=excluded.mode, run_id=excluded.run_id, reviewed=0",
                 (text, question_id, int(needs_sales), confidence, reason, mode, run_id, _now()))


def question_triage(conn, text: str | None = None) -> list[dict]:
    if text is not None:
        rows = conn.execute("SELECT * FROM question_triage WHERE text = ?", (text,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM question_triage ORDER BY reviewed, confidence, created_at DESC").fetchall()
    return [dict(r) | {"needs_sales": bool(r["needs_sales"]), "reviewed": bool(r["reviewed"])} for r in rows]


def review_question_triage(conn, text: str, question_id: str | None, needs_sales: bool) -> None:
    """사람이 분류를 확정하거나 고칩니다."""
    conn.execute("UPDATE question_triage SET question_id=?, needs_sales=?, reviewed=1 WHERE text=?",
                 (question_id, int(needs_sales), text))


def audit(conn, actor: str, action: str, target: str | None = None, detail: dict | None = None) -> None:
    conn.execute("INSERT INTO audit_log (at, actor, action, target, detail) VALUES (?,?,?,?,?)",
                 (_now(), actor, action, target, json.dumps(detail or {}, ensure_ascii=False, default=str)))


def audit_log(conn, limit: int = 100) -> list[dict]:
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) | {"detail": json.loads(r["detail"] or "{}")} for r in rows]


def idempotent_response(conn, key: str) -> dict | None:
    r = conn.execute("SELECT response FROM idempotency WHERE key = ?", (key,)).fetchone()
    return json.loads(r["response"]) if r else None


def remember_response(conn, key: str, response: dict) -> None:
    conn.execute("INSERT INTO idempotency (key, response, created_at) VALUES (?,?,?) ON CONFLICT (key) DO NOTHING",
                 (key, json.dumps(response, ensure_ascii=False, default=str), _now()))


def form_data(conn) -> dict:
    """통합 기록에 합칠 표준 신청 양식 데이터."""
    triage = {r["text"]: r["question_id"] for r in question_triage(conn)
              if r["question_id"] and (r["reviewed"] or r["confidence"] >= TRIAGE_AUTO_CONFIDENCE)}
    return {"registrations": registrations(conn), "notes": notes(conn), "triage": triage}


def notes(conn, event_id: str | None = None, email: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM staff_notes WHERE 1=1", []
    if event_id:
        sql, args = sql + " AND event_id = ?", args + [event_id]
    if email:
        sql, args = sql + " AND email = ?", args + [email]
    return [dict(r) | {"follow_up": bool(r["follow_up"])} for r in conn.execute(sql + " ORDER BY created_at DESC", args)]


def log_integration(conn, event_id: str, source: str, received: int, created: int, updated: int, at: str) -> None:
    conn.execute("INSERT INTO integration_log (event_id, source, received, created, updated, received_at) VALUES (?,?,?,?,?,?)",
                 (event_id, source, received, created, updated, at))


def last_integration(conn, event_id: str) -> dict | None:
    r = conn.execute("SELECT * FROM integration_log WHERE event_id = ? ORDER BY id DESC LIMIT 1", (event_id,)).fetchone()
    return dict(r) if r else None
