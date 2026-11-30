"""참가자별 후속 메일 초안.

한 사람에게 맞추는 재료는 네 가지입니다: 사전 질문(답변 + 관련 글), 재참석 여부, 관심 주제, 직함.
수신에 동의하지 않은 사람에게는 운영 안내(감사, 발표 자료, 설문)만 넣고 글 추천은 넣지 않습니다(글쓰기 기준 4-3).
"""

import hashlib
from dataclasses import dataclass, field
from datetime import date

from ieum.core import content, style
from ieum.settings import rules
from ieum.core.records import Person, Registry

KIND_THANKS = "thanks"                  # 참석 + 수신 동의
KIND_THANKS_OPS = "thanks_ops_only"     # 참석 + 수신 미동의: 운영 안내만
KIND_ABSENT = "absent_materials"        # 불참 + 수신 동의: 발표 자료 전달
KIND_FOLLOWUP = "content_followup"      # D+14, 참석 + 수신 동의: 그 뒤에 나온 관심 주제 글
KIND_INVITE = "colleague_invite"        # 예정 행사: 구매 위원회에서 빠진 역할의 동료와 함께 오시도록 요청
KIND_LABELS = {
    KIND_THANKS: "감사 메일 (맞춤)",
    KIND_THANKS_OPS: "감사 메일 (운영 안내만)",
    KIND_ABSENT: "불참자 자료 전달",
    KIND_FOLLOWUP: "후속 글 전달 (D+14)",
    KIND_INVITE: "동료 동반 초대 요청",
}
ROLE_PHRASE = {"후원자": "대표님·임원분", "구매자": "인사·교육 담당자분"}


@dataclass
class Draft:
    draft_id: str
    event_id: str
    email: str
    name: str
    kind: str
    subject: str
    body: str
    article_no: int | None = None
    question_id: str | None = None
    tags: list[str] = field(default_factory=list)
    issues: list[style.Issue] = field(default_factory=list)


def survey_token(email: str, event_id: str) -> str:
    """설문 링크에 넣는 식별값. 지금은 설문 응답 45건 중 20건이 누구인지 알 수 없습니다."""
    return hashlib.sha1(f"{event_id}:{email}".encode()).hexdigest()[:10]


def _salutation(person: Person) -> str:
    return f"{person.name} {person.title}님" if person.title else f"{person.name} 담당자님"


def _article_lines(article: dict) -> str:
    return f"· {article['title']}\n  {article['url']}"


def _previous_event(person: Person, event_id: str, registry: Registry) -> dict | None:
    this_date = registry.event(event_id)["event_date"]
    earlier = [registry.event(e) for e in person.attended_events if e != event_id]
    earlier = [e for e in earlier if e["event_date"] < this_date]
    return max(earlier, key=lambda e: e["event_date"]) if earlier else None


def compose(person: Person, event_id: str, registry: Registry, send_date: date,
            sent_articles: set[int] = frozenset()) -> Draft | None:
    """sent_articles: 이 사람에게 이미 보냈거나 보낼 예정인 글. 같은 글을 두 번 보내지 않습니다."""
    cfg = rules()
    event = registry.event(event_id)
    attendance = person.attendance_for(event_id)
    if attendance is None:
        return None
    if attendance.attended:
        kind = KIND_THANKS if person.consent else KIND_THANKS_OPS
    elif person.consent:
        kind = KIND_ABSENT
    else:
        return None  # 불참 + 미동의: 보낼 운영 안내가 없음

    name = event["event_name"]
    tags: list[str] = []
    paragraphs = [f"{_salutation(person)}, 안녕하세요. 이음러닝 마케팅본부 한서윤입니다."]
    if kind == KIND_ABSENT:
        paragraphs.append(cfg["absent_tone"].format(event_name=name))
    else:
        opening = cfg["event_tone"][event["event_type"]].format(event_name=name)
        previous = _previous_event(person, event_id, registry)
        if previous:
            opening += f" 지난 {previous['event_name']}에 이어 다시 찾아 주셔서 더욱 감사합니다."
            tags.append("재참석")
        paragraphs.append(opening)

    article, question_id = None, None
    if attendance.question_id and kind != KIND_ABSENT:
        question_id = attendance.question_id
        q = content.question(question_id)
        if q.get("needs_sales"):
            # 영업 사항(맞춤 제작 · 일정 · 과정 구성 · 제품 기능)은 마케팅본부가 답할 수 없으므로 담당자 연락으로 안내합니다.
            block = (f"행사 전에 남겨 주신 \"{q['text']}\"라는 질문은 귀사 상황에 따라 답이 달라집니다. "
                     "담당자가 내용을 확인한 뒤 따로 연락드려 답을 드리겠습니다.")
            tags.append("영업 답변 예정")
        else:
            block = f"행사 전에 남겨 주신 \"{q['text']}\"라는 질문에 먼저 답을 드립니다. {q['answer']}"
            tags.append("질문 답변")
        if person.consent:
            article = content.article_for_question(registry, question_id, send_date, sent_articles)
            if article:
                block += "\n\n관련해서 참고하실 만한 글을 함께 보내 드립니다.\n" + _article_lines(article)
        paragraphs.append(block)
    elif person.consent:
        article, reason = content.article_for_person(registry, person, event_id, send_date, sent_articles)
        if article:
            lead = ("행사에서 다룬 내용을 정리한 글을 보내 드립니다."
                    if reason == "행사 후기 글" else "관심을 두실 만한 글을 하나 골라 보내 드립니다.")
            paragraphs.append(f"{lead}\n\n{_article_lines(article)}")
            tags.append(reason)
    if article:
        tags.append("글 추천")

    materials = cfg["sender"]["materials_url"].format(event_id=event_id)
    paragraphs.append(f"발표 자료는 아래 링크에서 받으실 수 있습니다.\n{materials}")
    if kind != KIND_ABSENT:
        survey = cfg["sender"]["survey_url"].format(
            event_id=event_id, token=survey_token(person.email, event_id))
        paragraphs.append("다음 행사를 더 잘 준비할 수 있도록 3분 정도 걸리는 설문에 참여해 주시면 "
                          f"감사하겠습니다.\n{survey}")
    paragraphs.append("궁금하신 점은 이 메일로 편하게 말씀해 주십시오.\n\n"
                      f"{cfg['sender']['name']} 드림")
    body = "\n\n".join(paragraphs)

    if kind == KIND_ABSENT:
        subject = f"[이음러닝] {name} 발표 자료를 보내 드립니다"
    elif question_id and "영업 답변 예정" in tags:
        subject = f"[이음러닝] {name} 감사 인사와 남겨 주신 질문 안내"   # 답을 담지 않으므로 '답'이라 하지 않음
    elif question_id:
        subject = f"[이음러닝] {name} 감사 인사와 남겨 주신 질문에 대한 답"
    else:
        subject = f"[이음러닝] {name}에 참석해 주셔서 감사합니다"

    return Draft(
        draft_id=f"{event_id}-{survey_token(person.email, event_id)}",
        event_id=event_id, email=person.email, name=person.name, kind=kind,
        subject=subject, body=body,
        article_no=int(article["article_no"]) if article else None,
        question_id=question_id, tags=tags, issues=style.check(subject, body),
    )


