/** 손으로 그린 차트. 색은 dataviz 검증기를 통과한 값만 씁니다 (#0F7A4A · #2A6FDB · #C2417A). */
import { useState } from "react";

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="flex items-center gap-4 text-xs text-ink-2">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-[3px]" style={{ background: i.color }} />{i.label}
        </span>
      ))}
    </div>
  );
}

export const MIX_COLORS = { explicit: "#0F7A4A", inferred: "#2A6FDB", generic: "#C2417A" } as const;
export const MIX_LABELS = { explicit: "본인 신호", inferred: "직함 추정", generic: "일반 안내" } as const;

/** 행사별 발송 메일 구성 (본인 신호 / 직함 추정 / 일반 안내). 막대 길이는 발송 수. */
export function EventMix({ rows }: { rows: { label: string; sub: string; mix: Record<keyof typeof MIX_COLORS, number> }[] }) {
  const [hover, setHover] = useState<string | null>(null);
  const max = Math.max(...rows.map((r) => r.mix.explicit + r.mix.inferred + r.mix.generic), 1);
  return (
    <div className="space-y-3">
      {rows.map((r) => {
        const total = r.mix.explicit + r.mix.inferred + r.mix.generic;
        return (
          <div key={r.label} className="grid grid-cols-[150px_1fr_80px] gap-3 items-center relative"
            onMouseEnter={() => setHover(r.label)} onMouseLeave={() => setHover(null)}>
            <div className="min-w-0"><div className="text-xs font-medium truncate">{r.label}</div><div className="text-2xs text-ink-3 truncate">{r.sub}</div></div>
            <div className="h-3 flex gap-[2px]" style={{ width: `${Math.max(2, (total / max) * 100)}%` }}>
              {(Object.keys(MIX_COLORS) as (keyof typeof MIX_COLORS)[]).filter((k) => r.mix[k] > 0).map((k, i, arr) => (
                <div key={k} style={{ width: `${(r.mix[k] / total) * 100}%`, background: MIX_COLORS[k] }}
                  className={`${i === 0 ? "rounded-l-[4px]" : ""} ${i === arr.length - 1 ? "rounded-r-[4px]" : ""}`} />
              ))}
            </div>
            <div className="text-right num text-xs"><b>{total ? Math.round((r.mix.explicit / total) * 100) : 0}%</b><span className="text-ink-3"> · {total}통</span></div>
            {hover === r.label && (
              <div className="absolute left-[162px] -top-9 bg-night text-white text-2xs rounded-md px-2.5 py-1.5 whitespace-nowrap shadow-pop z-10">
                {(Object.keys(MIX_COLORS) as (keyof typeof MIX_COLORS)[]).map((k) => `${MIX_LABELS[k]} ${r.mix[k]}`).join(" · ")}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** 생애주기: 첫 단계(참석자) 대비 너비와 비율.
 *  영업 전달에는 MQL이 아닌 명시적 요청자도 들어가므로, 앞 단계 대비 전환율은 쓰지 않습니다. */
export function Funnel({ stages }: { stages: { label: string; count: number }[] }) {
  const top = stages[0]?.count || 1;
  return (
    <div className="space-y-2.5">
      {stages.map((s, i) => {
        return (
          <div key={s.label} className="grid grid-cols-[150px_1fr_64px] items-center gap-3">
            <div className="text-xs text-ink-2 truncate">{s.label}</div>
            <div className="h-7 rounded-md bg-[#F1F0EC] relative overflow-hidden">
              <div className="h-full rounded-md" style={{ width: `${Math.max(1.5, (s.count / top) * 100)}%`, background: i === 0 ? "#B9CDBF" : i < 3 ? "#5E8F71" : "#1D5F3A" }} />
              <span className="absolute inset-y-0 left-2.5 flex items-center num text-xs font-semibold" style={{ color: s.count / top > 0.12 ? "#fff" : "#17181A", left: s.count / top > 0.12 ? 10 : `calc(${(s.count / top) * 100}% + 8px)` }}>{s.count}</span>
            </div>
            <div className="text-right num text-2xs text-ink-3">{i > 0 ? `${((s.count / top) * 100).toFixed(1)}%` : "기준"}</div>
          </div>
        );
      })}
    </div>
  );
}

/** 한 줄 구성 막대 (명시 신호 / 추정 / 일반). */
export function StackBar({ parts }: { parts: { label: string; value: number; color: string }[] }) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 rounded-full overflow-hidden gap-[2px] bg-white">
        {parts.filter((p) => p.value > 0).map((p) => <div key={p.label} style={{ width: `${(p.value / total) * 100}%`, background: p.color }} />)}
      </div>
      <div className="flex gap-5 mt-3">
        {parts.map((p) => (
          <div key={p.label} className="text-xs">
            <div className="flex items-center gap-1.5 text-ink-3"><span className="w-2 h-2 rounded-[2px]" style={{ background: p.color }} />{p.label}</div>
            <div className="num font-semibold text-ink mt-0.5">{p.value}<span className="text-ink-3 font-normal ml-1">{Math.round((p.value / total) * 100)}%</span></div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** 두 비율 비교 막대 (청중 비중 vs 글 비중). */
export function ShareCompare({ rows }: { rows: { label: string; a: number; b: number; aRaw: number; bRaw: number }[] }) {
  const max = Math.max(...rows.flatMap((r) => [r.a, r.b]), 1);
  return (
    <div className="space-y-3">
      {rows.map((r) => {
        const gap = r.a - r.b;
        return (
          <div key={r.label} className="grid grid-cols-[96px_1fr_64px] gap-3 items-center">
            <div className="text-xs text-ink-2">{r.label}</div>
            <div className="space-y-1">
              <div className="flex items-center gap-2"><div className="h-2 rounded-r-[3px] bg-[#2A6FDB]" style={{ width: `${(r.a / max) * 100}%` }} /><span className="num text-2xs text-ink-3">{r.a}% · {r.aRaw}명</span></div>
              <div className="flex items-center gap-2"><div className="h-2 rounded-r-[3px] bg-[#C2417A]" style={{ width: `${Math.max(0.5, (r.b / max) * 100)}%` }} /><span className="num text-2xs text-ink-3">{r.b}% · {r.bRaw}편</span></div>
            </div>
            <div className={`text-right num text-xs font-semibold ${gap > 10 ? "text-bad" : gap < -5 ? "text-info" : "text-ink-3"}`}>{gap > 0 ? "+" : ""}{gap.toFixed(1)}p</div>
          </div>
        );
      })}
    </div>
  );
}
