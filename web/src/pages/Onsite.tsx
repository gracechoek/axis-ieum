import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CalendarClock, QrCode, RefreshCw, StickyNote } from "lucide-react";
import { useAction, useApi, useAsOf } from "../lib/api";
import { Avatar, Badge, Card, Empty, ErrorNote, Loading, Metric, PageHeader, ScoreBar, Segmented, fmtDate, useToast } from "../components/ui";
import Invites from "../components/Invites";

interface EventSummary { id: string; name: string; date: string; type: string; demo: boolean; registered: number; checked_in: number; notes: number; follow_ups: number;
  last_sync: { source: string; received: number; created: number; updated: number; received_at: string } | null }
interface Detail {
  attendees: { token: string; code: string; name: string; company: string; title: string | null; role_label: string; email: string;
    checked_in_at: string | null; notes: number; prior_events: string[]; score: number }[];
  notes: { id: number; name: string; email: string; staff: string; note: string; follow_up: boolean; created_at: string }[];
}

export default function Onsite() {
  const { data: events, error, isLoading } = useApi<EventSummary[]>("/api/onsite", false);
  const [selected, setSelected] = useState<string | null>(null);
  if (isLoading) return <Loading />;
  if (error || !events) return <ErrorNote error={error} />;
  const current = events.find((e) => e.id === selected) ?? events[0];

  return (
    <>
      <PageHeader eyebrow="운영" title="현장 운영"
        description="신청은 기존 신청 시스템이 받고, 명단이 들어오면 이 시스템이 참가자별 입장 QR을 발급해 돌려줍니다(참가 확정 메일에 포함). 입구에서 스캔하면 출석이 기록되고, 필요하면 같은 화면에서 대화 메모를 남깁니다." />
      {!current ? <div className="card"><Empty title="신청을 받는 행사가 없습니다" icon={<CalendarClock size={18} />} /></div>
        : <EventPanel key={current.id} event={current} others={events} onSelect={setSelected} />}
    </>
  );
}

