"""관심 주제별 뉴스레터.

공통 머리말 하나에 주제별 '이달의 글'을 붙여 조립합니다. 매달 한 편을 새로 쓰는 대신 조립하므로
6월호 이후 멈춘 발행을 다시 시작할 수 있습니다. 수신에 동의한 사람에게만 보냅니다.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from ieum.core.records import Registry

GENERAL = "전체 소식"


@dataclass
class Segment:
    topic: str
    recipients: list[str]
    articles: list[dict]


def primary_topic(person) -> str:
    return person.interests[0] if person.interests else GENERAL


def build_issue(registry: Registry, month_start: date, month_end: date, per_segment: int = 2) -> list[Segment]:
    monthly = registry.articles[(registry.articles["published_on"] >= month_start)
                                & (registry.articles["published_on"] <= month_end)
                                & (registry.articles["topic"] != "행사 후기")]
    groups = defaultdict(list)
    for p in registry.people.values():
        if p.consent:
            groups[primary_topic(p)].append(p.email)
    segments = []
    for topic, emails in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        pool = monthly if topic == GENERAL else monthly[monthly["topic"] == topic]
        if pool.empty:
            # 이번 달 그 주제의 새 글이 없으면 같은 주제의 지난 글을 보냅니다. 관심사와 관계없는 글은 넣지 않습니다.
            pool = registry.articles[(registry.articles["topic"] == topic)
                                     & (registry.articles["published_on"] <= month_end)]
        picked = pool.sort_values("published_on", ascending=False).head(per_segment)
        segments.append(Segment(topic, emails, [registry.article(int(n)) for n in picked["article_no"]]))
    return segments


def render(segment: Segment, month_label: str) -> str:
    lines = [f"제목: [이음러닝 {month_label}] {segment.topic}에 관한 이달의 글", "",
             "안녕하세요, 이음러닝입니다.",
             f"이번 호에는 {segment.topic}에 관심을 보여 주신 분들께 이달에 발행한 글을 골라 보내 드립니다.", ""]
    for a in segment.articles:
        lines += [f"· {a['title']}", f"  {a['url']}"]
    lines += ["", "더 이상 받지 않으시려면 이 메일에 '수신 거부'라고 회신해 주십시오."]
    return "\n".join(lines)
