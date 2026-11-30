import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import clsx from "clsx";
import { Check, Lightbulb, PencilLine, Send, Sparkles, X } from "lucide-react";
import { useAction, useApi, type Level, type MessageDetail, type MessageRow } from "../lib/api";
import MailPreview from "../components/MailPreview";
import {
  Avatar, Badge, Callout, Empty, ErrorNote, LEVEL, LevelBadge, Loading, PageHeader, ScoreBar, Segmented, fmtDate, useToast,
} from "../components/ui";

type Status = "pending" | "approved" | "sent";

export default function Review() {
  const [params, setParams] = useSearchParams();
  const event = params.get("event") ?? "";
  const [status, setStatus] = useState<Status>("pending");
  const [level, setLevel] = useState<"all" | Level>("all");
  const { data: meta } = useApi<{ events: { id: string; name: string }[] }>("/api/meta", false);
  const { data: rows, error, isLoading } = useApi<MessageRow[]>(`/api/messages?status=${status}${event ? `&event=${event}` : ""}`, false);
  const [selected, setSelected] = useState<string | null>(null);
  const toast = useToast();
  const act = useAction();

  const counts = useMemo(() => {
    const c = { all: rows?.length ?? 0, review: 0, block: 0, auto: 0 };
    rows?.forEach((r) => { c[r.level] += 1; });
    return c;
  }, [rows]);
  const list = useMemo(() => (rows ?? []).filter((r) => level === "all" || r.level === level), [rows, level]);
  const current = list.find((r) => r.id === selected) ?? list[0];
  const idx = current ? list.indexOf(current) : -1;

  useEffect(() => { setSelected(null); }, [status, level, event]);

  const go = (d: number) => { const n = list[idx + d]; if (n) setSelected(n.id); };
  const doAction = (id: string, action: "approve" | "skip" | "reopen") => {
    const next = list[idx + 1] ?? list[idx - 1];
    act.mutate({ path: `/api/messages/${id}/${action}` }, {
      onSuccess: () => { toast({ approve: "승인했습니다", skip: "발송에서 제외했습니다", reopen: "검토 대기로 되돌렸습니다" }[action]); setSelected(next?.id ?? null); },
      onError: (e) => toast(e.message, "bad"),
    });
  };

  return (
    <>
      <PageHeader eyebrow="운영" title="검토함"
        description="정책 엔진이 모든 초안의 위험 요인을 평가합니다. 위험 요인이 없는 초안은 자동 승인되고, 사람은 검토가 필요한 초안만 봅니다."
        actions={<>
          {status === "pending" && counts.auto > 0 && (
            <button className="btn-secondary" onClick={() => act.mutate({ path: `/api/review/approve-auto${event ? `?event=${event}` : ""}` },
              { onSuccess: (r: any) => toast(`${r.approved}통 자동 승인`) })}><Sparkles size={14} />자동 승인 {counts.auto}통 실행</button>
          )}
          {status === "approved" && counts.all > 0 && (
            <button className="btn-primary" onClick={() => act.mutate({ path: `/api/review/send${event ? `?event=${event}` : ""}` },
              { onSuccess: (r: any) => toast(`${r.sent}통 발송 기록`) })}><Send size={14} />{counts.all}통 발송</button>
          )}
        </>} />

      <div className="flex items-center gap-3 mb-4">
        <Segmented<Status> value={status} onChange={setStatus} options={[
          { value: "pending", label: "승인 대기" }, { value: "approved", label: "승인됨" }, { value: "sent", label: "발송됨" }]} />
        {status === "pending" && (
          <Segmented<"all" | Level> value={level} onChange={setLevel} options={[
            { value: "all", label: "전체", count: counts.all }, { value: "block", label: "수정 필요", count: counts.block },
            { value: "review", label: "검토 필요", count: counts.review }, { value: "auto", label: "자동 승인", count: counts.auto }]} />
        )}
        <select className="input h-8 text-xs" value={event} onChange={(e) => setParams(e.target.value ? { event: e.target.value } : {})}>
          <option value="">모든 행사</option>
          {meta?.events.map((e) => <option key={e.id} value={e.id}>{e.id} · {e.name}</option>)}
        </select>
        <div className="flex-1" />
        <div className="text-2xs text-ink-3 flex items-center gap-1.5">
          <span className="kbd">J</span><span className="kbd">K</span> 이동 <span className="kbd ml-1.5">A</span> 승인
          <span className="kbd ml-1.5">E</span> 수정 <span className="kbd ml-1.5">S</span> 제외
        </div>
      </div>

      {isLoading ? <Loading /> : error ? <ErrorNote error={error} /> : list.length === 0 ? (
        <div className="card"><Empty title={status === "pending" ? "검토할 초안이 없습니다" : "해당하는 메일이 없습니다"}>
          {status === "pending" ? "행사가 끝나면 행사 여정에서 종료 처리를 하세요. 초안이 이곳에 들어옵니다." : "다른 상태를 고르세요."}
        </Empty></div>
      ) : (
        <div className="grid grid-cols-[360px_1fr] gap-4 items-start">
          <div className="card overflow-hidden">
            <div className="px-4 h-10 flex items-center justify-between border-b border-line text-2xs text-ink-3">
              <span className="num">{list.length}통</span><span>위험도 · 발송 예정일 순</span>
            </div>
            <div className="max-h-[calc(100vh-260px)] overflow-y-auto scroll-thin">
              {list.map((r) => (
                <button key={r.id} onClick={() => setSelected(r.id)}
                  className={clsx("w-full text-left px-4 py-3 border-b border-line/70 flex gap-3 transition-colors",
                    current?.id === r.id ? "bg-brand-50/70 shadow-[inset_2px_0_0_#1D5F3A]" : "hover:bg-[#FAFAF8]")}>
                  <Avatar name={r.name} size={30} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-sm truncate">{r.name}<span className="text-ink-3 font-normal ml-1.5 text-xs">{r.company}</span></span>
                      <span className="num text-2xs text-ink-4 shrink-0">{r.event_id}</span>
                    </div>
                    <div className="text-xs text-ink-3 truncate mt-0.5">{r.kind_label}</div>
                    <div className="flex flex-wrap gap-1 mt-1.5">
                      {status === "pending" && <LevelBadge level={r.level} />}
                      {r.findings.slice(0, 2).map((f) => <Badge key={f.code}>{f.label}</Badge>)}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>
          {current && <Detail key={current.id} id={current.id} status={status} onAction={doAction} onMove={go} />}
        </div>
      )}
    </>
  );
}

function Detail({ id, status, onAction, onMove }: {
  id: string; status: Status; onAction: (id: string, a: "approve" | "skip" | "reopen") => void; onMove: (d: number) => void;
}) {
  const { data: m, isLoading } = useApi<MessageDetail>(`/api/messages/${id}`, false);
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const save = useAction<{ subject: string; body: string }>("PUT");
  const toast = useToast();
  const nav = useNavigate();

  useEffect(() => { if (m) { setSubject(m.subject); setBody(m.body); } }, [m]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (editing || (e.target as HTMLElement).closest("input,textarea,select")) return;
      if (e.key === "j") onMove(1);
      if (e.key === "k") onMove(-1);
      if (status === "pending" && m) {
        if (e.key === "a" && m.level !== "block") onAction(id, "approve");
        if (e.key === "s") onAction(id, "skip");
        if (e.key === "e") setEditing(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [editing, m, id, status, onAction, onMove]);

  if (isLoading || !m) return <div className="card"><Loading /></div>;
  const p = m.person;

  return (
    <div className="space-y-3">
      <div className="card px-5 py-4 flex items-center gap-4">
        <Avatar name={p.name} size={40} />
        <div className="min-w-0 flex-1">
          <button onClick={() => nav(`/contacts/${encodeURIComponent(p.email)}`)} className="text-[15px] font-semibold hover:underline underline-offset-2">{p.name}</button>
          <div className="text-xs text-ink-3 mt-0.5">{p.company} · {p.title} · 참석 {p.attended}회</div>
        </div>
        <div className="flex items-center gap-5">
          <div><div className="text-2xs text-ink-3 mb-1">리드 점수 · {p.stage}</div><ScoreBar score={p.score} /></div>
          <Badge tone={p.consent ? "good" : "warn"}>{p.consent ? "수신 동의" : "수신 미동의"}</Badge>
        </div>
      </div>

      {status === "pending" && m.findings.length > 0 && (
        <div className="space-y-2">
          {m.findings.map((f) => <Callout key={f.code} tone={LEVEL[f.level].tone === "bad" ? "bad" : "warn"} title={f.label}>{f.detail}</Callout>)}
        </div>
      )}

      <div className="grid grid-cols-[1fr_260px] gap-3 items-start">
        <div>
          {editing ? (
            <div className="card p-4 space-y-3">
              <input className="input w-full font-semibold" value={subject} onChange={(e) => setSubject(e.target.value)} />
              <textarea className="input w-full h-[460px] py-3 leading-6 resize-none font-sans" value={body} onChange={(e) => setBody(e.target.value)} />
              <div className="flex justify-end gap-2">
                <button className="btn-ghost" onClick={() => { setEditing(false); setSubject(m.subject); setBody(m.body); }}>취소</button>
                <button className="btn-primary" onClick={() => save.mutate({ path: `/api/messages/${id}`, body: { subject, body } }, {
                  onSuccess: (r: any) => { setEditing(false); toast(r.issues.length ? `기준 위반 ${r.issues.length}건이 남아 있습니다` : "저장했습니다 · 기준 검사 통과", r.issues.length ? "bad" : "good"); },
                })}>저장하고 다시 검사</button>
              </div>
            </div>
          ) : (
            <MailPreview subject={m.subject} body={m.body} to={`${p.name} <${p.email}>`} date={fmtDate(m.scheduled_on, true)} name={p.name} title={p.title} />
          )}
        </div>

        <div className="space-y-3">
          <div className="card p-4">
            <div className="flex items-center gap-1.5 text-xs font-semibold mb-3"><Lightbulb size={14} className="text-brand" />이렇게 쓴 이유</div>
            {m.rationale.length === 0 ? <div className="text-xs text-ink-3">개인화 신호가 없어 감사와 자료 안내만 담았습니다.</div> : (
              <ul className="space-y-3">
                {m.rationale.map((r, i) => (
                  <li key={i} className="text-xs">
                    <div className="font-medium text-ink">{r.title}</div>
                    <div className="text-ink-3 mt-0.5 leading-4">{r.detail}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>
          {p.interests.length > 0 && (
            <div className="card p-4">
              <div className="text-xs font-semibold mb-2">관심 주제</div>
              <div className="flex flex-wrap gap-1">{p.interests.map((t) => <Badge key={t} tone="brand">{t}</Badge>)}</div>
            </div>
          )}
          {status === "pending" && !editing && (
            <div className="card p-3 space-y-2 sticky top-20">
              <button className="btn-primary w-full h-9" disabled={m.level === "block"} onClick={() => onAction(id, "approve")}>
                <Check size={15} />승인<span className="kbd ml-auto bg-white/15 border-white/20 text-white/80">A</span>
              </button>
              <div className="grid grid-cols-2 gap-2">
                <button className="btn-secondary" onClick={() => setEditing(true)}><PencilLine size={14} />수정</button>
                <button className="btn-secondary" onClick={() => onAction(id, "skip")}><X size={14} />제외</button>
              </div>
              {m.level === "block" && <div className="text-2xs text-bad px-1">기준 위반을 수정해야 승인할 수 있습니다.</div>}
            </div>
          )}
          {status === "approved" && <button className="btn-secondary w-full" onClick={() => onAction(id, "reopen")}>검토 대기로 되돌리기</button>}
          {status === "sent" && <div className="text-2xs text-ink-3 px-1">발송 기록 {m.sent_at?.replace("T", " ") ?? fmtDate(m.scheduled_on, true)}</div>}
        </div>
      </div>
    </div>
  );
}
