"""승인 정책: 초안마다 위험 요인을 찾아 자동 승인 / 개별 검토 / 승인 불가로 나눕니다."""

from dataclasses import dataclass
from functools import lru_cache

import yaml

from ieum.settings import CONFIG_DIR

AUTO, REVIEW, BLOCK = "auto", "review", "block"
_ORDER = {AUTO: 0, REVIEW: 1, BLOCK: 2}


@lru_cache
def policies() -> dict:
    return yaml.safe_load((CONFIG_DIR / "policies.yaml").read_text(encoding="utf-8"))


@lru_cache
def _rules() -> dict[str, dict]:
    return {r["code"]: r for r in policies()["approval"]["rules"]}


@dataclass(frozen=True)
class Finding:
    code: str
    level: str
    label: str
    detail: str


def assess(message: dict, reviewed_answers: set[str], qualified_emails: set[str]) -> tuple[str, list[Finding]]:
    """message는 store.drafts()의 한 행입니다."""
    rules = _rules()
    found = []

    def add(code: str, detail: str | None = None):
        r = rules[code]
        found.append(Finding(code, r["level"], r["label"], detail or r["detail"]))

    if message["issues"]:
        add("style_violation", " / ".join(message["issues"]))
    if (message["question_id"] and message["question_id"] not in reviewed_answers
            and "영업 답변 예정" not in message["tags"]):  # 영업 질문은 메일에 답을 쓰지 않으므로 답변 검수 대상이 아님
        add("unreviewed_answer")
    if "대상 독자 추정" in message["tags"]:
        add("inferred_interest")
    if message["email"] in qualified_emails:
        add("high_value")
    level = max((f.level for f in found), key=_ORDER.get, default=AUTO)
    return level, found
