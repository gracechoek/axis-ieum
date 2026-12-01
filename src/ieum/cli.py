"""명령줄 실행: python -m ieum <명령>  (또는 make demo / make reports)

  records                 통합 참가자 기록을 reports/에 엑셀로 냅니다
  close-event E05         행사 종료 처리: 감사 메일 초안을 승인 대기함에 넣습니다
  demo [--reset] [--review-answers]
                          6개 행사 전체 흐름을 돌립니다 (일괄 승인 대상만 자동 승인)
  newsletter 2026-09      그 달의 주제별 뉴스레터를 reports/newsletter/에 냅니다
  samples E05             같은 행사 참가자들이 받는 메일을 나란히 비교하는 문서를 냅니다
  report                  도입 효과 리포트 → reports/: 기존 운영과 개선 흐름을 비교합니다 (화면에는 넣지 않는 전후 비교)
"""

import argparse
import calendar
import shutil
from datetime import date

import pandas as pd

from ieum.core import drafts as drafting
from ieum.core import metrics, newsletter, pipeline
from ieum.storage import store
from ieum.settings import OUTBOX_DIR, REPORTS_DIR, question_map
from ieum.core.records import build_registry, to_frame


def cmd_records(registry, _args):
    path = REPORTS_DIR / "통합참가자기록.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path) as xl:
        to_frame(registry).to_excel(xl, sheet_name="참가자", index=False)
        registry.unidentified_survey.to_excel(xl, sheet_name="식별 불가 설문", index=False)
    people = registry.people.values()
    print(f"{path}\n  사람 {len(registry.people)}명 · 참석 {sum(len(p.attended_events) for p in people)}건 · "
          f"2회 이상 참석 {sum(len(p.attended_events) > 1 for p in people)}명 "
          f"(신청 기준 {sum(len(p.attendances) > 1 for p in people)}명) · 수신 동의 {sum(p.consent for p in people)}명 · "
          f"식별 불가 설문 {len(registry.unidentified_survey)}건")


def cmd_close_event(registry, args):
    with store.connect() as conn:
        print(pipeline.close_event(conn, registry, args.event_id))


def cmd_demo(registry, args):
    if args.reset:
        store.reset()
        shutil.rmtree(OUTBOX_DIR, ignore_errors=True)
    with store.connect() as conn:
        if args.review_answers:
            for q in question_map():
                store.set_answer_reviewed(conn, q["id"], True)
        for line in pipeline.run_demo(conn, registry):
            print(line)
        if args.simulate_sales:
            # 데모 시뮬레이션: 기준일보다 기한이 앞선 리드는 기한 안에 연락했다고 가정합니다. 연락 결과는 지어내지 않습니다.
            cutoff = date.fromisoformat(args.simulate_sales)
            for h in store.handoffs(conn, status="open"):
                due = date.fromisoformat(h["due_on"])
                if due < cutoff:
                    store.close_handoff(conn, h["email"], h["event_id"], due,
                                        "데모 시뮬레이션: 기한 안에 연락했다고 가정 (결과 미기록)")
        seeded = seed_upcoming(conn, registry)
        print(f"예정 행사 신청 {seeded}명 (데모)")
        pending = store.drafts(conn, status="pending")
        print(f"승인 대기(개별 검토 필요) {len(pending)}통 · 발송 기록 {len(store.drafts(conn, status='sent'))}통 · "
              f"영업 전달 {len(store.handoffs(conn))}건")


def seed_upcoming(conn, registry, checked_in: int = 4) -> int:
    """데모용: 기존 신청 시스템이 예정 행사(E07) 명단을 보낸 상태를 만들고, 일부는 입장까지 처리합니다."""
    from ieum.connectors.registration_admin import demo_rows, receive
    from ieum.core.records import upcoming_events
    n = 0
    for e in upcoming_events().to_dict("records"):
        result = receive(conn, e["event_id"], demo_rows(registry), "이음러닝 신청 어드민 (데모 시뮬레이션)",
                         f"{e['event_date'] - __import__('datetime').timedelta(days=2)}T09:00:00")
        for i, t in enumerate(result["tickets"][:checked_in]):
            store.check_in(conn, store.registration(conn, t["code"])["token"], f"{e['event_date']}T13:{40 + i:02d}:00")
        n += result["created"]
    return n


def cmd_newsletter(registry, args):
    year, month = map(int, args.month.split("-"))
    start, end = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    out = REPORTS_DIR / "newsletter" / args.month
    out.mkdir(parents=True, exist_ok=True)
    label = f"{year}년 {month}월호"
    for i, seg in enumerate(newsletter.build_issue(registry, start, end), 1):
        (out / f"{i:02d}_{seg.topic.replace('/', '_')}.txt").write_text(
            newsletter.render(seg, label) + f"\n\n# 수신자 {len(seg.recipients)}명\n", encoding="utf-8")
        print(f"{seg.topic}: {len(seg.recipients)}명, 글 {[a['article_no'] for a in seg.articles]}")
    print(out)


