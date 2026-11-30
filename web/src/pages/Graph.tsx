/** 온톨로지 그래프: 인스턴스(ABox) — 연락처 · 계정과 이를 해석하는 통제 어휘, 스키마(TBox) — 개념과 관계. */
import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import clsx from "clsx";
import { forceCollide, forceLink, forceManyBody, forceRadial, forceSimulation, type SimulationNodeDatum } from "d3-force";
import { ArrowUpRight, Network } from "lucide-react";
import { useApi } from "../lib/api";
import { Badge, PageHeader } from "../components/ui";

// ── 타입 ──────────────────────────────────────────────────────────────
interface GNode { id: string; cls: string; label: string; props: Record<string, any> }
interface GEdge { s: string; rel: string; t: string }
interface GraphData {
  nodes: GNode[]; edges: GEdge[];
  classes: { name: string; label: string; desc: string }[];
  relations: { name: string; from: string; to: string; label: string; derived?: string }[];
  edge_labels: Record<string, string>; class_labels: Record<string, string>;
  stats: { leads: number }; reviewed: boolean;
}
type Pos = { x: number; y: number };
type SimNode = GNode & SimulationNodeDatum;

// ── 시각 규칙 ──────────────────────────────────────────────────────────
const TIER: Record<number, string> = { 1: "#FF6B5E", 2: "#F59E4B", 3: "#F2CC60", 4: "#D9C08A", 5: "#B5AA92" };
const MUTED = "#55635B";
const CLS_COLOR: Record<string, string> = {
  Product: "#7FB2FF", Topic: "#8FD3A8", BuyingStage: "#F1F3F2", BuyingRole: "#B79CF2", Industry: "#E2B868",
  Account: "#4FBF8A", Contact: "#C9D1CC", Event: "#9FB4C7", Question: "#C7B9A3", Article: "#A9C7B6",
};
const EDGE_COLOR: Record<string, string> = {
  worksFor: "rgba(201,209,204,0.22)", hasRole: "rgba(183,156,242,0.30)", inStage: "rgba(241,243,242,0.30)",
  interestedIn: "rgba(143,211,168,0.30)", inIndustry: "rgba(226,184,104,0.28)", lacks: "rgba(255,107,94,0.60)",
  addressedBy: "rgba(127,178,255,0.65)",
};
const INVERSE: Record<string, string> = {
  worksFor: "소속 연락처", hasRole: "이 역할의 연락처", inStage: "이 단계의 연락처", interestedIn: "관심 있는 연락처",
  inIndustry: "이 업종군의 계정", lacks: "이 역할이 빠진 계정", addressedBy: "연결된 관심 주제",
};
const RING: Record<string, number> = { Product: 0.15, Topic: 0.32, BuyingStage: 0.5, BuyingRole: 0.5, Industry: 0.5, Account: 0.74, Contact: 1 };
const VOCAB = new Set(["Topic", "BuyingStage", "BuyingRole", "Industry"]);

const contactColor = (n: GNode) => (n.props.lead ? TIER[n.props.tier] ?? TIER[5] : MUTED);
const nodeR = (n: GNode) => n.cls === "Product" ? 13 : VOCAB.has(n.cls) ? 10 : n.cls === "Account" ? 6.5 : n.props.lead ? 5.5 : 3.5;

// ── 조회 (미리 정한 질의) ───────────────────────────────────────────────
interface Preset { key: string; label: string; desc: string; sparql: string; pick: (g: GraphData, idx: Index) => Set<string> }
interface Index { byId: Map<string, GNode>; members: Map<string, string[]>; accountOf: Map<string, string> }

