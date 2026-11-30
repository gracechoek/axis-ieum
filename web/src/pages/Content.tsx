import { useState } from "react";
import { CheckCircle2, Circle } from "lucide-react";
import { useAction, useApi, type Gap } from "../lib/api";
import { Legend, ShareCompare } from "../components/charts";
import { Badge, Callout, Card, ErrorNote, Loading, PageHeader, Segmented, fmtDate, useToast } from "../components/ui";

interface Answer { id: string; question: string; topic: string; answer: string; asked: number; used: number; reviewed: boolean;
  needs_sales: boolean; sales_reason: string | null;
  articles: { no: number; title: string; published_on: string }[] }
interface Article { article_no: number; published_on: string; channel: string; title: string; topic: string; audience: string; url: string }
interface Data { answers: Answer[]; gap: Gap; articles: Article[] }
type Tab = "answers" | "gap" | "articles";

export default function Content() {
  const { data, error, isLoading } = useApi<Data>("/api/content", false);
  const [tab, setTab] = useState<Tab>("answers");
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;
  const reviewed = data.answers.filter((a) => a.reviewed).length;

  return (
    <>
      <PageHeader eyebrow="데이터" title="콘텐츠"
        description="사전 질문 180건은 서로 다른 질문 19종입니다. 답변을 한 번 검수하면 이후 모든 메일에 그대로 쓰입니다. 맞춤 제작·일정·과정 구성·제품 기능처럼 영업 판단이 필요한 질문은 마케팅이 답하지 않고 영업으로 넘깁니다." />
      <div className="mb-4"><Segmented<Tab> value={tab} onChange={setTab} options={[
        { value: "answers", label: "답변 라이브러리", count: data.answers.length },
        { value: "gap", label: "수요와 공급" }, { value: "articles", label: "발행 글", count: data.articles.length }]} /></div>
      {tab === "answers" && <Answers answers={data.answers} reviewed={reviewed} />}
      {tab === "gap" && <GapView gap={data.gap} />}
      {tab === "articles" && (
        <Card pad={false}>
          <table className="w-full">
            <thead><tr><th className="th">발행일</th><th className="th">제목</th><th className="th">주제</th><th className="th">대상 독자</th><th className="th">채널</th></tr></thead>
            <tbody>{data.articles.map((a) => (
              <tr key={a.article_no}>
                <td className="td num text-ink-3 text-xs">{fmtDate(a.published_on, true)}</td>
                <td className="td font-medium">{a.title}</td>
                <td className="td"><Badge tone="brand">{a.topic}</Badge></td>
                <td className="td text-xs text-ink-2">{a.audience}</td>
                <td className="td text-xs text-ink-3">{a.channel}</td>
              </tr>))}</tbody>
          </table>
        </Card>
      )}
    </>
  );
}

