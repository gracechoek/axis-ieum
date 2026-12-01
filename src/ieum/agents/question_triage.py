"""사전 질문 분류.

question_map.yaml의 19종은 3분기 질문 원문과 글자가 같아야 맞춰집니다. 다음 행사(E07~)는 같은 뜻을 다른 말로
묻기 때문에, 원문이 다르면 개인화 답변도 영업 전달(needs_sales)도 빠집니다. 이 에이전트가 새 질문을 19종 중
하나로 맞추고, 영업이 답할 질문인지 판단합니다.

- 맞는 종류가 있으면 needs_sales는 그 종류의 설정값을 따릅니다 (정책은 설정이 정함).
- 맞는 종류가 없으면 question_id는 null이고, needs_sales는 에이전트 판단 + 사람 검수 대상입니다.
- 확신도가 store.TRIAGE_AUTO_CONFIDENCE보다 낮으면 사람이 검수한 뒤에만 개인화에 씁니다.
"""

from ieum.agents.runtime import Agent, Tool
from ieum.settings import question_map

_SALES_WORDS = ("견적", "비용", "가격", "계약", "기간", "일정", "맞춤", "반나절", "분량", "따로 받을", "리포트", "몇 시간",
                "커리큘럼", "과정 구성", "집합 교육", "온라인 과정", "도입하려면", "언제까지")


def _bigrams(text: str) -> set[str]:
    t = "".join(text.split())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def similarity(a: str, b: str) -> float:
    x, y = _bigrams(a), _bigrams(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def rule_triage(question: str, threshold: float = 0.35) -> dict:
    """글자 2개 단위 겹침으로 가장 가까운 종류를 찾습니다. 기준 미만이면 새 종류로 봅니다."""
    best = max(question_map(), key=lambda q: similarity(question, q["text"]))
    score = similarity(question, best["text"])
    if score >= threshold:
        return {"question_id": best["id"], "needs_sales": bool(best.get("needs_sales")), "confidence": round(score, 2),
                "reason": f"'{best['text']}'와 표현이 가장 가까움 (규칙)"}
    sales = any(w in question for w in _SALES_WORDS)
    return {"question_id": None, "needs_sales": sales, "confidence": round(score, 2),
            "reason": ("영업 판단 표현이 있음" if sales else "맞는 종류 없음") + " (규칙)"}


class QuestionTriageAgent(Agent):
    name = "question_triage"
    system = (
        "너는 B2B AI 교육 회사 '이음러닝'의 행사 사전 질문을 분류한다.\n"
        "list_question_kinds 도구로 질문 종류 19개를 보고, 새 질문과 뜻이 같은 종류를 하나 고른다. "
        "표현이 비슷해도 묻는 대상이 다르면 고르지 않는다. 맞는 것이 없으면 question_id는 null.\n"
        "needs_sales: 이음러닝이 회사 상황을 듣고 약속해야 답할 수 있는 질문(견적, 일정, 기간, 맞춤 제작, 과정 구성, "
        "제품 기능)이면 true. 일반 정보나 다른 회사 사례로 답할 수 있으면 false.\n"
        "confidence: 0에서 1 사이. 뜻이 확실히 같을 때만 0.8 이상.\n"
        '출력은 JSON 하나만: {"question_id": "q01"~"q19" 또는 null, "needs_sales": true|false, '
        '"confidence": 0.0~1.0, "reason": "한 문장"}'
    )

    def tools(self, ctx: dict) -> list[Tool]:
        kinds = [{"id": q["id"], "text": q["text"], "topic": q["topic"], "needs_sales": bool(q.get("needs_sales"))}
                 for q in question_map()]
        return [Tool("list_question_kinds", "사전 질문 종류 19개 (id, 대표 질문, 주제, 영업 답변 필요 여부)",
                     {"type": "object", "properties": {}}, lambda: kinds)]

    def prompt(self, ctx: dict) -> str:
        return f"새 사전 질문: {ctx['question']}"

    def fallback(self, ctx: dict) -> dict:
        return rule_triage(ctx["question"])

    def validate(self, ctx: dict, output: dict) -> list[str]:
        ids = {q["id"] for q in question_map()}
        problems = []
        if output.get("question_id") not in ids | {None}:
            problems.append(f"없는 종류: {output.get('question_id')}")
        c = output.get("confidence")
        if not isinstance(c, (int, float)) or not 0 <= c <= 1:
            problems.append("confidence는 0~1")
        if not isinstance(output.get("needs_sales"), bool):
            problems.append("needs_sales는 true 또는 false")
        return problems


def triage_question(question: str, conn=None, client="auto") -> tuple[dict, str, int | None]:
    """(결과, 모드, 실행 id). 종류가 정해지면 needs_sales는 설정값으로 맞춥니다."""
    res = QuestionTriageAgent().run({"question": question}, conn=conn, subject=question[:80], client=client)
    out = dict(res.output)
    if out.get("question_id"):
        q = next(q for q in question_map() if q["id"] == out["question_id"])
        out["needs_sales"] = bool(q.get("needs_sales"))
    return out, res.mode, res.run_id
