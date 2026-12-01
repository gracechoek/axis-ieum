"""에이전트 평가. `python -m ieum agents-eval`

보류 세트(tests/fixtures/agent_eval.yaml)로 현재 모드(LLM 또는 규칙)의 정확도를 잽니다.
질문 분류는 '자동 적용'(확신도 기준 이상)된 것 중 틀린 수를 따로 셉니다. 이것이 0이어야 검수 없이 써도 안전합니다.
"""

from pathlib import Path

import yaml

from ieum.agents.llm import describe
from ieum.agents.note_triage import triage_note
from ieum.agents.question_triage import triage_question
from ieum.settings import ROOT
from ieum.storage.store import TRIAGE_AUTO_CONFIDENCE

EVAL_PATH = ROOT / "tests" / "fixtures" / "agent_eval.yaml"


def run(path: Path = EVAL_PATH, client="auto") -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    notes = []
    for item in data["notes"]:
        out, mode, _ = triage_note(item["text"], client=client)
        notes.append({"text": item["text"], "want": item["request"], "got": out["request"], "ok": out["request"] == item["request"]})
    questions = []
    for item in data["questions"]:
        out, mode, _ = triage_question(item["text"], client=client)
        want = item["ids"] or [None]
        auto = out["question_id"] is not None and out["confidence"] >= TRIAGE_AUTO_CONFIDENCE
        questions.append({"text": item["text"], "want_ids": item["ids"], "got_id": out["question_id"],
                          "confidence": out["confidence"], "id_ok": out["question_id"] in want,
                          "sales_ok": out["needs_sales"] == item["needs_sales"], "auto": auto,
                          "auto_wrong": auto and out["question_id"] not in want})
    sales_want = [q for q, item in zip(questions, data["questions"]) if item["needs_sales"]]
    return {
        "mode": describe()["detail"] if client == "auto" else ("규칙" if client is None else "지정 클라이언트"),
        "notes": {"accuracy": sum(n["ok"] for n in notes) / len(notes), "n": len(notes),
                  "misses": [n for n in notes if not n["ok"]]},
        "questions": {"id_accuracy": sum(q["id_ok"] for q in questions) / len(questions),
                      "sales_accuracy": sum(q["sales_ok"] for q in questions) / len(questions),
                      "sales_recall": sum(q["sales_ok"] for q in sales_want) / len(sales_want),
                      "auto_applied": sum(q["auto"] for q in questions),
                      "auto_wrong": sum(q["auto_wrong"] for q in questions), "n": len(questions),
                      "misses": [q for q in questions if not (q["id_ok"] and q["sales_ok"])]},
    }


def report(result: dict) -> str:
    n, q = result["notes"], result["questions"]
    lines = [f"에이전트 평가 ({result['mode']})",
             f"현장 메모 요청 분류: {n['accuracy']:.0%} ({n['n']}건)",
             f"사전 질문 종류: {q['id_accuracy']:.0%}, 영업 질문 판단: {q['sales_accuracy']:.0%} "
             f"(영업 질문 재현율 {q['sales_recall']:.0%}) ({q['n']}건)",
             f"검수 없이 자동 적용: {q['auto_applied']}건, 그중 틀림 {q['auto_wrong']}건"]
    for m in n["misses"]:
        lines.append(f"  메모 오분류: {m['text']} → {m['got']} (정답 {m['want']})")
    for m in q["misses"]:
        lines.append(f"  질문 오분류: {m['text']} → {m['got_id']} ({m['confidence']}) 정답 {m['want_ids'] or '없음'}")
    return "\n".join(lines)