function EventPanel({ event, others, onSelect }: { event: EventSummary; others: EventSummary[]; onSelect: (id: string) => void }) {
  const { data } = useApi<Detail>(`/api/onsite/${event.id}`);
  const { asOf, setAsOf } = useAsOf();
  const nav = useNavigate();
  const toast = useToast();
  const act = useAction();
  const [tab, setTab] = useState<"attendees" | "invites">("attendees");

  return (
    <>
      <div className="card px-5 py-4 mb-4 flex items-center gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-[15px] font-semibold">{event.name}</span>
            {event.demo && <Badge>데모 행사</Badge>}
            {others.length > 1 && (
              <select className="input h-7 text-xs ml-2" value={event.id} onChange={(e) => onSelect(e.target.value)}>
                {others.map((o) => <option key={o.id} value={o.id}>{o.id} · {o.name}</option>)}
              </select>
            )}
          </div>
          <div className="text-xs text-ink-3 mt-0.5 num">{event.id} · {fmtDate(event.date, true)} · {event.type}</div>
        </div>
        {asOf !== event.date && (
          <button className="btn-ghost text-xs" onClick={() => { setAsOf(event.date); toast(`기준일을 행사일(${fmtDate(event.date)})로 맞췄습니다`); }}>
            <CalendarClock size={14} />기준일을 행사일로
          </button>
        )}
        <button className="btn-primary" onClick={() => nav(`/checkin/${event.id}`)}><QrCode size={14} />체크인 화면</button>
      </div>

      <div className="card px-5 py-3.5 mb-4 flex items-center gap-4">
        <span className="w-8 h-8 rounded-lg bg-brand-50 text-brand flex items-center justify-center shrink-0"><RefreshCw size={15} /></span>
        <div className="flex-1 min-w-0 text-sm">
          <div className="font-medium">신청 시스템 연동 <span className="text-2xs text-ink-3 font-normal ml-1">기존 신청 어드민 → 이 시스템 (트리거)</span></div>
          <div className="text-xs text-ink-3 mt-0.5 num">
            {event.last_sync ? `마지막 수신 ${fmtDate(event.last_sync.received_at)} ${event.last_sync.received_at.slice(11, 16)} · ${event.last_sync.received}명 (신규 ${event.last_sync.created} · 갱신 ${event.last_sync.updated}) · ${event.last_sync.source}`
              : "아직 받은 명단이 없습니다"} · 받는 즉시 참가자별 입장 코드와 QR 주소를 돌려줍니다
          </div>
        </div>
        <button className="btn-secondary" onClick={() => act.mutateAsync({ path: `/api/integrations/demo/${event.id}` })
          .then((r: any) => toast(`신청 명단 ${r.received}명 수신 · 신규 ${r.created} · 갱신 ${r.updated}`))}><RefreshCw size={14} />명단 다시 받기 (데모)</button>
      </div>

      <div className="grid grid-cols-4 gap-3 mb-4">
        <Metric label="신청" value={event.registered} unit="명" />
        <Metric label="입장" value={event.checked_in} unit="명" hint={event.registered ? <span className="num">신청 대비 {Math.round((event.checked_in / event.registered) * 100)}%</span> : undefined} />
        <Metric label="현장 메모" value={event.notes} unit="건" />
        <Metric label="후속 연락 약속" value={event.follow_ups} unit="건" hint="영업 담당에게 바로 전달됨" />
      </div>

      <div className="mb-4"><Segmented<"attendees" | "invites"> value={tab} onChange={setTab} options={[
        { value: "attendees", label: "참가자 · 현장 메모" }, { value: "invites", label: "초대 추천" }]} /></div>

      {tab === "invites" ? <Invites eventId={event.id} /> : (
      <div className="grid grid-cols-[1fr_380px] gap-4 items-start">
        <Card title="참가자" description="신청 순 · 입장하면 시각이 표시됩니다" pad={false}>
          {!data ? <Loading /> : data.attendees.length === 0 ? <Empty title="아직 신청자가 없습니다">신청 링크를 행사 안내에 넣어 주세요.</Empty> : (
            <table className="w-full">
              <thead><tr><th className="th">참가자</th><th className="th">직무</th><th className="th">리드 점수</th><th className="th">입장</th><th className="th text-right">메모</th></tr></thead>
              <tbody>{data.attendees.map((a) => (
                <tr key={a.token} className="row-hover" onClick={() => nav(`/contacts/${encodeURIComponent(a.email)}`)}>
                  <td className="td"><div className="flex items-center gap-2.5"><Avatar name={a.name} size={28} />
                    <div><div className="font-medium flex items-center gap-1.5">{a.name}{a.prior_events.length > 0
                      ? <span title={`이전에 참석한 행사: ${a.prior_events.join(", ")}`}><Badge tone="brand">이전 참석 {a.prior_events.length}회</Badge></span>
                      : <Badge>첫 참석</Badge>}</div>
                      <div className="text-2xs text-ink-3">{a.company}{a.title ? ` · ${a.title}` : ""}</div></div></div></td>
                  <td className="td text-xs text-ink-2">{a.role_label}</td>
                  <td className="td"><ScoreBar score={a.score} compact /></td>
                  <td className="td">{a.checked_in_at ? <span className="text-xs text-good num">{a.checked_in_at.slice(11, 16)} 입장</span>
                    : <a href={`/ticket/${a.token}`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()} className="text-xs text-ink-3 num hover:text-brand">코드 {a.code} · QR</a>}</td>
                  <td className="td text-right num text-xs">{a.notes || <span className="text-ink-4">-</span>}</td>
                </tr>))}</tbody>
            </table>
          )}
        </Card>
        <Card title="현장 메모" description="최근 것부터">
          {!data || data.notes.length === 0 ? <div className="text-xs text-ink-3 py-6 text-center">체크인 화면에서 남긴 메모가 여기에 모입니다.</div> : (
            <ul className="space-y-3">
              {data.notes.map((n) => (
                <li key={n.id} className="text-sm">
                  <div className="flex items-center gap-1.5"><StickyNote size={12} className="text-ink-3" /><span className="font-medium">{n.name}</span>
                    {n.follow_up && <Badge tone="dark">후속 연락 약속</Badge>}<span className="ml-auto text-2xs text-ink-3 num">{n.staff} · {fmtDate(n.created_at)}</span></div>
                  <div className="text-xs text-ink-2 mt-1 leading-5">{n.note}</div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      )}
    </>
  );
}