const COMMITTEE = new Set(["gap", "multi"]);   // 구매 위원회를 보는 조회에서만 '빠진 역할'을 그립니다
const contacts = (g: GraphData) => g.nodes.filter((n) => n.cls === "Contact");
const PRESETS: Preset[] = [
  { key: "leads", label: "리드", desc: "리드 기준(우선순위 P1~P5)을 충족한 연락처와 그 계정",
    sparql: "SELECT ?c ?a WHERE {\n  ?c a :Contact ; :leadTier ?tier ;\n     :worksFor ?a .\n} ORDER BY ?tier",
    pick: (g) => new Set(contacts(g).filter((n) => n.props.lead).map((n) => n.id)) },
  { key: "decide", label: "결정 단계", desc: "기간 · 예산 · 효과 같은 결정 단계 질문을 남긴 연락처",
    sparql: "SELECT ?c WHERE {\n  ?c :asked ?q .\n  ?q :indicates :결정 .\n}",
    pick: (g) => new Set(contacts(g).filter((n) => n.props.stage === "결정").map((n) => n.id)) },
  { key: "sales", label: "영업 질문", desc: "마케팅이 답하지 않고 영업 담당에게 넘긴 질문을 남긴 연락처",
    sparql: "SELECT ?c ?q WHERE {\n  ?c :asked ?q .\n  ?q :needsSales true .\n}",
    pick: (g) => new Set(contacts(g).filter((n) => n.props.sales_question).map((n) => n.id)) },
  { key: "gap", label: "위원회 공백", desc: "리드가 있는 계정 중 후원자 · 구매자 역할이 빠진 곳",
    sparql: "SELECT ?a ?role WHERE {\n  ?c :leadTier ?tier ; :worksFor ?a .\n  ?a :lacks ?role .\n}",
    pick: (g, idx) => {
      const out = new Set<string>();
      for (const n of contacts(g)) {
        const acc = idx.accountOf.get(n.id)!;
        if (n.props.lead && idx.byId.get(acc)!.props.missing_core?.length) out.add(n.id);
      }
      return out;
    } },
  { key: "multi", label: "여러 명이 온 계정", desc: "두 명 이상 참석한 계정 — 구매 위원회 구성을 볼 수 있음",
    sparql: "SELECT ?a (COUNT(?c) AS ?n) WHERE {\n  ?c :worksFor ?a .\n} GROUP BY ?a HAVING (?n >= 2)",
    pick: (_g, idx) => new Set([...idx.members.values()].filter((m) => m.length >= 2).flat()) },
  { key: "all", label: "전체 참석자", desc: "기준일까지 한 번 이상 참석한 모든 연락처",
    sparql: "SELECT ?c WHERE {\n  ?c a :Contact ; :attended ?e .\n}",
    pick: (g) => new Set(contacts(g).map((n) => n.id)) },
];

// ── 페이지 ─────────────────────────────────────────────────────────────
export default function Graph() {
  const { data } = useApi<GraphData>("/api/ontology/graph");
  const [mode, setMode] = useState<"abox" | "tbox">("abox");
  const [preset, setPreset] = useState("leads");
  const [selected, setSelected] = useState<string | null>(null);

  const idx = useMemo<Index | null>(() => {
    if (!data) return null;
    const byId = new Map(data.nodes.map((n) => [n.id, n]));
    const members = new Map<string, string[]>(), accountOf = new Map<string, string>();
    for (const e of data.edges) if (e.rel === "worksFor") {
      accountOf.set(e.s, e.t);
      members.set(e.t, [...(members.get(e.t) ?? []), e.s]);
    }
    return { byId, members, accountOf };
  }, [data]);

  const view = useMemo(() => {
    if (!data || !idx) return null;
    const p = PRESETS.find((x) => x.key === preset)!;
    const cs = p.pick(data, idx);
    const keep = new Set<string>(cs);
    cs.forEach((c) => keep.add(idx.accountOf.get(c)!));
    data.nodes.forEach((n) => { if (n.cls !== "Contact" && n.cls !== "Account") keep.add(n.id); });
    const nodes = data.nodes.filter((n) => keep.has(n.id));
    const edges = data.edges.filter((e) => keep.has(e.s) && keep.has(e.t) && (COMMITTEE.has(preset) || e.rel !== "lacks"));
    return { preset: p, nodes, edges, contacts: cs.size, accounts: nodes.filter((n) => n.cls === "Account").length };
  }, [data, idx, preset]);

  useEffect(() => { if (mode === "abox" && selected && view && !view.nodes.some((n) => n.id === selected)) setSelected(null); }, [view, selected, mode]);

  const stats = useMemo(() => {
    if (!data) return null;
    const literals = data.nodes.reduce((s, n) => s + 1 + Object.values(n.props).filter((v) => v !== null && v !== "" && !(Array.isArray(v) && !v.length)).length, 0);
    return { classes: data.classes.length, instances: data.nodes.length, triples: data.edges.length + literals };
  }, [data]);

  return (
    <div>
      <PageHeader eyebrow="인사이트" title="온톨로지 그래프"
        description="참석자 · 계정을 구매 역할 · 구매 단계 · 관심 주제 · 제품의 관계로 해석한 지식 그래프입니다. 리드 여부는 리드 기준이 정하고, 그래프는 왜 · 어떻게 접근할지의 근거를 보여 줍니다."
        actions={
          <div className="flex items-center gap-5">
            {stats && <div className="flex items-baseline gap-4 text-xs text-ink-3">
              <span><b className="num text-ink font-semibold">{stats.classes}</b> 개념</span>
              <span><b className="num text-ink font-semibold">{stats.instances}</b> 인스턴스</span>
              <span><b className="num text-ink font-semibold">{stats.triples.toLocaleString()}</b> 트리플</span>
            </div>}
            <div role="group" aria-label="보기" className="inline-flex p-0.5 rounded-lg bg-white border border-line">
              {(["abox", "tbox"] as const).map((m) => (
                <button key={m} onClick={() => { setMode(m); setSelected(null); }}
                  className={clsx("h-7 px-3 rounded-md text-xs font-medium transition-colors", mode === m ? "bg-night text-white" : "text-ink-2 hover:text-ink")}>
                  {m === "abox" ? "인스턴스" : "스키마"} <span className="ml-0.5 text-2xs opacity-60 tracking-wider">{m === "abox" ? "ABOX" : "TBOX"}</span>
                </button>
              ))}
            </div>
          </div>
        } />

      <div className="grid grid-cols-[minmax(0,1fr)_360px] gap-4 items-start">
        <section className="rounded-xl bg-night border border-night overflow-hidden shadow-card">
          {!data || !view || !idx ? <div className="h-[640px] flex items-center justify-center text-white/40 text-sm">그래프를 불러오는 중…</div>
            : mode === "abox"
              ? <>
                  <InstanceGraph nodes={view.nodes} edges={view.edges} committee={COMMITTEE.has(preset)} labels={data.edge_labels} selected={selected} onSelect={setSelected} />
                  <QueryBar preset={view.preset} active={preset} onPick={(k) => { setPreset(k); setSelected(null); }}
                    counts={`${view.contacts} 연락처 · ${view.accounts} 계정 · ${view.edges.length} 관계`} />
                </>
              : <SchemaGraph data={data} selected={selected} onSelect={setSelected} />}
        </section>

        <aside className="card sticky top-[72px] max-h-[calc(100vh-88px)] overflow-y-auto scroll-thin">
          {data && idx && (mode === "abox"
            ? selected && idx.byId.get(selected)
              ? <InstancePanel node={idx.byId.get(selected)!} data={data} idx={idx} onSelect={setSelected} />
              : <Legend reviewed={data.reviewed} />
            : <SchemaPanel data={data} selected={selected} onSelect={setSelected} />)}
        </aside>
      </div>
    </div>
  );
}

