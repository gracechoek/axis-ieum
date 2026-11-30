import { useState, type ReactNode } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import clsx from "clsx";
import {
  BarChart3, BookOpenText, CalendarRange, Inbox, LayoutDashboard, Network, QrCode, Search, ShieldCheck, Target, Users,
} from "lucide-react";
import { useApi, useAsOf } from "../lib/api";

interface Meta { as_of_default: string; badges: { review: number; auto: number; leads: number } }

const NAV: { group: string; items: { to: string; label: string; icon: ReactNode; badge?: keyof Meta["badges"] }[] }[] = [
  { group: "운영", items: [
    { to: "/", label: "개요", icon: <LayoutDashboard size={16} /> },
    { to: "/programs", label: "행사 여정", icon: <CalendarRange size={16} /> },
    { to: "/onsite", label: "현장 운영", icon: <QrCode size={16} /> },
    { to: "/review", label: "검토함", icon: <Inbox size={16} />, badge: "review" },
    { to: "/leads", label: "리드", icon: <Target size={16} />, badge: "leads" },
  ] },
  { group: "데이터", items: [
    { to: "/contacts", label: "연락처 · 계정", icon: <Users size={16} /> },
    { to: "/content", label: "콘텐츠", icon: <BookOpenText size={16} /> },
  ] },
  { group: "인사이트", items: [
    { to: "/analytics", label: "분석", icon: <BarChart3 size={16} /> },
    { to: "/graph", label: "온톨로지 그래프", icon: <Network size={16} /> },
  ] },
  { group: "설정", items: [{ to: "/policies", label: "정책", icon: <ShieldCheck size={16} /> }] },
];

export default function Layout() {
  const { data: meta } = useApi<Meta>("/api/meta", false);
  const { asOf, setAsOf } = useAsOf();
  const [q, setQ] = useState("");
  const nav = useNavigate();

  return (
    <div className="min-h-screen flex">
      <aside className="w-[232px] shrink-0 bg-night text-[#C3CCC6] flex flex-col fixed inset-y-0 left-0 z-20">
        <div className="h-14 px-5 flex items-center gap-2.5 border-b border-white/[0.06]">
          <div className="w-7 h-7 rounded-lg bg-brand flex items-center justify-center">
            <svg width="16" height="16" viewBox="0 0 32 32"><path d="M8 16h15M17 9l7 7-7 7" stroke="white" strokeWidth="3.2" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </div>
          <div className="leading-tight">
            <div className="text-white text-[13.5px] font-semibold tracking-[-0.01em]">이음러닝</div>
            <div className="text-2xs text-white/40">Event Follow-up</div>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {NAV.map((g) => (
            <div key={g.group}>
              <div className="px-2.5 mb-1.5 text-2xs font-semibold tracking-[0.08em] text-white/30">{g.group}</div>
              <div className="space-y-0.5">
                {g.items.map((it) => {
                  const count = it.badge ? meta?.badges[it.badge] : undefined;
                  return (
                    <NavLink key={it.to} to={it.to} end={it.to === "/"}
                      className={({ isActive }) => clsx("flex items-center gap-2.5 h-8 px-2.5 rounded-md text-[13px] transition-colors",
                        isActive ? "bg-white/[0.09] text-white font-medium" : "hover:bg-white/[0.04] hover:text-white")}>
                      <span className="opacity-80">{it.icon}</span>
                      <span className="flex-1">{it.label}</span>
                      {!!count && <span className="num text-2xs font-semibold px-1.5 h-[18px] leading-[18px] rounded bg-white/10 text-white/80">{count}</span>}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
        <div className="px-5 py-4 border-t border-white/[0.06] text-2xs leading-4 text-white/35">
          2026년 3분기 · 행사 6건<br />가상 데이터 · 발송은 기록만 남김
        </div>
      </aside>

      <div className="flex-1 ml-[232px] min-w-0">
        <header className="h-14 sticky top-0 z-10 bg-canvas/85 backdrop-blur border-b border-line flex items-center gap-4 px-8">
          <form className="relative w-80" onSubmit={(e) => { e.preventDefault(); nav(`/contacts?q=${encodeURIComponent(q)}`); }}>
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-4" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="연락처 검색 · 이름, 회사, 이메일"
              className="input w-full pl-8 bg-white/70" />
          </form>
          <div className="flex-1" />
          <label className="flex items-center gap-2 text-xs text-ink-3">
            기준일
            <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value || (meta?.as_of_default ?? asOf))}
              className="input h-7 text-xs num w-[132px]" />
          </label>
        </header>
        <main className="px-8 py-7 max-w-[1360px]">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
