import { useNavigate, useParams } from "react-router-dom";
import clsx from "clsx";
import { ArrowLeft, CalendarCheck2, ClipboardList, Mail, PhoneCall, StickyNote, Target } from "lucide-react";
import { useApi, type ContactDetail as Data } from "../lib/api";
import { Avatar, Badge, Card, ErrorNote, Loading, PageHeader, ScoreBar, fmtDate } from "../components/ui";
import { STAGE_TONE } from "./Contacts";
import { InsightPanel } from "../components/Insight";

const TL_ICON: Record<string, JSX.Element> = {
  event: <CalendarCheck2 size={13} />, message: <Mail size={13} />, survey: <ClipboardList size={13} />,
  contact: <PhoneCall size={13} />, lead: <Target size={13} />, note: <StickyNote size={13} />,
};
const TL_TONE: Record<string, string> = {
  event: "bg-night text-white", message: "bg-info-bg text-info", survey: "bg-[#F1ECFB] text-[#6B4BC2]",
  contact: "bg-warn-bg text-warn", lead: "bg-brand text-white", note: "bg-[#FFF6D6] text-[#8A6A00]",
};

export default function ContactDetail() {
  const { email = "" } = useParams();
  const nav = useNavigate();
  const { data, error, isLoading } = useApi<Data>(`/api/contacts/${encodeURIComponent(email)}`);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;
  const s = data.score_detail;

  return (
    <>
      <button onClick={() => nav(-1)} className="btn-ghost -ml-3 mb-2 h-7 text-xs"><ArrowLeft size={14} />뒤로</button>
      <div className="flex items-center gap-4 mb-6">
        <Avatar name={data.name} size={52} />
        <div className="flex-1">
          <PageHeader title={data.name} description={`${data.company} · ${data.title} · ${data.email}`} />
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5 -mt-4 mb-6">
        <Badge tone={STAGE_TONE[data.stage] ?? "neutral"}>{data.stage}</Badge>
        {s.triggers.map((t) => <Badge key={t} tone="dark">{t}</Badge>)}
        <Badge tone={data.consent ? "good" : "warn"}>{data.consent ? "수신 동의" : "수신 미동의"}</Badge>
        <Badge>대상 독자 · {data.audience}</Badge>
        {data.interests.map((t) => <Badge key={t} tone="brand">{t}</Badge>)}
      </div>

      <div className="grid grid-cols-[380px_1fr] gap-4 items-start">
        <div className="space-y-4">
          <Card><InsightPanel insight={data.insight} account={data.account_insight} /></Card>
          <Card title="리드 점수" description="기준일까지의 신호만 셉니다">
            <div className="flex items-end justify-between mb-4">
              <div><span className="num text-[34px] leading-none font-semibold tracking-[-0.03em]">{s.total}</span><span className="text-ink-3 text-sm ml-1">/ 100</span></div>
              <div className="text-right text-2xs text-ink-3 num">적합도 {s.fit}<br />관여도 {s.engagement}</div>
            </div>
            <div className="relative h-2 rounded-full bg-[#EDECE8] mb-1">
              <div className="absolute inset-y-0 left-0 rounded-full bg-brand" style={{ width: `${s.total}%` }} />
              {[35, 55].map((t) => <div key={t} className="absolute -top-1 -bottom-1 w-px bg-ink-3" style={{ left: `${t}%` }} />)}
            </div>
            <div className="relative h-4 text-[10px] text-ink-3 mb-3">
              <span className="absolute -translate-x-1/2" style={{ left: "35%" }}>관여 35</span>
              <span className="absolute -translate-x-1/2" style={{ left: "55%" }}>MQL 55</span>
            </div>
            <ul className="divide-y divide-line/70">
              {s.signals.map((x, i) => (
                <li key={i} className="flex items-center justify-between py-2 text-sm">
                  <span className="flex items-center gap-2"><span className={clsx("w-1.5 h-1.5 rounded-full", x.kind === "fit" ? "bg-info" : x.kind === "trigger" ? "bg-night" : "bg-brand")} />{x.label}</span>
                  <span className="num text-xs text-ink-3">{x.kind === "trigger" ? "즉시 전달" : `+${x.points}`}</span>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="참가 이력" pad={false}>
            {data.attendances.map((a) => (
              <div key={a.event_id} className="px-5 py-3 border-t border-line first:border-t-0">
                <div className="flex justify-between text-sm"><span className="font-medium">{a.event}</span><span className={a.attended ? "text-good text-xs" : "text-ink-3 text-xs"}>{a.attended ? "참석" : "불참"}</span></div>
                <div className="text-2xs text-ink-3 num">{fmtDate(a.date, true)}</div>
                {a.question && <div className="text-xs text-ink-2 mt-1.5 bg-canvas rounded-md px-2.5 py-1.5">{a.question}</div>}
              </div>
            ))}
          </Card>

          {data.peers.length > 0 && (
            <Card title={`같은 회사 ${data.peers.length}명`} description="계정 단위 관여 신호" pad={false}>
              {data.peers.map((p) => (
                <button key={p.email} onClick={() => nav(`/contacts/${encodeURIComponent(p.email)}`)} className="w-full px-5 py-2.5 border-t border-line first:border-t-0 flex items-center gap-2.5 hover:bg-[#FAFAF8] text-left">
                  <Avatar name={p.name} size={26} /><div className="flex-1"><div className="text-sm font-medium">{p.name}</div><div className="text-2xs text-ink-3">{p.title} · 참석 {p.attended}회</div></div>
                  <ScoreBar score={p.score} compact />
                </button>
              ))}
            </Card>
          )}
        </div>

        <Card title="활동 이력" description="최근 것부터">
          <ol className="relative ml-3 border-l border-line">
            {data.timeline.map((t, i) => (
              <li key={i} className="relative pl-6 pb-5 last:pb-0">
                <span className={clsx("absolute -left-[11px] top-0 w-[22px] h-[22px] rounded-full flex items-center justify-center ring-4 ring-white", TL_TONE[t.type])}>{TL_ICON[t.type]}</span>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium">{t.title}</span>
                  {t.status && t.status !== "sent" && <Badge tone={t.status === "pending" ? "warn" : "neutral"}>{t.status === "pending" ? "승인 대기" : "승인됨"}</Badge>}
                </div>
                <div className="text-2xs text-ink-3 num mt-0.5">{fmtDate(t.date, true)}</div>
                {t.detail && <div className="text-xs text-ink-2 mt-1.5 leading-5 max-w-2xl">{t.detail}</div>}
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  );
}
