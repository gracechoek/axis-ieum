import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import clsx from "clsx";
import { ArrowLeft, Camera, CameraOff, CheckCircle2, RotateCcw, StickyNote } from "lucide-react";
import { useAsOf } from "../lib/api";

interface Result {
  first_check_in: boolean;
  registration: { token: string; name: string; company: string; title: string | null; email: string; checked_in_at: string; question: string | null };
  role_label: string; prior_events: string[]; interests: string[];
  notes: { note: string; staff: string; follow_up: boolean; created_at: string }[];
}

/** 입구 체크인 (직원용 태블릿 화면). 스캔 한 번으로 출석이 기록되고, 필요하면 같은 화면에서 메모를 남깁니다. */
export default function CheckIn() {
  const { eventId = "" } = useParams();
  const nav = useNavigate();
  const { asOf } = useAsOf();
  const [code, setCode] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [camera, setCamera] = useState(false);
  const [counts, setCounts] = useState<{ registered: number; checked_in: number; name: string } | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const supported = typeof window !== "undefined" && "BarcodeDetector" in window;

  const loadCounts = useCallback(() => fetch("/api/onsite").then((r) => r.json())
    .then((xs) => setCounts(xs.find((x: any) => x.id === eventId) ?? null)), [eventId]);
  useEffect(() => { loadCounts(); }, [loadCounts]);

  const submit = useCallback(async (value: string) => {
    if (!value.trim()) return;
    setError(null);
    const res = await fetch(`/api/checkin/${eventId}?as_of=${asOf}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: value }) });
    if (!res.ok) { setError((await res.json()).detail ?? "확인하지 못했습니다"); setResult(null); return; }
    setResult(await res.json()); setCode(""); loadCounts();
  }, [eventId, asOf, loadCounts]);

  // 카메라 스캔 (BarcodeDetector를 지원하는 브라우저). 지원하지 않으면 입장 코드 입력만 씁니다.
  useEffect(() => {
    if (!camera || !supported) return;
    let stream: MediaStream | null = null, stop = false;
    const detector = new (window as any).BarcodeDetector({ formats: ["qr_code"] });
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then(async (s) => {
      stream = s;
      if (videoRef.current) { videoRef.current.srcObject = s; await videoRef.current.play(); }
      const tick = async () => {
        if (stop || !videoRef.current) return;
        const found = await detector.detect(videoRef.current).catch(() => []);
        if (found[0]?.rawValue) { await submit(found[0].rawValue); setTimeout(tick, 1800); } else requestAnimationFrame(tick);
      };
      tick();
    }).catch(() => { setError("카메라를 쓸 수 없습니다. 입장 코드를 입력해 주세요."); setCamera(false); });
    return () => { stop = true; stream?.getTracks().forEach((t) => t.stop()); };
  }, [camera, supported, submit]);

  return (
    <div className="min-h-screen bg-night text-white flex flex-col">
      <header className="h-14 px-6 flex items-center justify-between border-b border-white/10">
        <button onClick={() => nav("/onsite")} className="inline-flex items-center gap-1.5 text-sm text-white/60 hover:text-white"><ArrowLeft size={15} />현장 운영</button>
        <div className="text-sm font-medium">{counts?.name ?? eventId} · 입구 체크인</div>
        <div className="num text-sm text-white/60">{counts ? `${counts.checked_in} / ${counts.registered}명 입장` : ""}</div>
      </header>

      <div className="flex-1 grid grid-cols-[1fr_1.1fr] gap-6 p-6 max-w-[1200px] w-full mx-auto">
        <div className="rounded-2xl bg-night-2 border border-white/10 p-6 flex flex-col">
          <div className="text-sm font-semibold mb-4">QR 스캔</div>
          <div className="flex-1 rounded-xl bg-black/40 border border-white/10 overflow-hidden flex items-center justify-center relative min-h-[300px]">
            {camera ? <video ref={videoRef} className="w-full h-full object-cover" muted playsInline /> : (
              <div className="text-center text-white/50 text-sm px-6">
                <Camera size={28} className="mx-auto mb-3 opacity-60" />
                {supported ? "카메라를 켜고 참가자의 QR을 비춰 주세요" : "이 브라우저는 카메라 스캔을 지원하지 않습니다. 아래에 입장 코드를 입력하세요"}
              </div>
            )}
            {camera && <div className="absolute inset-10 border-2 border-white/60 rounded-xl pointer-events-none" />}
          </div>
          {supported && (
            <button onClick={() => setCamera((c) => !c)} className="mt-4 h-10 rounded-lg bg-white/10 hover:bg-white/15 text-sm inline-flex items-center justify-center gap-2">
              {camera ? <><CameraOff size={15} />카메라 끄기</> : <><Camera size={15} />카메라 켜기</>}
            </button>
          )}
          <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); submit(code); }}>
            <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="입장 코드 6자리"
              className="flex-1 h-11 px-4 rounded-lg bg-white/[0.06] border border-white/15 text-[17px] tracking-[0.2em] num placeholder:tracking-normal placeholder:text-white/30 focus:outline-none focus:border-white/40" maxLength={40} />
            <button className="h-11 px-5 rounded-lg bg-brand hover:bg-brand-600 font-medium">확인</button>
          </form>
          {error && <div className="mt-3 text-sm text-[#F29C93]">{error}</div>}
        </div>

        <div className="rounded-2xl bg-white text-ink p-6">
          {!result ? (
            <div className="h-full flex flex-col items-center justify-center text-center text-ink-3">
              <CheckCircle2 size={30} className="mb-3 opacity-40" />
              <div className="text-sm">스캔하면 참가자 정보가 여기에 나타납니다</div>
            </div>
          ) : <Attendee key={result.registration.token + result.notes.length} result={result} eventId={eventId} onReset={() => setResult(null)} />}
        </div>
      </div>
    </div>
  );
}

function Attendee({ result, eventId, onReset }: { result: Result; eventId: string; onReset: () => void }) {
  const r = result.registration;
  const { asOf } = useAsOf();
  const [note, setNote] = useState("");
  const [followUp, setFollowUp] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);

  const save = async () => {
    const res = await fetch(`/api/notes/${eventId}?as_of=${asOf}`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: r.email, note, follow_up: followUp }) });
    const body = await res.json();
    setSaved(body.handed_off ? "메모를 남기고 영업 담당에게 바로 전달했습니다 (기한 7일)" : "메모를 남겼습니다");
    setNote(""); setFollowUp(false);
  };

  return (
    <div className="flex flex-col h-full">
      <div className={clsx("rounded-xl px-4 py-3 flex items-center gap-2 text-sm font-medium",
        result.first_check_in ? "bg-good-bg text-good" : "bg-warn-bg text-warn")}>
        <CheckCircle2 size={16} />{result.first_check_in ? "입장 확인" : "이미 입장한 참가자입니다"}
        <span className="ml-auto num text-xs font-normal opacity-80">{r.checked_in_at?.slice(11, 16)}</span>
      </div>
      <div className="mt-5">
        <div className="text-[24px] font-semibold tracking-[-0.02em]">{r.name}</div>
        <div className="text-sm text-ink-2 mt-0.5">{r.company}{r.title ? ` · ${r.title}` : ""} · {result.role_label}</div>
      </div>
      <dl className="mt-4 space-y-2 text-sm">
        <div className="flex gap-3"><dt className="w-20 text-ink-3 shrink-0">이전 참석</dt><dd>{result.prior_events.length ? result.prior_events.join(", ") : "처음 오셨습니다"}</dd></div>
        {result.interests.length > 0 && <div className="flex gap-3"><dt className="w-20 text-ink-3 shrink-0">관심 주제</dt><dd>{result.interests.join(", ")}</dd></div>}
        {r.question && <div className="flex gap-3"><dt className="w-20 text-ink-3 shrink-0">사전 질문</dt><dd>{r.question}</dd></div>}
      </dl>

      <div className="mt-6 pt-5 border-t border-line flex-1 flex flex-col">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-2 mb-2"><StickyNote size={13} />메모 (선택)</div>
        <textarea value={note} onChange={(e) => { setNote(e.target.value); setSaved(null); }} placeholder="대화 내용을 짧게 남기면 연락처 이력과 영업 담당에게 그대로 전달됩니다"
          className="input w-full h-24 py-2.5 resize-none" />
        <label className="mt-3 flex items-center gap-2 text-sm cursor-pointer select-none">
          <input type="checkbox" checked={followUp} onChange={(e) => setFollowUp(e.target.checked)} className="w-4 h-4 accent-[#1D5F3A]" />
          후속 연락을 약속했습니다 <span className="text-2xs text-ink-3">· 영업 담당에게 바로 전달</span>
        </label>
        {result.notes.length > 0 && (
          <div className="mt-4 space-y-1.5">
            {result.notes.slice(0, 2).map((n, i) => <div key={i} className="text-xs text-ink-2 bg-canvas rounded-md px-3 py-2"><span className="text-ink-3">{n.staff} · {n.created_at.slice(5, 10).replace("-", ".")}</span> {n.note}</div>)}
          </div>
        )}
        {saved && <div className="mt-3 text-sm text-good">{saved}</div>}
        <div className="mt-auto pt-5 flex gap-2">
          <button onClick={onReset} className="btn-secondary h-10 flex-1"><RotateCcw size={14} />다음 참가자</button>
          <button onClick={save} disabled={!note.trim()} className="btn-primary h-10 flex-1">메모 저장</button>
        </div>
      </div>
    </div>
  );
}