function Answers({ answers, reviewed }: { answers: Answer[]; reviewed: number }) {
  const act = useAction<{ reviewed: boolean }>();
  const toast = useToast();
  return (
    <Card title="답변 라이브러리" description={`검수 완료 ${reviewed} / ${answers.length}종 · 질문 수가 많은 순`}
      actions={<div className="w-40 h-1.5 rounded-full bg-[#EDECE8] overflow-hidden"><div className="h-full bg-brand" style={{ width: `${(reviewed / answers.length) * 100}%` }} /></div>} pad={false}>
      <div className="divide-y divide-line">
        {answers.map((a) => (
          <div key={a.id} className="px-5 py-4 grid grid-cols-[1fr_200px_112px] gap-6 items-start">
            <div>
              <div className="flex items-center gap-2"><span className="font-semibold text-sm">{a.question}</span><Badge tone="brand">{a.topic}</Badge>
                {a.needs_sales && <Badge tone="warn">영업 답변 · {a.sales_reason}</Badge>}</div>
              {a.needs_sales
                ? <p className="text-sm text-ink-2 mt-1.5 leading-6"><span className="text-warn font-medium">메일에서는 답하지 않고 담당자 연락을 안내합니다.</span> 영업 담당 참고 정보: {a.answer}</p>
                : <p className="text-sm text-ink-2 mt-1.5 leading-6">{a.answer}</p>}
            </div>
            <div className="text-xs">
              <div className="text-ink-3 mb-1">연결 글</div>
              {a.articles.map((x) => <div key={x.no} className="text-ink-2 truncate leading-5" title={x.title}><span className="num text-ink-4 mr-1">{fmtDate(x.published_on)}</span>{x.title}</div>)}
            </div>
            <div className="text-right">
              <div className="num text-xs text-ink-3 mb-2">질문 {a.asked} · 사용 {a.used}</div>
              {a.needs_sales ? <span className="text-2xs text-ink-3">영업이 답변</span> : <button onClick={() => act.mutate({ path: `/api/content/answers/${a.id}/review`, body: { reviewed: !a.reviewed } },
                { onSuccess: () => toast(a.reviewed ? "검수를 취소했습니다" : "검수 완료 · 이 답변을 쓴 초안이 자동 승인 대상이 됩니다") })}
                className={a.reviewed ? "btn-secondary h-7 text-xs text-good" : "btn-primary h-7 text-xs"}>
                {a.reviewed ? <><CheckCircle2 size={13} />검수 완료</> : <><Circle size={13} />검수하기</>}
              </button>}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function GapView({ gap }: { gap: Gap }) {
  const maxDemand = Math.max(...gap.topics.map((t) => t.questions + t.interest));
  return (
    <div className="grid grid-cols-2 gap-4">
      <Card title="청중 구성 대비 글 공급" description="참석자 비중과 발행 글 비중 (행사 후기 제외). 오른쪽은 차이(%p)입니다."
        actions={<Legend items={[{ label: "참석자 비중", color: "#2A6FDB" }, { label: "글 비중", color: "#C2417A" }]} />}>
        <ShareCompare rows={gap.audiences.map((a) => ({ label: a.audience, a: a.attendee_share, b: a.article_share, aRaw: a.attendees, bRaw: a.articles }))} />
        <div className="mt-5"><Callout tone="warn" title="경영진 대상 글이 부족합니다">
          참석자의 {gap.audiences[0]?.attendee_share}%가 경영진이지만 글은 {gap.audiences[0]?.article_share}%입니다. 경영진 참석자는 관심 주제를 모르면
          직함 추정으로 글을 받게 되어 검토가 늘어납니다. 다음 분기 발행 계획에 경영진 대상 글을 늘리는 것을 권합니다.
        </Callout></div>
      </Card>
      <Card title="주제별 수요" description="사전 질문 + 설문 관심 주제 응답 수, 그리고 발행 글 수" pad={false}>
        <table className="w-full">
          <thead><tr><th className="th">주제</th><th className="th w-[45%]">수요</th><th className="th text-right">글</th></tr></thead>
          <tbody>{gap.topics.map((t) => (
            <tr key={t.topic}>
              <td className="td">{t.topic}</td>
              <td className="td">
                <div className="flex items-center gap-2">
                  <div className="flex h-2 rounded-full overflow-hidden flex-1 bg-[#F1F0EC]">
                    <div className="bg-brand" style={{ width: `${(t.questions / maxDemand) * 100}%` }} />
                    <div className="bg-[#8DB49B]" style={{ width: `${(t.interest / maxDemand) * 100}%` }} />
                  </div>
                  <span className="num text-2xs text-ink-3 w-16 text-right">{t.questions} + {t.interest}</span>
                </div>
              </td>
              <td className="td text-right num">{t.articles}</td>
            </tr>))}</tbody>
        </table>
        <div className="px-5 py-3 text-2xs text-ink-3 border-t border-line">진한 막대: 사전 질문 · 연한 막대: 설문에서 듣고 싶다고 한 주제. 주제별 수요는 고른 편이고, 공급의 불균형은 주제보다 대상 독자에 있습니다.</div>
      </Card>
    </div>
  );
}
