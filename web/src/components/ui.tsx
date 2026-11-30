import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import clsx from "clsx";
import { ArrowRight, CheckCircle2, Info, Loader2, TriangleAlert, XCircle } from "lucide-react";
import type { Level } from "../lib/api";

export function PageHeader({ title, description, actions, eyebrow }: {
  title: string; description?: ReactNode; actions?: ReactNode; eyebrow?: string;
}) {
  return (
    <div className="flex items-end justify-between gap-6 mb-6">
      <div className="min-w-0">
        {eyebrow && <div className="eyebrow mb-1.5">{eyebrow}</div>}
        <h1 className="text-[22px] leading-7 font-semibold tracking-[-0.02em]">{title}</h1>
        {description && <p className="mt-1.5 text-sm text-ink-2 max-w-3xl">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}

export function Card({ title, description, actions, children, className, pad = true }: {
  title?: ReactNode; description?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean;
}) {
  return (
    <section className={clsx("card", className)}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-4 px-5 pt-4 pb-3">
          <div className="min-w-0">
            {title && <h2 className="text-[13.5px] font-semibold tracking-[-0.01em]">{title}</h2>}
            {description && <p className="text-xs text-ink-3 mt-0.5">{description}</p>}
          </div>
          {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </header>
      )}
      <div className={clsx(pad && "px-5 pb-5", !title && !actions && pad && "pt-5")}>{children}</div>
    </section>
  );
}

/** 지표 타일. 비교 기준은 '도입 전'이 아니라 운영 목표입니다(target). met이 false면 목표 미달로 표시합니다. */
export function Metric({ label, value, unit, target, met, hint, emphasis }: {
  label: string; value: ReactNode; unit?: string; target?: ReactNode; met?: boolean; hint?: ReactNode; emphasis?: boolean;
}) {
  return (
    <div className={clsx("card px-5 py-4", emphasis && "bg-night border-night text-white")}>
      <div className={clsx("text-xs font-medium", emphasis ? "text-white/60" : "text-ink-3")}>{label}</div>
      <div className="mt-2 flex items-baseline gap-1">
        <span className="num text-[28px] leading-8 font-semibold tracking-[-0.03em]">{value}</span>
        {unit && <span className={clsx("text-sm", emphasis ? "text-white/60" : "text-ink-3")}>{unit}</span>}
      </div>
      {(target !== undefined || hint) && (
        <div className={clsx("mt-2 flex items-center gap-1.5 text-xs", emphasis ? "text-white/60" : "text-ink-3")}>
          {target !== undefined && (
            <span className={clsx("inline-flex items-center gap-1 font-medium",
              met === undefined ? "" : met ? (emphasis ? "text-[#8FD3A8]" : "text-good") : (emphasis ? "text-[#F2B880]" : "text-warn"))}>
              {met !== undefined && (met ? <CheckCircle2 size={12} /> : <TriangleAlert size={12} />)}
              목표 <span className="num">{target}</span>
            </span>
          )}
          {target !== undefined && hint && <span className="mx-0.5">·</span>}
          {hint}
        </div>
      )}
    </div>
  );
}

/** 지표 묶음 제목. 집계 범위를 항상 같이 적습니다 (예: 3분기 누적 · 기준일 9.30). */
export function MetricGroup({ title, scope, children, cols }: { title: string; scope?: string; children: ReactNode; cols: number }) {
  return (
    <div className="min-w-0 flex flex-col">
      <div className="flex items-baseline gap-2 mb-2 px-0.5">
        <span className="text-xs font-semibold text-ink-2">{title}</span>
        {scope && <span className="text-2xs text-ink-3">{scope}</span>}
      </div>
      <div className="grid gap-3 flex-1" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>{children}</div>
    </div>
  );
}

/** 목표가 있는 지표: 큰 숫자는 현재 실적, 목표는 막대 위 눈금과 상태 문장으로 따로 보여 줍니다. */
export function TargetMetric({ eyebrow, label, definition, value, progress, target, targetLabel, gapText, detail }: {
  eyebrow?: string; label: string; definition: string; value: string;
  progress: number; target: number; targetLabel: string; gapText: string; detail: ReactNode;
}) {
  const met = progress >= target;
  return (
    <div className="card px-5 py-4" title={definition}>
      {eyebrow && <div className="eyebrow mb-1">{eyebrow}</div>}
      <div className="text-xs font-medium text-ink-2 flex items-center gap-1 min-w-0">
        <span className="truncate">{label}</span><Info size={12} className="text-ink-4 shrink-0" />
      </div>
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="num text-[28px] leading-8 font-semibold tracking-[-0.03em]">{value}</span>
        <Badge tone={met ? "good" : "warn"}>{met ? "목표 달성" : "목표 미달"}</Badge>
      </div>
      <div className="relative mt-3 mb-1">
        <div className="h-1.5 rounded-full bg-[#EDECE8] overflow-hidden">
          <div className={clsx("h-full rounded-full", met ? "bg-good" : "bg-warn")} style={{ width: `${Math.min(100, progress)}%` }} />
        </div>
        <div className="absolute -top-1 -bottom-1 w-[2px] rounded bg-ink" style={{ left: `calc(${Math.min(100, target)}% - 1px)` }} />
      </div>
      <div className="flex items-baseline justify-between gap-2 text-2xs">
        <span className="text-ink-3 truncate">{detail}</span>
        <span className="text-ink-2 shrink-0">목표 <b className="num font-semibold">{targetLabel}</b></span>
      </div>
      <div className={clsx("mt-2 text-xs font-medium", met ? "text-good" : "text-warn")}>{gapText}</div>
    </div>
  );
}

const TONES = {
  neutral: "bg-canvas text-ink-2 ring-line",
  brand: "bg-brand-50 text-brand ring-brand-100",
  good: "bg-good-bg text-good ring-good/15",
  warn: "bg-warn-bg text-warn ring-warn/15",
  bad: "bg-bad-bg text-bad ring-bad/15",
  info: "bg-info-bg text-info ring-info/15",
  dark: "bg-night text-white ring-night",
} as const;
export type Tone = keyof typeof TONES;

export function Badge({ children, tone = "neutral", className, dot }: {
  children: ReactNode; tone?: Tone; className?: string; dot?: boolean;
}) {
  return (
    <span className={clsx("inline-flex items-center gap-1 h-5 px-1.5 rounded-md text-2xs font-semibold ring-1 ring-inset whitespace-nowrap",
      TONES[tone], className)}>
      {dot && <span className="w-1.5 h-1.5 rounded-full bg-current opacity-80" />}
      {children}
    </span>
  );
}

export const LEVEL: Record<Level, { label: string; tone: Tone }> = {
  auto: { label: "자동 승인", tone: "good" },
  review: { label: "검토 필요", tone: "warn" },
  block: { label: "수정 필요", tone: "bad" },
};
export function LevelBadge({ level }: { level: Level }) {
  return <Badge tone={LEVEL[level].tone} dot>{LEVEL[level].label}</Badge>;
}

export function Segmented<T extends string>({ value, onChange, options }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string; count?: number }[];
}) {
  return (
    <div className="inline-flex p-0.5 rounded-lg bg-[#EFEEEA] border border-line">
      {options.map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={clsx("h-7 px-3 rounded-md text-xs font-medium transition-all inline-flex items-center gap-1.5",
            value === o.value ? "bg-white text-ink shadow-card" : "text-ink-3 hover:text-ink")}>
          {o.label}
          {o.count !== undefined && <span className={clsx("num", value === o.value ? "text-ink-3" : "text-ink-4")}>{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Empty({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6">
      <div className="w-10 h-10 rounded-full bg-canvas border border-line flex items-center justify-center text-ink-3 mb-3">
        {icon ?? <CheckCircle2 size={18} />}
      </div>
      <div className="font-semibold text-sm">{title}</div>
      {children && <div className="text-xs text-ink-3 mt-1 max-w-sm">{children}</div>}
    </div>
  );
}

export function Loading({ label = "불러오는 중" }: { label?: string }) {
  return <div className="flex items-center gap-2 text-ink-3 text-sm py-16 justify-center"><Loader2 size={16} className="animate-spin" />{label}</div>;
}

export function ErrorNote({ error }: { error: unknown }) {
  return <div className="card px-5 py-4 text-bad text-sm flex items-center gap-2"><XCircle size={16} />{String((error as Error)?.message ?? error)}</div>;
}

export function Callout({ tone = "info", title, children }: { tone?: "info" | "warn" | "bad" | "good"; title?: ReactNode; children: ReactNode }) {
  const Icon = tone === "good" ? CheckCircle2 : tone === "info" ? Info : TriangleAlert;
  return (
    <div className={clsx("rounded-lg px-3.5 py-3 text-xs leading-5 flex gap-2.5",
      { info: "bg-info-bg text-info", warn: "bg-warn-bg text-warn", bad: "bg-bad-bg text-bad", good: "bg-good-bg text-good" }[tone])}>
      <Icon size={15} className="shrink-0 mt-[1px]" />
      <div className="min-w-0">{title && <div className="font-semibold mb-0.5">{title}</div>}<div className="opacity-90">{children}</div></div>
    </div>
  );
}

export function ScoreBar({ score, compact }: { score: number; compact?: boolean }) {
  const tone = score >= 55 ? "bg-brand" : score >= 35 ? "bg-[#6C9A7E]" : "bg-ink-4";
  return (
    <div className="flex items-center gap-2">
      <span className={clsx("num font-semibold", compact ? "text-xs w-6" : "text-sm w-7")}>{score}</span>
      <div className={clsx("rounded-full bg-[#EDECE8] overflow-hidden", compact ? "w-14 h-1" : "w-20 h-1.5")}>
        <div className={clsx("h-full rounded-full", tone)} style={{ width: `${Math.min(100, score)}%` }} />
      </div>
    </div>
  );
}

/** 고객 우선순위 P1~P5 (현장·메일 요청 > 설문 연락 희망 > 도입 긍정 > 구체적 질문 > 재참석·의사결정자). */
export function TierBadge({ tier, label }: { tier: number | null | undefined; label?: string | null }) {
  if (!tier) return <span className="text-2xs text-ink-4">-</span>;
  const tone = tier === 1 ? "bg-night text-white ring-night" : tier === 2 ? "bg-[#2B3A33] text-white ring-[#2B3A33]"
    : tier === 3 ? "bg-brand-50 text-brand ring-brand-100" : "bg-canvas text-ink-2 ring-line";
  return <span className={clsx("inline-flex items-center gap-1 h-5 px-1.5 rounded-md text-2xs font-semibold ring-1 ring-inset whitespace-nowrap", tone)}>
    P{tier}{label && <span className="font-medium opacity-80">{label}</span>}</span>;
}

export function Avatar({ name, size = 32 }: { name: string; size?: number }) {
  return (
    <div className="rounded-full bg-brand-50 text-brand font-semibold flex items-center justify-center shrink-0 ring-1 ring-brand-100"
      style={{ width: size, height: size, fontSize: size * 0.38 }}>{name.slice(0, 1)}</div>
  );
}

export function LinkArrow({ children, onClick }: { children: ReactNode; onClick?: () => void }) {
  return (
    <button onClick={onClick} className="inline-flex items-center gap-1 text-xs font-medium text-brand hover:text-brand-600">
      {children}<ArrowRight size={13} />
    </button>
  );
}

// ── 토스트 ────────────────────────────────────────────────────────────
const ToastCtx = createContext<(msg: string, tone?: "good" | "bad") => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; msg: string; tone: "good" | "bad" }[]>([]);
  const push = useCallback((msg: string, tone: "good" | "bad" = "good") => {
    const id = Date.now() + Math.random();
    setItems((xs) => [...xs, { id, msg, tone }]);
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 3200);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className="bg-night text-white text-sm rounded-lg shadow-pop px-4 py-2.5 flex items-center gap-2 min-w-[260px]">
            {t.tone === "good" ? <CheckCircle2 size={15} className="text-[#7FCB9B]" /> : <XCircle size={15} className="text-[#F29C93]" />}
            {t.msg}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export function fmtDate(iso: string | null | undefined, withYear = false) {
  if (!iso) return "-";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return withYear ? `${y}.${m}.${d}` : `${m}.${d}`;
}
export const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);
