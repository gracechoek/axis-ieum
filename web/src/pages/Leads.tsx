import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import clsx from "clsx";
import { CheckCircle2 } from "lucide-react";
import { useAction, useApi, useAsOf, type Lead } from "../lib/api";
import { InsightPanel } from "../components/Insight";
import { TierBadge } from "../components/ui";
import {
  Avatar, Badge, Card, Empty, ErrorNote, Loading, Metric, PageHeader, ScoreBar, Segmented, fmtDate, useToast, type Tone,
} from "../components/ui";

const SLA: Record<Lead["sla"], { label: (d: number) => string; tone: Tone }> = {
  overdue: { label: (d) => `${-d}일 지남`, tone: "bad" },
  due_soon: { label: (d) => (d === 0 ? "오늘 마감" : `D-${d}`), tone: "warn" },
  on_track: { label: (d) => `D-${d}`, tone: "neutral" },
  met: { label: () => "기한 내 연락", tone: "good" },
  late: { label: () => "기한 후 연락", tone: "warn" },
};
type View = "open" | "overdue" | "closed" | "all";

export default function Leads() {
  const { data, error, isLoading } = useApi<Lead[]>("/api/leads");
  const [view, setView] = useState<View>("open");
  const [selected, setSelected] = useState<string | null>(null);

  const list = useMemo(() => (data ?? []).filter((l) =>
    view === "all" ? true : view === "open" ? l.status === "open" : view === "overdue" ? l.sla === "overdue" : l.status !== "open"), [data, view]);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;
  const current = list.find((l) => l.email === selected) ?? list[0];
  const open = data.filter((l) => l.status === "open");
  const closed = data.filter((l) => l.status !== "open");
  const realClosed = closed.filter((l) => !l.simulated);

  return (
    <>
      <PageHeader eyebrow="운영" title="리드"
        description="고객 기준 우선순위(P1 현장·메일 요청 > P2 설문 연락 희망 > P3 도입 긍정 > P4 구체적 질문 > P5 재참석·의사결정자)로 정렬합니다. 요청과 영업 질문은 바로, 나머지는 MQL(55점)을 넘으면 넘기고, 연락 기한은 처음 넘긴 날부터 7일입니다." />
      <div className="grid grid-cols-4 gap-3 mb-5">
        <Metric label="영업 전달" value={data.length} unit="명" hint={<span className="num">P1 {data.filter((l) => l.priority === 1).length} · P2 {data.filter((l) => l.priority === 2).length} · P3 {data.filter((l) => l.priority === 3).length} · P4 {data.filter((l) => l.priority === 4).length}</span>} />
        <Metric label="미연락" value={open.length} unit="명" />
        <Metric label="기한 지남" value={data.filter((l) => l.sla === "overdue").length} unit="명" />
        <Metric label="SLA 준수율" value={realClosed.length ? `${Math.round((realClosed.filter((l) => l.sla === "met").length / realClosed.length) * 100)}%` : "-"}
          hint={<span className="num">실제 연락 {realClosed.length}명 기준{closed.length - realClosed.length ? ` · 데모 가정 ${closed.length - realClosed.length}명 제외` : ""}</span>} />
      </div>

      <div className="mb-4"><Segmented<View> value={view} onChange={(v) => { setView(v); setSelected(null); }} options={[
        { value: "open", label: "미연락", count: open.length }, { value: "overdue", label: "기한 지남", count: data.filter((l) => l.sla === "overdue").length },
        { value: "closed", label: "연락 완료", count: closed.length }, { value: "all", label: "전체", count: data.length }]} /></div>

      {list.length === 0 ? <div className="card"><Empty title="해당하는 리드가 없습니다" /></div> : (
        <div className="grid grid-cols-[1fr_440px] gap-4 items-start">
          <Card pad={false}>
            <table className="w-full">
              <thead><tr>
                <th className="th">우선순위</th><th className="th">연락처</th><th className="th">전달 사유</th><th className="th">점수</th>
                <th className="th">출처 행사</th><th className="th text-right">기한</th>
              </tr></thead>
              <tbody>
                {list.map((l) => (
                  <tr key={l.email} onClick={() => setSelected(l.email)}
                    className={clsx("row-hover", current?.email === l.email && "bg-brand-50/60")}>
                    <td className="td"><TierBadge tier={l.priority} /></td>
                    <td className="td">
                      <div className="flex items-center gap-2.5"><Avatar name={l.name} size={28} />
                        <div><div className="font-medium">{l.name}</div><div className="text-2xs text-ink-3">{l.company} · {l.title}</div></div>
                      </div>
                    </td>
                    <td className="td"><Badge tone={l.reasons[0].startsWith("MQL") ? "brand" : "neutral"}>{l.reasons[0]}</Badge>{l.reasons.length > 1 && <span className="text-2xs text-ink-3 ml-1">+{l.reasons.length - 1}</span>}</td>
                    <td className="td"><ScoreBar score={l.card.score} compact /></td>
                    <td className="td text-xs text-ink-2">{l.event_id}</td>
                    <td className="td text-right">{l.simulated ? <Badge>데모 가정</Badge> : <Badge tone={SLA[l.sla].tone}>{SLA[l.sla].label(l.days_left)}</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          {current && <LeadPanel key={current.email} lead={current} />}
        </div>
      )}
    </>
  );
}

function LeadPanel({ lead }: { lead: Lead }) {
  const [note, setNote] = useState("");
  const act = useAction<{ note: string }>();
  const toast = useToast();
  const nav = useNavigate();
  const { asOf } = useAsOf();
  const c = lead.card;

  return (
    <div className="card sticky top-20 overflow-hidden max-h-[calc(100vh-100px)] overflow-y-auto scroll-thin">
      <div className="px-5 py-4 border-b border-line">
        <div className="flex items-start justify-between gap-3">
          <div>
            <button onClick={() => nav(`/contacts/${encodeURIComponent(lead.email)}`)} className="text-[15px] font-semibold hover:underline underline-offset-2">{lead.name}</button>
            <div className="text-xs text-ink-3 mt-0.5">{lead.company} · {lead.title}</div>
          </div>
          <div className="flex items-center gap-1.5"><TierBadge tier={lead.priority} label={lead.card.tier_label} /><Badge tone={SLA[lead.sla].tone}>{SLA[lead.sla].label(lead.days_left)}</Badge></div>
        </div>
        <div className="text-2xs text-ink-3 mt-2 num">전달 {fmtDate(lead.created_on)} · 기한 {fmtDate(lead.due_on)} · 출처 {lead.event}</div>
      </div>

      <div className="px-5 py-4 border-b border-line">
        <div className="flex items-baseline justify-between mb-2">
          <span className="text-xs font-semibold">리드 점수 근거</span>
          <span className="num text-xs text-ink-3">적합도 {c.fit} + 관여도 {c.engagement} = <b className="text-ink">{c.score}</b></span>
        </div>
        <ul className="space-y-1.5">
          {c.signals.map((s, i) => (
            <li key={i} className="flex items-center justify-between text-xs">
              <span className="flex items-center gap-2">
                <span className={clsx("w-1.5 h-1.5 rounded-full", s.kind === "fit" ? "bg-info" : s.kind === "trigger" ? "bg-night" : "bg-brand")} />
                {s.label}
              </span>
              <span className="num text-ink-3">{s.kind === "trigger" ? "즉시 전달" : `+${s.points}`}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="px-5 py-4 border-b border-line">
        <InsightPanel insight={lead.insight} account={lead.account_insight} compact />
      </div>

      <div className="px-5 py-4 border-b border-line space-y-3 max-h-[300px] overflow-y-auto scroll-thin">
        <div className="text-xs font-semibold">연락 전에 알아야 할 것</div>
        {c.questions.length === 0 && <div className="text-xs text-ink-3">사전 질문은 없습니다.</div>}
        {c.questions.map((q, i) => (
          <div key={i} className="text-xs">
            <div className="text-ink-3">{q.event}에서 물은 것</div>
            <div className="font-medium mt-0.5">{q.question}</div>
            {q.needs_sales && <div className="mt-1.5 rounded-md bg-warn-bg px-3 py-2 text-warn leading-5"><b>영업이 답해야 할 질문</b> · {q.sales_reason}<br />
              <span className="text-ink-2">감사 메일에서 담당자 연락을 안내했습니다. 참고 정보: {q.reference}</span></div>}
            {q.answer && <div className="mt-1.5 rounded-md bg-canvas px-3 py-2 text-ink-2 leading-5"><span className="text-ink-3">이미 보낸 답변 · </span>{q.answer}</div>}
            {q.next_articles && q.next_articles.length > 0 && <div className="mt-1.5 text-ink-3">함께 보낼 글: {q.next_articles.map((t) => `「${t}」`).join(", ")}</div>}
          </div>
        ))}
        {c.surveys.map((s, i) => (
          <div key={`s${i}`} className="text-xs text-ink-2">설문 · {s.event}: 만족도 {s.satisfaction}/5 · 도입 검토 {s.adoption} · 관심 {s.wanted_topic ?? "-"}{s.wants_contact && " · 연락 희망"}</div>
        ))}
        {c.staff_notes?.map((n, i) => (
          <div key={`n${i}`} className="text-xs rounded-md bg-[#FFF8E1] px-3 py-2 text-ink-2 leading-5">
            <span className="text-ink-3">현장 메모 · {n.staff} · {fmtDate(n.date)}{n.follow_up ? " · 후속 연락 약속" : ""}</span><br />{n.note}
          </div>
        ))}
        {c.prior_contacts.map((p, i) => <div key={`p${i}`} className="text-xs text-ink-2">이전 연락 · {p}</div>)}
        {c.consent_sales === false && <div className="text-xs text-warn">영업 연락 미동의 · 본인 요청에 대한 응대로만 연락</div>}
      </div>

      <div className="px-5 py-4">
        {lead.status === "open" ? (
          <form className="flex gap-2" onSubmit={(e) => {
            e.preventDefault();
            // 연락 완료가 되면 이 패널은 목록에서 빠져 사라지므로, 콜백 대신 promise로 알림을 띄웁니다.
            act.mutateAsync({ path: `/api/leads/${encodeURIComponent(lead.email)}/${lead.event_id}/contacted`, body: { note } })
              .then(() => toast(`${lead.name}님 연락 완료 (${fmtDate(asOf)})`), (e) => toast(String(e.message), "bad"));
          }}>
            <input className="input flex-1" placeholder="연락 결과 메모" value={note} onChange={(e) => setNote(e.target.value)} />
            <button className="btn-primary"><CheckCircle2 size={14} />연락 완료</button>
          </form>
        ) : <div className="text-xs text-ink-2"><span className="text-good font-semibold">연락 완료</span> · {fmtDate(lead.contacted_on)} · {lead.note}</div>}
      </div>
    </div>
  );
}
