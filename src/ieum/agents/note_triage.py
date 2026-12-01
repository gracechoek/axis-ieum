"""현장 메모 분류.

직원이 체크인 화면에 남긴 자유 메모에서 명시적 요청(견적, 소개서, 미팅)을 찾습니다.
'후속 연락 약속'을 체크하지 않았어도 메모에 요청이 적혀 있으면 P1로 영업에 넘기기 위해서입니다
(사례 4: 현장에서 받은 요청을 3주 뒤에 연락해서 놓침).

근거 문구는 반드시 메모 안에 그대로 있어야 합니다. 그렇지 않은 LLM 출력은 버리고 규칙으로 처리합니다.
"""

import re

from ieum.agents.runtime import Agent

REQUESTS = ("quote", "brochure", "meeting")
_KEYWORDS = {
    "quote": ("견적", "가격", "비용", "단가", "금액", "예산 범위"),
    "brochure": ("소개서", "회사 소개", "브로셔", "제안서", "자료 보내", "자료를 보내", "자료 요청", "커리큘럼 보내"),
    "meeting": ("미팅", "방문", "만나", "상담", "통화 약속", "통화하기로", "데모 요청", "시연 요청"),
}
_NEGATIONS = ("필요 없", "필요없", "관심 없", "관심없", "안 해", "안해", "괜찮다고", "아직 아니", "보류", "거절", "원하지 않")
_PROMISE = ("연락 드리기로", "연락드리기로", "다시 연락", "보내 드리기로", "보내드리기로", "약속", "회신 드리기로")


def _clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.!?\n]|, |/", text) if c.strip()]


def rule_triage(note: str) -> dict:
    """키워드 규칙. 문장 단위로 보고, 같은 문장에 부정 표현이 있으면 요청으로 보지 않습니다."""
    found: list[tuple[int, str, str]] = []
    for clause in _clauses(note):
        if any(n in clause for n in _NEGATIONS):
            continue
        for kind, words in _KEYWORDS.items():
            for w in words:
                pos = clause.find(w)
                if pos >= 0:
                    found.append((note.find(clause) + pos, kind, clause))
                    break
    found.sort()
    promised = any(p in note for p in _PROMISE)
    if not found:
        return {"request": "none", "follow_up_promised": promised, "evidence": "", "reason": "요청 표현 없음 (규칙)"}
    _, kind, clause = found[0]
    return {"request": kind, "follow_up_promised": promised, "evidence": clause,
            "reason": f"'{clause}'에 요청 표현이 있음 (규칙)"}


class NoteTriageAgent(Agent):
    name = "note_triage"
    system = (
        "너는 B2B AI 교육 회사 '이음러닝'의 행사 현장 메모를 분류한다. 직원이 참석자와 나눈 대화를 짧게 적은 메모다.\n"
        "참석자가 명시적으로 요청한 것이 있는지만 판단한다. 추측하지 않는다.\n"
        "- quote: 견적, 가격, 비용을 알려 달라고 함\n"
        "- brochure: 회사 소개서, 제안서, 과정 자료를 보내 달라고 함\n"
        "- meeting: 미팅, 방문, 상담, 통화를 원함\n"
        "- none: 위에 해당하지 않음. 관심 표현만 있거나 거절했거나 나중에 보자고 한 경우도 none\n"
        "follow_up_promised: 직원이 다시 연락하거나 무언가 보내기로 약속했으면 true.\n"
        "evidence: 판단 근거가 된 메모 속 문구를 한 글자도 바꾸지 말고 그대로 옮긴다. none이면 빈 문자열.\n"
        '출력은 JSON 하나만: {"request": "quote|brochure|meeting|none", "follow_up_promised": true|false, '
        '"evidence": "...", "reason": "한 문장"}'
    )

    def prompt(self, ctx: dict) -> str:
        return f"현장 메모:\n{ctx['note']}"

    def fallback(self, ctx: dict) -> dict:
        return rule_triage(ctx["note"])

    def validate(self, ctx: dict, output: dict) -> list[str]:
        problems = []
        req = output.get("request")
        if req not in REQUESTS + ("none",):
            problems.append(f"request 값 오류: {req}")
        if req in REQUESTS:
            ev = (output.get("evidence") or "").strip()
            if not ev or ev not in ctx["note"]:
                problems.append("근거 문구가 메모 안에 없음")
        if not isinstance(output.get("follow_up_promised"), bool):
            problems.append("follow_up_promised는 true 또는 false")
        return problems


def triage_note(note: str, conn=None, subject: str | None = None, client="auto") -> tuple[dict, str, int | None]:
    """(결과, 모드, 실행 id)."""
    res = NoteTriageAgent().run({"note": note}, conn=conn, subject=subject, client=client)
    return res.output, res.mode, res.run_id
