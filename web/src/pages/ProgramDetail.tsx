import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Play, Send, Sparkles, Wand2 } from "lucide-react";
import { useAction, useApi, type EventRow } from "../lib/api";
import { Badge, Card, ErrorNote, Loading, Metric, PageHeader, fmtDate, pct, useToast } from "../components/ui";
import { STAGE } from "./Overview";

interface Step { label: string; when: string; audience: string; total: number; pending: number; approved: number; sent: number; skipped: number }
interface Detail extends EventRow {
  segments: { attended: number; absent: number; consent: number; asked: number; repeat: number };
  steps: Step[];
}

export default function ProgramDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { data, error, isLoading } = useApi<Detail>(`/api/events/${id}`, false);
  const act = useAction();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;

  const run = (path: string, msg: (r: any) => string) =>
    act.mutate({ path }, { onSuccess: (r) => toast(msg(r)), onError: (e) => toast(String(e.message), "bad") });
  const closed = data.messages > 0;
  const approvedWaiting = data.steps.reduce((s, x) => s + x.approved, 0);
  const s = data.segments;

  return (
    <>
      <button onClick={() => nav("/programs")} className="btn-ghost -ml-3 mb-2 h-7 text-xs"><ArrowLeft size={14} />행사 여정</button>
      <PageHeader eyebrow={`${data.event_id} · ${data.type}`} title={data.name}
        description={<span className="num">{fmtDate(data.date, true)} · 신청 {data.applied}명 · 참석 {data.attended}명 · 설문 응답 {data.survey_responses}건</span>}
        actions={<>
          <Badge tone={STAGE[data.stage].tone} dot className="mr-1">{STAGE[data.stage].label}</Badge>
          {!closed && <button className="btn-primary" onClick={() => run(`/api/events/${id}/close`, (r) => `초안 ${r.saved}통을 만들었습니다`)}><Play size={14} />행사 종료 처리</button>}
          {closed && data.pending > 0 && <button className="btn-secondary" onClick={() => run(`/api/review/approve-auto?event=${id}`, (r) => `${r.approved}통 자동 승인`)}><Sparkles size={14} />자동 승인 실행</button>}
          {closed && data.pending > 0 && <button className="btn-primary" onClick={() => nav(`/review?event=${id}`)}>검토함에서 보기</button>}
          {approvedWaiting > 0 && <button className="btn-primary" onClick={() => run(`/api/review/send?event=${id}`, (r) => `${r.sent}통 발송 기록`)}><Send size={14} />승인분 발송</button>}
          {closed && data.followups === 0 && <button className="btn-secondary" onClick={() => run(`/api/events/${id}/followups`, (r) => `후속 글 ${r.saved}통 예약 (간격 조정 ${r.deferred})`)}><Wand2 size={14} />D+14 후속 글 예약</button>}
        </>} />

      <div className="grid grid-cols-5 gap-3 mb-4">
        <Metric label="행사 후 첫 연락" value={data.first_touch_days === null ? "-" : `D+${data.first_touch_days}`}
          target="D+1" met={data.first_touch_days === null ? undefined : data.first_touch_on_target}
          hint={data.first_touch_days === null ? "종료 처리 전" : undefined} />
        <Metric label="맞춤 비율" value={`${pct(data.explicit, data.thanks_sent)}%`} hint={<span className="num">{data.explicit} / {data.thanks_sent}통</span>} />
        <Metric label="전달된 글" value={data.articles} unit="건" />
        <Metric label="리드 전달" value={data.leads} unit="명" />
        <Metric label="검토 대기" value={data.pending} unit="통" />
      </div>

      <div className="grid grid-cols-[1fr_320px] gap-4">
        <Card title="여정 단계" description="단계마다 대상과 처리 상태" pad={false}>
          <table className="w-full">
            <thead><tr>
              <th className="th">단계</th><th className="th">대상</th><th className="th">시점</th>
              <th className="th text-right">초안</th><th className="th w-[220px]">처리</th>
            </tr></thead>
            <tbody>
              {data.steps.map((st) => (
                <tr key={st.label}>
                  <td className="td font-medium">{st.label}</td>
                  <td className="td text-ink-2 text-xs">{st.audience}</td>
                  <td className="td text-ink-3 text-xs num">{st.when}</td>
                  <td className="td text-right num font-semibold">{st.total}</td>
                  <td className="td">
                    {st.total === 0 ? <span className="text-xs text-ink-4">{closed ? "대상 없음" : "종료 처리 전"}</span> : (
                      <div>
                        <div className="flex h-1.5 rounded-full overflow-hidden bg-[#EDECE8] gap-[2px]">
                          <div className="bg-after" style={{ width: `${(st.sent / st.total) * 100}%` }} />
                          <div className="bg-[#6C9A7E]" style={{ width: `${(st.approved / st.total) * 100}%` }} />
                          <div className="bg-warn/70" style={{ width: `${(st.pending / st.total) * 100}%` }} />
                        </div>
                        <div className="text-2xs text-ink-3 mt-1 num">발송 {st.sent} · 승인 {st.approved} · 검토 {st.pending}{st.skipped ? ` · 제외 ${st.skipped}` : ""}</div>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="참가자 구성" description="개인화에 쓸 수 있는 신호">
          <div className="space-y-3">
            {[
              ["참석", s.attended, s.attended + s.absent],
              ["수신 동의 (참석자 중)", s.consent, s.attended],
              ["사전 질문 남김", s.asked, s.attended],
              ["재참석", s.repeat, s.attended],
            ].map(([k, v, base]) => (
              <div key={k as string}>
                <div className="flex justify-between text-xs"><span className="text-ink-2">{k}</span><span className="num font-semibold">{v}<span className="text-ink-3 font-normal"> / {base}</span></span></div>
                <div className="h-1.5 rounded-full bg-[#EDECE8] mt-1.5 overflow-hidden"><div className="h-full bg-brand rounded-full" style={{ width: `${pct(v as number, base as number)}%` }} /></div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
