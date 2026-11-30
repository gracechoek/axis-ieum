"""질문·관심사 → 발행 글 매칭.

발송일 이전에 발행된 글만 고릅니다. 7월 행사 참가자에게 9월에 나온 글을 보낼 수는 없기 때문입니다.
"""

from datetime import date

from ieum.settings import question_map, rules
from ieum.core.records import Person, Registry


def question(question_id: str) -> dict:
    return next(q for q in question_map() if q["id"] == question_id)


def _published(registry: Registry, as_of: date):
    return registry.articles[registry.articles["published_on"] <= as_of]


def article_for_question(registry: Registry, question_id: str, as_of: date,
                         exclude: set[int] = frozenset()) -> dict | None:
    """질문에 매핑된 글 중 발행된 첫 글. 없으면 같은 주제의 최근 글. 이미 보낸 글(exclude)은 고르지 않습니다."""
    q = question(question_id)
    published = _published(registry, as_of)
    published = published[~published["article_no"].isin(exclude)]
    for no in q["articles"]:
        if no in set(published["article_no"]):
            return registry.article(no)
    same_topic = published[published["topic"] == q["topic"]].sort_values("published_on")
    return registry.article(int(same_topic.iloc[-1]["article_no"])) if len(same_topic) else None


def article_for_person(registry: Registry, person: Person, event_id: str, as_of: date,
                       exclude: set[int] = frozenset()) -> tuple[dict | None, str]:
    """질문이 없는 사람에게 보낼 글 한 편과 고른 이유.

    순서: 그 행사의 후기 글 → 관심 주제의 최근 글 → 직함으로 본 대상 독자의 최근 글.
    """
    published = _published(registry, as_of)
    published = published[~published["article_no"].isin(exclude)]
    recap = rules().get("event_recap", {}).get(event_id)
    if recap and recap in set(published["article_no"]):
        return registry.article(recap), "행사 후기 글"
    for topic in person.interests:
        hit = published[published["topic"] == topic].sort_values("published_on")
        if len(hit):
            return registry.article(int(hit.iloc[-1]["article_no"])), f"관심 주제: {topic}"
    if person.audience:
        hit = published[(published["audience"] == person.audience)
                        & (published["topic"] != "행사 후기")].sort_values("published_on")
        if len(hit):
            return registry.article(int(hit.iloc[-1]["article_no"])), "대상 독자 추정"
    return None, ""


def new_article_for_interests(registry: Registry, person: Person, after: date, as_of: date,
                              exclude: set[int] = frozenset()) -> tuple[dict | None, str | None]:
    """after 이후 as_of까지 새로 나온 글 중 관심 주제에 맞는 글. 관심 주제가 없으면 보내지 않습니다."""
    window = registry.articles[(registry.articles["published_on"] > after)
                               & (registry.articles["published_on"] <= as_of)
                               & ~registry.articles["article_no"].isin(exclude)]
    for topic in person.interests:
        hit = window[window["topic"] == topic].sort_values("published_on")
        if len(hit):
            return registry.article(int(hit.iloc[-1]["article_no"])), topic
    return None, None