def compose_followup(person: Person, event_id: str, registry: Registry, thanks_date: date,
                     send_date: date, sent_articles: set[int]) -> Draft | None:
    """감사 메일 뒤에 새로 발행된 글 중 관심 주제에 맞는 글이 있을 때만 만듭니다."""
    attendance = person.attendance_for(event_id)
    if not (attendance and attendance.attended and person.consent):
        return None
    article, topic = content.new_article_for_interests(
        registry, person, thanks_date, send_date, exclude=sent_articles)
    if article is None:
        return None
    name = registry.event(event_id)["event_name"]
    body = "\n\n".join([
        f"{_salutation(person)}, 안녕하세요. 이음러닝 마케팅본부 한서윤입니다.",
        f"{name} 이후에 나온 글 가운데 {topic}에 관한 글이 있어 전해 드리려고 연락드립니다.",
        _article_lines(article),
        "궁금하신 점은 이 메일로 편하게 말씀해 주십시오.\n\n"
        f"{rules()['sender']['name']} 드림",
    ])
    subject = f"[이음러닝] {topic}에 관한 새 글을 보내 드립니다"
    return Draft(
        draft_id=f"{event_id}-{survey_token(person.email, event_id)}-f",
        event_id=event_id, email=person.email, name=person.name, kind=KIND_FOLLOWUP,
        subject=subject, body=body, article_no=int(article["article_no"]),
        tags=[f"관심 주제: {topic}", "글 추천"], issues=style.check(subject, body),
    )


def compose_event(registry: Registry, event_id: str, send_date: date,
                  sent_articles: dict[str, set[int]] | None = None) -> list[Draft]:
    sent_articles = sent_articles or {}
    drafts = [compose(p, event_id, registry, send_date, sent_articles.get(p.email, set()))
              for p in registry.participants(event_id)]
    return [d for d in drafts if d]


def compose_invite(person: Person, rec: dict, event: dict, send_date: date) -> Draft:
    """구매 위원회에서 빠진 역할의 동료와 함께 오시도록 요청하는 메일. 동료의 참석 여부나 이름은 밝히지 않습니다."""
    cfg = rules()
    who = ROLE_PHRASE.get(rec["missing_role"], "동료분")
    reg_url = cfg["sender"]["registration_url"].format(event_id=event["id"])  # 기존 신청 시스템
    interest = (f" {rec['topic']}에 관심을 보여 주셔서, 이번 자리도 도움이 되실 것 같아 먼저 말씀드립니다."
                if rec.get("topic") else "")
    body = "\n\n".join([
        f"{_salutation(person)}, 안녕하세요. 이음러닝 마케팅본부 한서윤입니다.",
        f"{event['date'][5:7].lstrip('0')}월 {event['date'][8:10].lstrip('0')}일에 열리는 {event['name']} 안내를 드리려고 연락드립니다."
        f" 지난 {rec['last_event']}에서{interest}",
        f"이번 특강은 AI 도입의 방향과 예산을 정하는 분들을 위한 자리입니다. 귀사 {who}과 함께 들으시면 사내 논의에 도움이 될 것입니다.",
        f"함께 오실 분께 아래 신청 링크를 전해 주시면 감사하겠습니다.\n{reg_url}",
        "궁금하신 점은 이 메일로 편하게 말씀해 주십시오.\n\n" + f"{cfg['sender']['name']} 드림",
    ])
    subject = f"[이음러닝] {event['name']}에 {who}과 함께 오시기를 청합니다"
    tags = ["동료 동반 초대", f"구매 위원회 공백: {rec['missing_role']}"]
    if rec.get("topic"):
        tags.append(f"관심 주제: {rec['topic']}")
    return Draft(
        draft_id=f"{event['id']}-{survey_token(person.email, event['id'])}-inv",
        event_id=event["id"], email=person.email, name=person.name, kind=KIND_INVITE,
        subject=subject, body=body, tags=tags, issues=style.check(subject, body),
    )
