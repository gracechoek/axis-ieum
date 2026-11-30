import { useNavigate } from "react-router-dom";
import { AlertCircle, ChevronRight, Clock3, FileCheck2, Inbox, Sparkles } from "lucide-react";
import { useApi, type EventRow, type Overview as OverviewData } from "../lib/api";
import { Funnel, StackBar } from "../components/charts";
import { Badge, Card, ErrorNote, Loading, Metric, MetricGroup, PageHeader, TargetMetric, fmtDate, pct, type Tone } from "../components/ui";

export const STAGE: Record<EventRow["stage"], { label: string; tone: Tone }> = {
  not_started: { label: "종료 처리 전", tone: "neutral" },
  review: { label: "검토 중", tone: "warn" },
  nurture: { label: "후속 진행", tone: "info" },
  complete: { label: "완료", tone: "good" },
};

export default function Overview() {
  const { data, error, isLoading } = useApi<OverviewData>("/api/overview");
  const nav = useNavigate();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;
  const { kpis, attention, health } = data;
  const ns = kpis.north_star;
  const rel = kpis.relevance;
  const nsPct = pct(ns.value, ns.base);
  const relPct = pct(rel.explicit, rel.total);
  const speedPct = pct(kpis.speed.on_target, kpis.speed.events);

  const attentionItems = [
    ...attention.review.map((r) => ({
      icon: <Inbox size={15} />, tone: r.level === "block" ? "bad" : "warn", title: `${r.label} ${r.count}건`,
      detail: "검토함에서 확인", to: "/review",
    })),
    attention.leads_overdue > 0 && { icon: <Clock3 size={15} />, tone: "bad", title: `연락 기한 지난 리드 ${attention.leads_overdue}건`, detail: "SLA 7일 초과", to: "/leads" },
    attention.leads_due_soon > 0 && { icon: <Clock3 size={15} />, tone: "warn", title: `2일 안에 마감되는 리드 ${attention.leads_due_soon}건`, detail: "리드에서 확인", to: "/leads" },
    attention.answers_unreviewed > 0 && { icon: <FileCheck2 size={15} />, tone: "warn", title: `검수 전 답변 ${attention.answers_unreviewed}종`, detail: "검수하면 자동 승인 대상이 늘어남", to: "/content" },
    attention.auto_ready > 0 && { icon: <Sparkles size={15} />, tone: "good", title: `자동 승인 대기 ${attention.auto_ready}통`, detail: "정책상 위험 요인 없음", to: "/review" },
    ...attention.events_not_closed.map((e) => ({ icon: <AlertCircle size={15} />, tone: "bad", title: `${e} 종료 처리 전`, detail: "행사 여정에서 시작", to: `/programs/${e}` })),
  ].filter(Boolean) as { icon: JSX.Element; tone: Tone; title: string; detail: string; to: string }[];

  return (
    <>
      <PageHeader eyebrow={`2026년 3분기 · 기준일 ${fmtDate(data.as_of, true)}`} title="개요"
        description="행사에서 만난 사람에게 48시간 안에, 그 사람이 남긴 신호에 맞춘 연락이 나가는지를 가장 먼저 봅니다." />

      <div className="grid grid-cols-[3fr_2fr] gap-6 mb-6">
        <MetricGroup title="목표 대비" scope={`3분기 누적 · ${fmtDate(data.as_of)} 기준`} cols={3}>
          <TargetMetric label="48시간 내 맞춤 연락률" value={`${nsPct}%`} progress={nsPct} target={ns.target_pct} targetLabel={`${ns.target_pct}%`}
            definition="행사 후 48시간 안에 본인이 남긴 신호(사전 질문, 재참석, 관심 주제, 행사 후기)에 맞춘 연락을 받은 참석 건의 비율"
            detail={<span className="num">참석 {ns.base}건 중 {ns.value}건</span>}
            gapText={nsPct >= ns.target_pct ? "목표를 달성했습니다" : `목표까지 ${ns.target_pct - nsPct}%p 부족`} />
          <TargetMetric label="첫 연락 기한 준수" value={`${kpis.speed.on_target}/${kpis.speed.events}`} progress={speedPct} target={100}
            targetLabel={`D+${kpis.speed.target_days} 이내`}
            definition="종료 처리한 행사 중 첫 연락(감사 메일)이 목표 기한 안에 나간 행사의 수"
            detail={<span className="num">행사 기준 · 중앙값 D+{kpis.speed.median_days ?? "-"}</span>}
            gapText={speedPct >= 100 ? "모든 행사가 기한 안에 연락했습니다" : `${kpis.speed.events - kpis.speed.on_target}개 행사가 기한을 넘겼습니다`} />
          <TargetMetric label="맞춤 메일 비율" value={`${relPct}%`} progress={relPct} target={rel.target_pct} targetLabel={`${rel.target_pct}%`}
            definition="발송한 메일 중 본인 신호에 맞춘 메일의 비율 (나머지는 직함 추정 또는 일반 안내)"
            detail={<span className="num">발송 {rel.total}통 중 {rel.explicit}통</span>}
            gapText={relPct >= rel.target_pct ? "목표를 달성했습니다" : `목표까지 ${rel.target_pct - relPct}%p 부족`} />
        </MetricGroup>
        <MetricGroup title="활동" scope="3분기 누적" cols={2}>
          <Metric label="전달된 글" value={kpis.reach.articles_delivered} unit="건"
            hint={<span className="num">{kpis.reach.contacts_reached}명에게 도달</span>} />
          <Metric label="영업 전달 리드" value={kpis.leads.total} unit="명"
            hint={<span className="num">미연락 {kpis.leads.open} · 기한 지남 {kpis.leads.overdue}</span>} />
        </MetricGroup>
      </div>

      <div className="grid grid-cols-[1fr_340px] gap-4 mb-4">
        <Card title="행사별 진행" description="행사 다음 날 감사 메일이 나가고, D+14에 관심 주제 글이 이어집니다." pad={false}>
          <table className="w-full">
            <thead><tr>
              <th className="th">행사</th><th className="th">상태</th><th className="th text-right">첫 연락</th>
              <th className="th text-right">맞춤 비율</th><th className="th text-right">글 전달</th>
              <th className="th text-right">리드</th><th className="th text-right">검토 대기</th><th className="th w-8" />
            </tr></thead>
            <tbody>
              {data.events.map((e) => (
                <tr key={e.event_id} className="row-hover" onClick={() => nav(`/programs/${e.event_id}`)}>
                  <td className="td">
                    <div className="font-medium">{e.name}</div>
                    <div className="text-2xs text-ink-3 num">{e.event_id} · {fmtDate(e.date)} · 참석 {e.attended}</div>
                  </td>
                  <td className="td"><Badge tone={STAGE[e.stage].tone} dot>{STAGE[e.stage].label}</Badge></td>
                  <td className="td text-right num">
                    {e.first_touch_days === null ? <span className="text-ink-4">-</span> : (
                      <span className={e.first_touch_on_target ? "font-semibold" : "font-semibold text-warn"}>D+{e.first_touch_days}</span>
                    )}
                  </td>
                  <td className="td text-right num">{pct(e.explicit, e.thanks_sent)}%</td>
                  <td className="td text-right num">{e.articles}</td>
                  <td className="td text-right num">{e.leads}</td>
                  <td className="td text-right num">{e.pending ? <span className="font-semibold text-warn">{e.pending}</span> : <span className="text-ink-4">0</span>}</td>
                  <td className="td text-ink-4"><ChevronRight size={15} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="확인이 필요한 항목" description="사람의 판단이 필요한 것만 모았습니다.">
          {attentionItems.length === 0 ? <div className="text-sm text-ink-3 py-6 text-center">확인할 항목이 없습니다</div> : (
            <div className="-mx-2">
              {attentionItems.map((it, i) => (
                <button key={i} onClick={() => nav(it.to)} className="w-full flex items-center gap-3 px-2 py-2.5 rounded-lg hover:bg-canvas text-left group">
                  <span className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${{ bad: "bg-bad-bg text-bad", warn: "bg-warn-bg text-warn", good: "bg-good-bg text-good" }[it.tone as "bad"] ?? "bg-canvas text-ink-3"}`}>{it.icon}</span>
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm font-medium truncate">{it.title}</span>
                    <span className="block text-2xs text-ink-3">{it.detail}</span>
                  </span>
                  <ChevronRight size={14} className="text-ink-4 group-hover:text-ink-2" />
                </button>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-[1fr_1fr_340px] gap-4">
        <Card title="생애주기" description="리드 점수(적합도 + 관여도) 기준. 오른쪽 숫자는 참석자 대비 비율입니다.">
          <Funnel stages={data.lifecycle} />
        </Card>
        <Card title="연락의 적합성" description="발송된 메일이 무엇에 맞춰졌는지">
          <StackBar parts={[
            { label: "본인 신호", value: rel.explicit, color: "#0F7A4A" },
            { label: "직함 추정", value: rel.inferred, color: "#2A6FDB" },
            { label: "일반 안내", value: rel.generic, color: "#C2417A" },
          ]} />
          <p className="text-xs text-ink-3 mt-4 leading-5">
            본인 신호는 사전 질문, 재참석, 설문 관심 주제, 그 행사의 후기 글입니다. 일반 안내는 신호가 없어
            감사와 자료만 담은 메일이고, 직함 추정은 검토를 거친 뒤에만 나갑니다.
          </p>
        </Card>
        <Card title="데이터 상태" description="모든 지표의 전제">
          <dl className="space-y-2.5 text-sm">
            {[
              ["연락처", `${health.contacts}명`, `신청 ${health.registrations}건 · 중복 ${health.duplicates_merged}건 통합`],
              ["회사명 표기 통합", `${health.company_variants_merged}건`, `${health.companies}개 회사`],
              ["설문 식별률", `${pct(health.survey_identified, health.survey_total)}%`, `${health.survey_identified}/${health.survey_total} · 목표 ${health.survey_target_pct}%`],
              ["식별 불가 연락 요청", `${health.unidentified_contact_requests}건`, "개인별 설문 링크로 해소"],
              ["사전 질문 유형", `${health.question_types}종`, `${health.questions_total}건`],
            ].map(([k, v, s]) => (
              <div key={k} className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-2">{k}</dt>
                <dd className="text-right"><span className="num font-semibold">{v}</span><span className="block text-2xs text-ink-3">{s}</span></dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>
    </>
  );
}
