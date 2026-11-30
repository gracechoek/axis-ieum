import { useApi, type Account, type EventRow, type Gap, type Health, type Kpis, type Stage } from "../lib/api";
import { EventMix, Funnel, Legend, MIX_COLORS, MIX_LABELS } from "../components/charts";
import { Card, ErrorNote, Loading, Metric, MetricGroup, PageHeader, TargetMetric, pct } from "../components/ui";

interface Data { kpis: Kpis; events: EventRow[]; lifecycle: Stage[]; gap: Gap; health: Health; accounts: Account[];
  segments: { sectors: { sector: string; contacts: number; leads: number }[]; stages: { stage: string; contacts: number }[] } }

export default function Analytics() {
  const { data, error, isLoading } = useApi<Data>("/api/analytics");
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;
  const { kpis, events } = data;
  const rel = kpis.relevance;
  const ns = kpis.north_star;
  const nsPct = pct(ns.value, ns.base), relPct = pct(rel.explicit, rel.total), speedPct = pct(kpis.speed.on_target, kpis.speed.events);

  return (
    <>
      <PageHeader eyebrow="인사이트" title="분석"
        description="북극성 지표 아래에 속도 · 적합성 · 도달 · 전환의 네 가지 선행 지표를 둡니다. 목표는 정책에서 정합니다." />

      <Card title="지표 체계" description="북극성 지표 하나와, 그 아래 속도 · 적합성(목표 있음)과 도달 · 전환(활동량)" className="mb-4">
        <div className="grid grid-cols-[3fr_2fr] gap-6">
          <MetricGroup title="목표 대비" scope="3분기 누적" cols={3}>
            <TargetMetric eyebrow="북극성" label="48시간 내 맞춤 연락률" value={`${nsPct}%`} progress={nsPct} target={ns.target_pct} targetLabel={`${ns.target_pct}%`}
              definition="행사 후 48시간 안에 본인이 남긴 신호에 맞춘 연락을 받은 참석 건의 비율"
              detail={<span className="num">참석 {ns.base}건 중 {ns.value}건</span>}
              gapText={nsPct >= ns.target_pct ? "목표를 달성했습니다" : `목표까지 ${ns.target_pct - nsPct}%p 부족`} />
            <TargetMetric eyebrow="속도" label="첫 연락 기한 준수" value={`${kpis.speed.on_target}/${kpis.speed.events}`} progress={speedPct} target={100}
              targetLabel={`D+${kpis.speed.target_days} 이내`} definition="첫 연락이 목표 기한 안에 나간 행사의 수"
              detail={<span className="num">행사 기준 · 중앙값 D+{kpis.speed.median_days ?? "-"}</span>}
              gapText={speedPct >= 100 ? "모든 행사가 기한 안에 연락했습니다" : `${kpis.speed.events - kpis.speed.on_target}개 행사가 기한을 넘겼습니다`} />
            <TargetMetric eyebrow="적합성" label="맞춤 메일 비율" value={`${relPct}%`} progress={relPct} target={rel.target_pct} targetLabel={`${rel.target_pct}%`}
              definition="발송한 메일 중 본인 신호에 맞춘 메일의 비율"
              detail={<span className="num">발송 {rel.total}통 중 {rel.explicit}통</span>}
              gapText={relPct >= rel.target_pct ? "목표를 달성했습니다" : `목표까지 ${rel.target_pct - relPct}%p 부족`} />
          </MetricGroup>
          <MetricGroup title="활동" scope="3분기 누적" cols={2}>
            <Metric label="도달 · 전달된 글" value={kpis.reach.articles_delivered} unit="건" hint={<span className="num">{kpis.reach.contacts_reached}명에게 도달</span>} />
            <Metric label="전환 · 영업 전달" value={kpis.leads.total} unit="명" hint={<span className="num">요청 {kpis.leads.triggers} · MQL {kpis.leads.mql}</span>} />
          </MetricGroup>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4 mb-4">
        <Card title="행사별 연락 구성" description="발송한 메일이 무엇에 맞춰졌는지. 오른쪽은 본인 신호 비율과 발송 수입니다."
          actions={<Legend items={(Object.keys(MIX_COLORS) as (keyof typeof MIX_COLORS)[]).map((k) => ({ label: MIX_LABELS[k], color: MIX_COLORS[k] }))} />}>
          <EventMix rows={events.map((e) => ({ label: e.name, sub: `${e.event_id} · ${e.type}`, mix: e.mix }))} />
          <p className="text-2xs text-ink-3 mt-4 leading-4">E01·E02의 일반 안내 비율이 높은 것은 분기 초 행사라 발송 시점에 발행된 글이 적었기 때문입니다(E01 감사 메일일 기준 2편). 행사 후기 글을 행사 직후에 발행하면 질문이 없는 참석자에게도 맞춘 글을 보낼 수 있습니다.</p>
        </Card>
        <Card title="생애주기 전환" description="참석자 → 관여 → MQL → 영업 전달 → 연락 완료">
          <Funnel stages={data.lifecycle} />
          <p className="text-2xs text-ink-3 mt-4 leading-4">리드 점수는 가설 모델입니다. 연락 기록 25건으로 점검한 결과 긍정 결과와 회신 없음의 평균 점수 차이가 작아(37.1 대 34.5), 분기마다 실제 문의 결과로 가중치를 보정합니다.</p>
        </Card>
      </div>

      <div className="grid grid-cols-2 gap-4 mb-4">
        <Card title="업종군별 참석자와 리드" description="온톨로지로 회사명에서 업종을 추론 · 참석자 기준" pad={false}>
          <table className="w-full">
            <thead><tr><th className="th">업종군</th><th className="th w-[40%]">참석자</th><th className="th text-right">리드</th><th className="th text-right">리드 비율</th></tr></thead>
            <tbody>{data.segments.sectors.map((r) => {
              const max = Math.max(...data.segments.sectors.map((x) => x.contacts));
              return (
                <tr key={r.sector}><td className="td">{r.sector}</td>
                  <td className="td"><div className="flex items-center gap-2"><div className="h-2 rounded-r-[3px] bg-brand" style={{ width: `${(r.contacts / max) * 100}%` }} /><span className="num text-2xs text-ink-3">{r.contacts}</span></div></td>
                  <td className="td text-right num">{r.leads}</td><td className="td text-right num">{pct(r.leads, r.contacts)}%</td></tr>
              );
            })}</tbody>
          </table>
        </Card>
        <Card title="구매 단계 분포" description="사전 질문을 구매 단계(인지 · 검토 · 결정)로 해석 · 참석자 기준">
          <div className="space-y-3">
            {data.segments.stages.map((r) => {
              const total = data.segments.stages.reduce((a, x) => a + x.contacts, 0) || 1;
              return (
                <div key={r.stage} className="grid grid-cols-[110px_1fr_70px] items-center gap-3">
                  <span className="text-xs text-ink-2">{r.stage}</span>
                  <div className="h-6 rounded-md bg-[#F1F0EC] overflow-hidden"><div className="h-full rounded-md"
                    style={{ width: `${(r.contacts / total) * 100}%`, background: { 결정: "#0E1612", 검토: "#2457A6", 인지: "#8B9AA8" }[r.stage] ?? "#D9D8D2" }} /></div>
                  <span className="num text-xs text-right">{r.contacts}명 <span className="text-ink-3">{pct(r.contacts, total)}%</span></span>
                </div>
              );
            })}
          </div>
          <p className="text-2xs text-ink-3 mt-4 leading-4">'판단 근거 없음'은 사전 질문을 남기지 않은 참석자입니다. 표준 신청 양식의 질문 칸이 이 비율을 줄입니다. 단계 매핑은 검수 전 가설이며 리드 점수에는 쓰지 않습니다.</p>
        </Card>
      </div>

      <Card title="행사별 성과" description="어느 행사가 관여와 리드를 만들었는지" pad={false} className="mb-4">
        <table className="w-full">
          <thead><tr>
            <th className="th">행사</th><th className="th text-right">참석</th><th className="th text-right">설문 응답</th>
            <th className="th text-right">감사 메일</th><th className="th text-right">맞춤 비율</th><th className="th text-right">D+14 글</th>
            <th className="th text-right">글 전달</th><th className="th text-right">리드</th><th className="th text-right">참석 대비 리드</th>
          </tr></thead>
          <tbody>{events.map((e) => (
            <tr key={e.event_id}>
              <td className="td"><span className="font-medium">{e.name}</span><span className="text-2xs text-ink-3 ml-2">{e.type}</span></td>
              <td className="td text-right num">{e.attended}</td>
              <td className="td text-right num">{e.survey_responses}</td>
              <td className="td text-right num">{e.thanks_sent}</td>
              <td className="td text-right num">{pct(e.explicit, e.thanks_sent)}%</td>
              <td className="td text-right num">{e.followups}</td>
              <td className="td text-right num">{e.articles}</td>
              <td className="td text-right num font-semibold">{e.leads}</td>
              <td className="td text-right num">{pct(e.leads, e.attended)}%</td>
            </tr>))}</tbody>
        </table>
      </Card>

      <div className="grid grid-cols-[1fr_1fr] gap-4">
        <Card title="리드가 있는 계정" description="같은 회사에서 2명 이상 참석한 계정 중 상위" pad={false}>
          <table className="w-full">
            <thead><tr><th className="th">계정</th><th className="th text-right">연락처</th><th className="th text-right">참석</th><th className="th text-right">최고 점수</th><th className="th text-right">리드</th></tr></thead>
            <tbody>{data.accounts.slice(0, 8).map((a) => (
              <tr key={a.key}><td className="td font-medium">{a.account}</td><td className="td text-right num">{a.contacts}</td>
                <td className="td text-right num">{a.attendances}</td><td className="td text-right num">{a.max_score}</td><td className="td text-right num">{a.qualified}</td></tr>))}</tbody>
          </table>
        </Card>
        <Card title="데이터 품질" description="모든 지표의 전제">
          <div className="grid grid-cols-2 gap-3">
            {[
              ["명단 형식", `${data.health.schemas}종 자동 정규화`, "열 이름·값 표기 통일"],
              ["연락처", `${data.health.contacts}명`, `신청 ${data.health.registrations}건 · 중복 ${data.health.duplicates_merged}건 통합`],
              ["회사명 표기", `${data.health.company_variants_merged}건 통합`, `${data.health.companies}개 회사`],
              ["설문 식별률", `${pct(data.health.survey_identified, data.health.survey_total)}%`, `목표 ${data.health.survey_target_pct}% · 개인별 설문 링크 적용 응답부터`],
            ].map(([k, v, s]) => (
              <div key={k} className="rounded-lg border border-line px-4 py-3">
                <div className="text-2xs text-ink-3">{k}</div><div className="num font-semibold mt-1">{v}</div><div className="text-2xs text-ink-3 mt-0.5">{s}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