// ── 인스턴스 그래프 ─────────────────────────────────────────────────────
function useLayout(nodes: GNode[], edges: GEdge[]) {
  return useMemo(() => {
    const R = 150 + Math.sqrt(nodes.length) * 17;
    const sim: SimNode[] = nodes.map((n) => ({ ...n }));
    // 제품 · 어휘 노드는 고리 위 고정 위치에 둡니다 (연락처가 많아도 구조가 흐트러지지 않도록).
    const rings: [string[], number, number][] = [[["Product"], 0.15, -Math.PI / 2], [["Topic"], 0.32, -Math.PI / 2],
      [["BuyingStage", "BuyingRole", "Industry"], 0.5, -Math.PI / 2 + 0.2]];
    for (const [classes, f, start] of rings) {
      const ring = sim.filter((n) => classes.includes(n.cls))
        .sort((a, b) => classes.indexOf(a.cls) - classes.indexOf(b.cls) || a.label.localeCompare(b.label));
      ring.forEach((n, i) => { const a = start + (i / ring.length) * Math.PI * 2; n.fx = Math.cos(a) * f * R; n.fy = Math.sin(a) * f * R; });
    }
    const links = edges.map((e) => ({ source: e.s, target: e.t, rel: e.rel }));
    forceSimulation(sim)
      .force("link", forceLink<SimNode, any>(links).id((d) => d.id).distance(40)
        .strength((l: any) => l.rel === "worksFor" ? 0.5 : l.rel === "addressedBy" ? 0.3 : 0.015))
      .force("charge", forceManyBody().strength(-26))
      .force("radial", forceRadial<SimNode>((d) => (RING[d.cls] ?? 1) * R).strength(0.85))
      .force("collide", forceCollide<SimNode>((d) => nodeR(d) + (d.cls === "Contact" ? 3 : 10)))
      .stop().tick(320);
    const pos = new Map<string, Pos>(sim.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
    return { pos, R };
  }, [nodes, edges]);
}

function usePanZoom(initial: number) {
  const [t, setT] = useState({ k: 1, x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  useEffect(() => setT({ k: 1, x: 0, y: 0 }), [initial]);
  return {
    t, moved: () => drag.current?.moved ?? false,
    handlers: {
      onWheel: (e: React.WheelEvent<SVGSVGElement>) => {
        const rect = e.currentTarget.getBoundingClientRect();
        const vb = e.currentTarget.viewBox.baseVal;
        const mx = vb.x + ((e.clientX - rect.left) / rect.width) * vb.width, my = vb.y + ((e.clientY - rect.top) / rect.height) * vb.height;
        setT((p) => {
          const k = Math.min(4, Math.max(0.5, p.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
          return { k, x: mx - ((mx - p.x) * k) / p.k, y: my - ((my - p.y) * k) / p.k };
        });
      },
      onPointerDown: (e: RPointerEvent<SVGSVGElement>) => { drag.current = { x: e.clientX, y: e.clientY, moved: false }; },
      onPointerMove: (e: RPointerEvent<SVGSVGElement>) => {
        const d = drag.current; if (!d || e.buttons !== 1) return;
        const rect = e.currentTarget.getBoundingClientRect(), s = e.currentTarget.viewBox.baseVal.width / rect.width;
        const dx = (e.clientX - d.x) * s, dy = (e.clientY - d.y) * s;
        if (Math.abs(dx) + Math.abs(dy) > 2) d.moved = true;
        d.x = e.clientX; d.y = e.clientY;
        setT((p) => ({ ...p, x: p.x + dx, y: p.y + dy }));
      },
      onPointerUp: () => { setTimeout(() => { drag.current = null; }, 0); },
    },
  };
}

function Hex({ r, ...rest }: { r: number } & React.SVGProps<SVGPolygonElement>) {
  const pts = Array.from({ length: 6 }, (_, i) => { const a = Math.PI / 6 + (i * Math.PI) / 3; return `${(r * Math.cos(a)).toFixed(1)},${(r * Math.sin(a)).toFixed(1)}`; }).join(" ");
  return <polygon points={pts} {...rest} />;
}

function InstanceGraph({ nodes, edges, committee, labels, selected, onSelect }: {
  nodes: GNode[]; committee: boolean; edges: GEdge[]; labels: Record<string, string>; selected: string | null; onSelect: (id: string | null) => void;
}) {
  const { pos, R } = useLayout(nodes, edges);
  const [hover, setHover] = useState<string | null>(null);
  const pz = usePanZoom(nodes.length);
  const focus = hover ?? selected;
  const near = useMemo(() => {
    if (!focus) return null;
    const s = new Set([focus]);
    edges.forEach((e) => { if (e.s === focus) s.add(e.t); if (e.t === focus) s.add(e.s); });
    return s;
  }, [focus, edges]);
  const dense = nodes.length > 200;
  const half = R + 90;
  const order = ["Contact", "Account", "Industry", "BuyingRole", "BuyingStage", "Topic", "Product"];
  const sorted = [...nodes].sort((a, b) => order.indexOf(a.cls) - order.indexOf(b.cls));

  return (
    <div className="relative">
      <div className="absolute left-4 top-3 z-10 space-y-1 text-2xs text-white/55 pointer-events-none">
        <LegendRow color={CLS_COLOR.Product} label="제품" shape="ring" />
        <LegendRow color={CLS_COLOR.Topic} label="관심 주제 · " extra={<><span style={{ color: CLS_COLOR.BuyingStage }}>구매 단계</span> · <span style={{ color: CLS_COLOR.BuyingRole }}>구매 역할</span> · <span style={{ color: CLS_COLOR.Industry }}>업종군</span></>} shape="hex" />
        <LegendRow color={CLS_COLOR.Account} label={committee ? "계정 (점선: 핵심 역할 부족 · 빨간 점선이 빠진 역할)" : "계정"} shape="ring" />
        <div className="flex items-center gap-1.5">연락처 ·{[1, 2, 3, 4].map((t) => <span key={t} className="inline-flex items-center gap-1"><i className="w-2 h-2 rounded-full inline-block" style={{ background: TIER[t] }} />P{t}</span>)}
          <span className="inline-flex items-center gap-1"><i className="w-2 h-2 rounded-full inline-block" style={{ background: MUTED }} />리드 아님</span></div>
      </div>
      <div className="absolute right-4 top-3 z-10 text-2xs text-white/35 tracking-wide pointer-events-none">드래그 이동 · 스크롤 확대 · 노드 클릭</div>
      <svg viewBox={`${-half} ${-half * 0.78} ${half * 2} ${half * 1.56}`} className="w-full h-[640px] block select-none cursor-grab active:cursor-grabbing touch-none"
        {...pz.handlers} onClick={() => { if (!pz.moved()) onSelect(null); }}>
        <g transform={`translate(${pz.t.x} ${pz.t.y}) scale(${pz.t.k})`}>
          {[0.32, 0.5, 0.74, 1].map((f) => <circle key={f} r={f * R} fill="none" stroke="rgba(255,255,255,0.045)" strokeDasharray="2 5" />)}
          <g>
            {edges.map((e, i) => {
              const a = pos.get(e.s), b = pos.get(e.t); if (!a || !b) return null;
              const on = near ? e.s === focus || e.t === focus : false;
              const dim = near && !on;
              return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                stroke={on ? EDGE_COLOR[e.rel]?.replace(/[\d.]+\)$/, "0.95)") : EDGE_COLOR[e.rel] ?? "rgba(255,255,255,0.15)"}
                strokeWidth={on ? 1.4 : e.rel === "addressedBy" || e.rel === "lacks" ? 1.3 : 0.8} strokeDasharray={e.rel === "lacks" ? "3 3" : undefined}
                opacity={dim ? 0.12 : 1} />;
            })}
          </g>
          {focus && near && edges.filter((e) => e.s === focus || e.t === focus).slice(0, 24).map((e, i) => {
            const a = pos.get(e.s)!, b = pos.get(e.t)!;
            return <text key={i} x={(a.x + b.x) / 2} y={(a.y + b.y) / 2 - 3} textAnchor="middle" fontSize={8.5} fill="rgba(255,255,255,0.7)"
              style={{ paintOrder: "stroke", stroke: "#0E1612", strokeWidth: 3 }}>{labels[e.rel] ?? e.rel}</text>;
          })}
          {sorted.map((n) => {
            const p = pos.get(n.id)!; const r = nodeR(n);
            const dim = near && !near.has(n.id);
            const isSel = n.id === selected;
            const showLabel = isSel || n.id === hover || n.cls === "Product" || VOCAB.has(n.cls)
              || (n.cls === "Account" && (!dense || pz.t.k > 1.6)) || (n.cls === "Contact" && n.props.lead && (!dense || pz.t.k > 1.6))
              || (near?.has(n.id) && !dense);
            const color = n.cls === "Contact" ? contactColor(n) : CLS_COLOR[n.cls];
            return (
              <g key={n.id} transform={`translate(${p.x} ${p.y})`} opacity={dim ? 0.18 : 1} className="cursor-pointer"
                onPointerEnter={() => setHover(n.id)} onPointerLeave={() => setHover(null)}
                onClick={(e) => { e.stopPropagation(); if (!pz.moved()) onSelect(n.id); }}>
                {isSel && <circle r={r + 6} fill="none" stroke="white" strokeOpacity={0.7} strokeDasharray="3 3" />}
                {n.cls === "Product" ? <>
                  <circle r={r + 7} fill={color} opacity={0.12} />
                  <circle r={r} fill="#0E1612" stroke={color} strokeWidth={3} />
                  <circle r={4} fill={color} />
                </> : VOCAB.has(n.cls) ? <Hex r={r} fill="#0E1612" stroke={color} strokeWidth={1.4} />
                  : n.cls === "Account" ? <circle r={r} fill="#0E1612" stroke={color} strokeWidth={1.8} strokeDasharray={committee && n.props.missing_core?.length ? "2.5 2" : undefined} />
                  : <circle r={r} fill={color} stroke={n.props.lead ? "rgba(0,0,0,0.35)" : "none"} />}
                {showLabel && <text x={n.cls === "Product" ? 0 : r + 4} y={n.cls === "Product" ? r + 15 : 3.5}
                  textAnchor={n.cls === "Product" ? "middle" : "start"}
                  fontSize={n.cls === "Product" ? 12 : VOCAB.has(n.cls) ? 10.5 : n.cls === "Account" ? 10 : 9.5}
                  fontWeight={n.cls === "Product" || n.cls === "Account" ? 600 : 500}
                  fill={n.cls === "Contact" ? "rgba(255,255,255,0.72)" : n.cls === "Account" ? "rgba(255,255,255,0.88)" : color}
                  style={{ paintOrder: "stroke", stroke: "#0E1612", strokeWidth: 3 }}>{n.label}</text>}
              </g>
            );
          })}
        </g>
      </svg>
    </div>
  );
}

function LegendRow({ color, label, shape, extra }: { color: string; label: string; shape: "ring" | "hex"; extra?: ReactNode }) {
  return (
    <div className="flex items-center gap-1.5">
      <svg width="12" height="12" viewBox="-6 -6 12 12">{shape === "ring" ? <circle r={4.2} fill="none" stroke={color} strokeWidth={1.6} /> : <Hex r={5} fill="none" stroke={color} strokeWidth={1.2} />}</svg>
      <span style={{ color }}>{label}</span>{extra}
    </div>
  );
}

function QueryBar({ preset, active, onPick, counts }: { preset: Preset; active: string; onPick: (k: string) => void; counts: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] border-t border-white/[0.07]">
      <div className="px-5 py-4">
        <div className="text-2xs font-semibold tracking-[0.12em] text-white/35 mb-2.5">조회</div>
        <div className="flex flex-wrap gap-1.5">
          {PRESETS.map((p) => (
            <button key={p.key} onClick={() => onPick(p.key)}
              className={clsx("h-7 px-3 rounded-full text-xs border transition-colors",
                active === p.key ? "border-[#8FD3A8]/60 bg-[#8FD3A8]/10 text-[#BDE7CB]" : "border-white/10 text-white/60 hover:text-white hover:border-white/25")}>
              {p.label}
            </button>
          ))}
        </div>
        <div className="mt-3 text-xs text-white/55"><span className="num text-white/85 font-medium">{counts}</span> · {preset.desc}</div>
      </div>
      <pre className="px-5 py-4 border-l border-white/[0.07] text-[11.5px] leading-[18px] font-mono text-[#B9C8F5] whitespace-pre-wrap">{preset.sparql}</pre>
    </div>
  );
}

// ── 오른쪽 패널 ─────────────────────────────────────────────────────────
function Legend({ reviewed }: { reviewed: boolean }) {
  return (
    <div className="p-5 space-y-4 text-xs text-ink-2 leading-5">
      <div className="flex items-center gap-1.5 text-sm font-semibold text-ink"><Network size={15} className="text-brand" />그래프 읽는 법</div>
      <p>가운데부터 <b>제품 → 관심 주제 → 구매 단계 · 구매 역할 · 업종군 → 계정 → 연락처</b> 순서로 놓았습니다. 연락처가 어느 어휘에 붙어 있는지가 그 사람에 대한 해석입니다.</p>
      <ul className="space-y-1.5">
        <li><b>구매 단계</b>는 남긴 질문에서 추론합니다 (질문 → 구매 단계, 가장 앞선 단계).</li>
        <li><b>구매 역할</b>은 직무에서, <b>업종군</b>은 회사명에서 정합니다.</li>
        <li><b>위원회 공백 · 여러 명이 온 계정</b> 조회에서는 후원자 · 구매자 중 빠진 역할을 빨간 점선으로 보여 줍니다.</li>
      </ul>
      <div className="rounded-lg bg-canvas px-3 py-2.5 text-2xs text-ink-3 leading-4">
        온톨로지 추론은 설명과 접근 방식에만 쓰고 리드 점수에는 넣지 않습니다.{!reviewed && " 매핑은 검수 전 가설입니다 (정책 › 온톨로지)."}
      </div>
      <p className="text-ink-3">노드를 누르면 관계와 트리플을 볼 수 있습니다.</p>
    </div>
  );
}

const local = (n: GNode) => `:${n.label.replace(/[\s()·]/g, "")}`;
const lit = (v: unknown) => typeof v === "boolean" || typeof v === "number" ? String(v) : `"${String(v).replace(/"/g, '\\"')}"`;

function turtle(node: GNode, out: GEdge[], idx: Index): string {
  const lines = [`${local(node)} a :${node.cls}`, `:label ${lit(node.label)}`];
  const p = node.props;
  const fields: [string, unknown][] = node.cls === "Contact"
    ? [["email", p.email], ["title", p.title], ["audience", p.audience], ["consent", p.consent], ["leadTier", p.tier ? `P${p.tier}` : null], ["score", p.score]]
    : node.cls === "Account" ? [["industry", p.industry]] : [];
  fields.forEach(([k, v]) => { if (v !== null && v !== undefined && v !== "") lines.push(`:${k} ${lit(v)}`); });
  const byRel = new Map<string, string[]>();
  out.forEach((e) => byRel.set(e.rel, [...(byRel.get(e.rel) ?? []), local(idx.byId.get(e.t)!)]));
  byRel.forEach((ts, rel) => lines.push(`:${rel} ${ts.join(", ")}`));
  if (node.cls === "Contact") (p.events as string[]).forEach((ev) => lines.push(`:attended ${lit(ev)}`));
  return lines.map((l, i) => (i ? "    " : "") + l + (i === lines.length - 1 ? " ." : " ;")).join("\n");
}

function InstancePanel({ node, data, idx, onSelect }: { node: GNode; data: GraphData; idx: Index; onSelect: (id: string) => void }) {
  const out = data.edges.filter((e) => e.s === node.id);
  const inc = data.edges.filter((e) => e.t === node.id);
  const p = node.props;
  const color = node.cls === "Contact" ? contactColor(node) : CLS_COLOR[node.cls];
  const group = (es: GEdge[], key: "s" | "t") => {
    const m = new Map<string, GNode[]>();
    es.forEach((e) => m.set(e.rel, [...(m.get(e.rel) ?? []), idx.byId.get(e[key])!]));
    return [...m.entries()];
  };
  const triples = turtle(node, out, idx);
  return (
    <div className="p-5 space-y-4">
      <div>
        <div className="flex items-center gap-1.5 text-2xs font-mono" style={{ color: node.cls === "Contact" ? "#83878C" : undefined }}>
          <i className="w-2 h-2 rounded-full inline-block" style={{ background: color === "#F1F3F2" ? "#17181A" : color }} />
          <span className="text-ink-3">:{node.cls}</span><span className="text-ink-4">· {data.class_labels[node.cls]}</span>
        </div>
        <div className="mt-1 text-[19px] font-semibold tracking-[-0.02em] leading-7">{node.label}</div>
        {node.cls === "Contact" && <div className="text-xs text-ink-3">{p.company} · {p.title}</div>}
      </div>

      {node.cls === "Contact" && (
        <dl className="grid grid-cols-[72px_1fr] gap-x-3 gap-y-2 text-xs">
          <dt className="text-ink-3">리드</dt>
          <dd>{p.lead ? <Badge tone={p.tier <= 2 ? "bad" : "warn"}>{p.tier_label}</Badge> : <span className="text-ink-3">기준 미충족 · 점수 {p.score}</span>}</dd>
          <dt className="text-ink-3">참석</dt><dd className="leading-5">{(p.events as string[]).join(", ")}</dd>
          {(p.questions as string[]).length > 0 && <><dt className="text-ink-3">질문</dt>
            <dd className="leading-5 space-y-1">{(p.questions as string[]).map((q, i) => <div key={i}>“{q}”</div>)}</dd></>}
        </dl>
      )}
      {node.cls === "Account" && (p.missing_core?.length > 0) && (
        <div className="rounded-lg bg-warn-bg px-3 py-2.5 text-xs leading-5 text-warn">{p.action}</div>
      )}

      <div className="space-y-2.5">
        {group(out, "t").map(([rel, ns]) => <RelRow key={rel} label={data.edge_labels[rel] ?? rel} nodes={ns} onSelect={onSelect} />)}
        {group(inc, "s").map(([rel, ns]) => <RelRow key={`in-${rel}`} label={INVERSE[rel] ?? rel} nodes={ns} onSelect={onSelect} />)}
      </div>

      {node.cls === "Contact" && (
        <div className="rounded-lg bg-canvas px-3.5 py-3">
          <div className="text-2xs text-ink-3 mb-1">접근 방식</div>
          <div className="text-xs leading-5">{p.next_action}</div>
          <Link to={`/contacts/${encodeURIComponent(p.email)}`} className="mt-2 inline-flex items-center gap-0.5 text-xs font-medium text-brand hover:underline">
            연락처 상세<ArrowUpRight size={12} /></Link>
        </div>
      )}

      <div>
        <div className="text-2xs font-semibold tracking-[0.1em] text-ink-3 mb-1.5">TURTLE · {triples.split("\n").length} 트리플</div>
        <pre className="rounded-lg bg-night text-[#C9D6CF] text-[11px] leading-[17px] font-mono px-3.5 py-3 whitespace-pre-wrap break-all max-h-72 overflow-y-auto scroll-thin">{triples}</pre>
      </div>
    </div>
  );
}

function RelRow({ label, nodes, onSelect }: { label: string; nodes: GNode[]; onSelect: (id: string) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? nodes : nodes.slice(0, 10);
  return (
    <div className="grid grid-cols-[96px_1fr] gap-3 text-xs">
      <div className="text-ink-3 pt-0.5">{label}</div>
      <div className="flex flex-wrap gap-1">
        {shown.map((n) => (
          <button key={n.id} onClick={() => onSelect(n.id)}
            className="h-5 px-1.5 rounded border border-line bg-white hover:border-brand/40 hover:text-brand text-2xs max-w-[200px] truncate"
            title={n.label}>{n.label}</button>
        ))}
        {nodes.length > 10 && !all && <button onClick={() => setAll(true)} className="h-5 px-1.5 text-2xs text-ink-3 hover:text-ink">+{nodes.length - 10}</button>}
      </div>
    </div>
  );
}

// ── 스키마 그래프 ───────────────────────────────────────────────────────
const SCHEMA_POS: Record<string, Pos> = {
  Contact: { x: -150, y: 0 }, Account: { x: 150, y: -40 }, Industry: { x: 420, y: -60 },
  BuyingRole: { x: 0, y: -200 }, Event: { x: -400, y: -150 }, Question: { x: -330, y: 160 },
  BuyingStage: { x: -150, y: 260 }, Topic: { x: 60, y: 170 }, Product: { x: 340, y: 200 }, Article: { x: 130, y: 330 },
};

function SchemaGraph({ data, selected, onSelect }: { data: GraphData; selected: string | null; onSelect: (id: string | null) => void }) {
  const near = selected ? new Set([selected, ...data.relations.flatMap((r) => r.from === selected ? [r.to] : r.to === selected ? [r.from] : [])]) : null;
  const counts = new Map<string, number>();
  data.nodes.forEach((n) => counts.set(n.cls, (counts.get(n.cls) ?? 0) + 1));
  return (
    <svg viewBox="-530 -300 1060 660" className="w-full h-[760px] block" onClick={() => onSelect(null)}>
      <defs>
        <marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L8,4 L0,8 z" fill="rgba(255,255,255,0.45)" />
        </marker>
      </defs>
      {data.relations.map((r, i) => {
        const a = SCHEMA_POS[r.from], b = SCHEMA_POS[r.to]; if (!a || !b) return null;
        const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy);
        const bend = r.name === "lacks" ? -50 : r.name === "inStage" ? 40 : 18;
        const cx = mx - (dy / len) * bend, cy = my + (dx / len) * bend;
        const pad = 44, ex = b.x - (b.x - cx) / Math.hypot(b.x - cx, b.y - cy) * pad, ey = b.y - (b.y - cy) / Math.hypot(b.x - cx, b.y - cy) * pad;
        const sx = a.x + (cx - a.x) / Math.hypot(cx - a.x, cy - a.y) * pad, sy = a.y + (cy - a.y) / Math.hypot(cx - a.x, cy - a.y) * pad;
        const on = selected && (r.from === selected || r.to === selected);
        return (
          <g key={i} opacity={selected && !on ? 0.15 : 1}>
            <path d={`M${sx},${sy} Q${cx},${cy} ${ex},${ey}`} fill="none" stroke={on ? "rgba(143,211,168,0.9)" : "rgba(255,255,255,0.3)"}
              strokeWidth={1.2} strokeDasharray={r.derived ? "4 4" : undefined} markerEnd="url(#arr)" />
            <text x={(sx + 2 * cx + ex) / 4} y={(sy + 2 * cy + ey) / 4 - 4} textAnchor="middle" fontSize={11} fill={on ? "#BDE7CB" : "rgba(255,255,255,0.6)"}
              fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace" style={{ paintOrder: "stroke", stroke: "#0E1612", strokeWidth: 4 }}>:{r.name}</text>
          </g>
        );
      })}
      {data.classes.map((c) => {
        const p = SCHEMA_POS[c.name]; if (!p) return null;
        const color = CLS_COLOR[c.name] ?? "#C9D1CC";
        const n = counts.get(c.name);
        return (
          <g key={c.name} transform={`translate(${p.x} ${p.y})`} className="cursor-pointer" opacity={near && !near.has(c.name) ? 0.25 : 1}
            onClick={(e) => { e.stopPropagation(); onSelect(c.name); }}>
            <circle r={40} fill="#16211B" stroke={color} strokeWidth={selected === c.name ? 3 : 1.6} />
            <text y={-1} textAnchor="middle" fontSize={10.5} fontWeight={600} fill={color} fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace">:{c.name}</text>
            <text y={14} textAnchor="middle" fontSize={10} fill="rgba(255,255,255,0.55)">{c.label}{n ? ` ${n}` : ""}</text>
          </g>
        );
      })}
    </svg>
  );
}

function SchemaPanel({ data, selected, onSelect }: { data: GraphData; selected: string | null; onSelect: (id: string) => void }) {
  const c = data.classes.find((x) => x.name === selected);
  if (!c) return (
    <div className="p-5 space-y-3 text-xs text-ink-2 leading-5">
      <div className="flex items-center gap-1.5 text-sm font-semibold text-ink"><Network size={15} className="text-brand" />스키마 (TBox)</div>
      <p>개념 {data.classes.length}개와 관계 {data.relations.length}개입니다. 각 개념은 schema.org에 대응시켜 두어 규모가 커지면 그래프 저장소로 옮기기 쉽습니다.</p>
      <p>점선 화살표 <code className="font-mono">:inStage</code>는 저장하지 않고 <code className="font-mono">:asked ∘ :indicates</code>로 추론하는 관계입니다.</p>
      <div className="space-y-1">{data.classes.map((x) => (
        <button key={x.name} onClick={() => onSelect(x.name)} className="w-full flex items-baseline gap-2 text-left hover:text-brand">
          <span className="font-mono text-2xs w-[92px] shrink-0">:{x.name}</span><span className="text-ink-3 truncate">{x.desc}</span>
        </button>))}</div>
    </div>
  );
  const rels = data.relations.filter((r) => r.from === c.name || r.to === c.name);
  return (
    <div className="p-5 space-y-4">
      <div>
        <div className="text-2xs font-mono text-ink-3">owl:Class · {c.label}</div>
        <div className="mt-1 text-[19px] font-semibold font-mono tracking-[-0.02em]">:{c.name}</div>
        <div className="text-xs text-ink-2 mt-1 leading-5">{c.desc}</div>
      </div>
      <div className="space-y-1.5">
        {rels.map((r) => (
          <div key={r.name + r.from} className="text-xs flex items-center gap-1.5 flex-wrap">
            <button onClick={() => onSelect(r.from)} className={clsx("font-mono text-2xs", r.from === c.name ? "text-ink" : "text-brand hover:underline")}>:{r.from}</button>
            <span className="font-mono text-2xs text-ink-3">—:{r.name}→</span>
            <button onClick={() => onSelect(r.to)} className={clsx("font-mono text-2xs", r.to === c.name ? "text-ink" : "text-brand hover:underline")}>:{r.to}</button>
            <span className="text-ink-3">{r.label}{r.derived ? ` · 추론: ${r.derived}` : ""}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