def cmd_samples(registry, args):
    send_on = pipeline.thanks_date(registry, args.event_id)
    composed = drafting.compose_event(registry, args.event_id, send_on)
    picks = {
        "A. 질문을 남긴 재참석자": next((d for d in composed if "재참석" in d.tags and d.question_id), None),
        "B. 질문을 남긴 첫 참석자": next((d for d in composed if d.question_id and "재참석" not in d.tags
                                    and d.kind == drafting.KIND_THANKS), None),
        "C. 질문 없이 참석한 사람": next((d for d in composed if not d.question_id
                                    and d.kind == drafting.KIND_THANKS), None),
        "D. 수신 미동의 참석자": next((d for d in composed if d.kind == drafting.KIND_THANKS_OPS), None),
        "E. 불참한 수신 동의자": next((d for d in composed if d.kind == drafting.KIND_ABSENT), None),
    }
    event = registry.event(args.event_id)
    lines = [f"# 샘플 메일 비교: {event['event_name']} ({args.event_id})", "",
             f"기존에는 모든 참가자에게 같은 문구를 보냈고, 이 행사는 감사 메일을 보내지 못했습니다. "
             f"개선 후에는 {send_on}에 아래 초안이 만들어집니다.", ""]
    for label, d in picks.items():
        if d is None:
            continue
        person = registry.people[d.email]
        lines += [f"## {label}", "",
                  f"- 받는 사람: {person.name} · {person.company} · {person.title}",
                  f"- 맞춤 요소: {', '.join(d.tags) or '없음'}",
                  f"- 글쓰기 기준 검사: {'통과' if not d.issues else ', '.join(i.message for i in d.issues)}", "",
                  "```text", f"제목: {d.subject}", "", d.body, "```", ""]
    path = REPORTS_DIR / f"샘플메일_{args.event_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(path)


def cmd_report(registry, _args):
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    with store.connect() as conn:
        funnel, compare = metrics.event_funnel(registry, conn), metrics.before_after(registry, conn)
    print(funnel.to_string(index=False), "\n")
    print(compare.to_string(index=False))
    path = REPORTS_DIR / "성과요약.xlsx"
    with pd.ExcelWriter(path) as xl:
        funnel.to_excel(xl, sheet_name="행사별 퍼널", index=False)
        compare.to_excel(xl, sheet_name="개선 전후", index=False)
    print(path)


def main():
    parser = argparse.ArgumentParser(prog="ieum", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("records").set_defaults(func=cmd_records)
    p = sub.add_parser("close-event")
    p.add_argument("event_id")
    p.set_defaults(func=cmd_close_event)
    p = sub.add_parser("demo")
    p.add_argument("--reset", action="store_true", help="상태 DB를 지우고 처음부터")
    p.add_argument("--review-answers", action="store_true", help="답변 라이브러리 19종을 검수 완료로 표시")
    p.add_argument("--simulate-sales", metavar="YYYY-MM-DD",
                   help="이 날짜보다 기한이 앞선 영업 전달을 '기한 안에 연락함'으로 표시 (데모 화면용)")
    p.set_defaults(func=cmd_demo)
    p = sub.add_parser("newsletter")
    p.add_argument("month", help="YYYY-MM")
    p.set_defaults(func=cmd_newsletter)
    p = sub.add_parser("samples")
    p.add_argument("event_id")
    p.set_defaults(func=cmd_samples)
    sub.add_parser("report").set_defaults(func=cmd_report)
    sub.add_parser("upload-data", help="data/customer의 고객 데이터를 Supabase Storage 비공개 버킷에 올림")
    p = sub.add_parser("agents-eval", help="현장 메모, 사전 질문 분류 에이전트를 보류 세트로 평가")
    p.add_argument("--rule", action="store_true", help="LLM 키가 있어도 규칙으로만 평가")
    args = parser.parse_args()
    if args.command == "upload-data":
        from ieum.connectors import supabase_storage
        from ieum.settings import DATA_DIR
        for name in supabase_storage.upload(DATA_DIR):
            print("올림:", name)
        return
    if args.command == "agents-eval":
        from ieum.agents import evaluate
        print(evaluate.report(evaluate.run(client=None if args.rule else "auto")))
        return
    from ieum.connectors.customer_files import CustomerDataMissing
    try:
        registry = build_registry()
    except CustomerDataMissing as e:
        raise SystemExit(str(e))
    args.func(registry, args)

