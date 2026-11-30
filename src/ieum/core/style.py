"""글쓰기 기준(06_글쓰기기준.docx) 자동 검사.

사람이 승인하기 전에 기계적으로 잡을 수 있는 것만 잡습니다. 통과해도 본부장 승인은 그대로 거칩니다.
"""

import re
from dataclasses import dataclass

from ieum.settings import rules

_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
# '~요'로 끝나는 문장(해요체). '필요.', '중요.'처럼 명사로 끝나는 경우는 뺍니다.
_HAEYO = re.compile(r"((?<![필중])요|죠)(?=[.?!]|$)", re.MULTILINE)
_QUOTED = re.compile(r"\"[^\"]*\"")
_PURPOSE =re.compile(r"연락드립니다|드리려고")


@dataclass(frozen=True)
class Issue:
    code: str
    message: str


def check(subject: str, body: str) -> list[Issue]:
    cfg = rules()["style"]
    text = f"{subject}\n{body}"
    issues = []
    for phrase in cfg["banned_phrases"]:
        if phrase in text:
            issues.append(Issue("banned_phrase", f"쓰지 않는 표현: '{phrase}'"))
    for wrong, right in cfg["product_misuse"].items():
        if wrong in text:
            issues.append(Issue("product_name", f"제품 이름 표기: '{wrong}' → '{right}'"))
    if "!!" in text:
        issues.append(Issue("exclamation", "느낌표를 두 개 이상 씀"))
    if _EMOJI.search(text):
        issues.append(Issue("emoji", "이모지를 씀"))
    # 인용한 참가자 질문과 인사말 '안녕하세요'는 해요체 검사에서 뺍니다.
    if _HAEYO.search(_QUOTED.sub("", body).replace("안녕하세요", "")):
        issues.append(Issue("tone", "합니다체가 아닌 문장이 있음"))
    first_paragraphs = "\n".join(body.split("\n\n")[:2])
    if not _PURPOSE.search(first_paragraphs):
        issues.append(Issue("purpose", "첫 문단에 연락하는 이유가 없음"))
    requests = sum(body.count(m) for m in cfg["request_markers"])
    if requests > cfg["max_requests"]:
        issues.append(Issue("too_many_requests", f"요청이 {requests}개 (기준: 한 통에 하나)"))
    return issues
