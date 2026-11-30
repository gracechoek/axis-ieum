import { Fragment, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Building2, ChevronRight } from "lucide-react";
import { useApi, type Account, type PersonBrief } from "../lib/api";
import { Avatar, Badge, Card, Empty, ErrorNote, Loading, PageHeader, ScoreBar, Segmented, TierBadge, type Tone } from "../components/ui";
import { CommitteeChips, STAGE_TONE as BUY_STAGE_TONE } from "../components/Insight";

export const STAGE_TONE: Record<string, Tone> = { MQL: "brand", 관여: "info", 참석자: "neutral" };
type Tab = "contacts" | "accounts";
type Seg = "all" | "qualified" | "repeat" | "no_consent";

export default function Contacts() {
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<Tab>("contacts");
  const [seg, setSeg] = useState<Seg>("all");
  const q = params.get("q") ?? "";
  const { data, error, isLoading } = useApi<PersonBrief[]>(`/api/contacts?q=${encodeURIComponent(q)}${seg !== "all" ? `&segment=${seg}` : ""}`);
  const { data: accounts } = useApi<Account[]>("/api/accounts");
  const nav = useNavigate();

  return (
    <>
      <PageHeader eyebrow="데이터" title="연락처 · 계정"
        description="행사마다 따로 있던 명단 6개를 이메일 기준으로 합쳤습니다. 같은 회사의 참석자는 계정으로 묶어 구매 위원회 신호로 봅니다." />
      <div className="flex items-center gap-3 mb-4">
        <Segmented<Tab> value={tab} onChange={setTab} options={[
          { value: "contacts", label: "연락처", count: tab === "contacts" ? data?.length : undefined },
          { value: "accounts", label: "복수 참석 계정", count: accounts?.length }]} />
        {tab === "contacts" && <>
          <Segmented<Seg> value={seg} onChange={setSeg} options={[
            { value: "all", label: "전체" }, { value: "qualified", label: "리드 기준 충족" },
            { value: "repeat", label: "재참석" }, { value: "no_consent", label: "수신 미동의" }]} />
          <input className="input w-64" placeholder="이름, 회사, 이메일" value={q}
            onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {})} />
        </>}
      </div>

      {tab === "contacts" ? (
        isLoading ? <Loading /> : error || !data ? <ErrorNote error={error} /> : data.length === 0 ? <div className="card"><Empty title="찾는 연락처가 없습니다" /></div> : (
          <Card pad={false}>
            <table className="w-full">
              <thead><tr>
                <th className="th">연락처</th><th className="th">우선순위</th><th className="th">단계</th><th className="th">리드 점수</th>
                <th className="th text-right">참석</th><th className="th">수신</th><th className="th">관심 주제</th><th className="th w-8" />
              </tr></thead>
              <tbody>
                {data.slice(0, 200).map((p) => (
                  <tr key={p.email} className="row-hover" onClick={() => nav(`/contacts/${encodeURIComponent(p.email)}`)}>
                    <td className="td"><div className="flex items-center gap-2.5"><Avatar name={p.name} size={28} />
                      <div><div className="font-medium">{p.name}</div><div className="text-2xs text-ink-3">{p.company} · {p.title}</div></div></div></td>
                    <td className="td"><TierBadge tier={p.tier} label={p.tier_label} /></td>
                    <td className="td"><Badge tone={STAGE_TONE[p.stage] ?? "neutral"}>{p.stage}</Badge>{p.qualified && p.stage !== "MQL" && <Badge tone="dark" className="ml-1">요청</Badge>}</td>
                    <td className="td"><ScoreBar score={p.score} compact /></td>
                    <td className="td text-right num">{p.attended}</td>
                    <td className="td">{p.consent ? <span className="text-xs text-good">동의</span> : <span className="text-xs text-warn">미동의</span>}</td>
                    <td className="td max-w-[220px] truncate text-xs text-ink-2">{p.interests.join(", ") || <span className="text-ink-4">-</span>}</td>
                    <td className="td text-ink-4"><ChevronRight size={15} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data.length > 200 && <div className="px-4 py-3 text-2xs text-ink-3 border-t border-line">점수순 상위 200명을 표시합니다. 검색으로 좁히세요.</div>}
          </Card>
        )
      ) : <Accounts accounts={accounts ?? []} />}
    </>
  );
}

function Accounts({ accounts }: { accounts: Account[] }) {
  const nav = useNavigate();
  const [open, setOpen] = useState<string | null>(null);
  const summary = useMemo(() => ({
    contacts: accounts.reduce((s, a) => s + a.contacts, 0),
    withLead: accounts.filter((a) => a.qualified > 0).length,
  }), [accounts]);
  return (
    <Card title={`복수 참석 계정 ${accounts.length}곳`} description={`연락처 ${summary.contacts}명 · 리드가 있는 계정 ${summary.withLead}곳. 한 사람이 리드가 되면 같은 회사 동료에게도 맥락이 생깁니다.`} pad={false}>
      <table className="w-full">
        <thead><tr>
          <th className="th">계정</th><th className="th">업종</th><th className="th">구매 위원회</th><th className="th">구매 단계</th>
          <th className="th">최고 점수</th><th className="th">리드</th><th className="th">다음 행동</th>
        </tr></thead>
        <tbody>
          {accounts.map((a) => (
            <Fragment key={a.key}>
              <tr className="row-hover" onClick={() => setOpen(open === a.key ? null : a.key)}>
                <td className="td"><div className="flex items-center gap-2"><span className="w-7 h-7 rounded-md bg-canvas border border-line flex items-center justify-center text-ink-3"><Building2 size={14} /></span><span className="font-medium">{a.account}</span></div></td>
                <td className="td text-xs text-ink-2">{a.insight?.industry}{a.insight?.sector && a.insight.sector !== a.insight.industry && <span className="text-ink-4"> · {a.insight.sector}</span>}</td>
                <td className="td">{a.insight && <CommitteeChips account={a.insight} />}</td>
                <td className="td">{a.insight?.stage ? <Badge tone={BUY_STAGE_TONE[a.insight.stage]}>{a.insight.stage}</Badge> : <span className="text-ink-4 text-xs">-</span>}</td>
                <td className="td"><ScoreBar score={a.max_score} compact /></td>
                <td className="td">{a.qualified ? <Badge tone="brand">{a.qualified}명</Badge> : <span className="text-ink-4 text-xs">-</span>}</td>
                <td className="td text-xs" title={a.insight?.action ?? ""}>
                  {!a.insight || a.insight.committee_complete ? <span className="text-good">핵심 역할 갖춤</span>
                    : <span className="text-ink-2">{a.insight.missing_core.map((r) => r === "구매자" ? "구매자(HR·교육) 초대" : "후원자(경영진) 초대").join(" · ")}</span>}
                </td>
              </tr>
              {open === a.key && (
                <tr><td colSpan={7} className="bg-[#FAFAF8] px-4 py-2 border-b border-line">
                  <div className="grid grid-cols-3 gap-2">
                    {a.members.map((m) => (
                      <button key={m.email} onClick={() => nav(`/contacts/${encodeURIComponent(m.email)}`)} className="card px-3 py-2 text-left flex items-center gap-2.5 hover:shadow-pop">
                        <Avatar name={m.name} size={26} /><div className="flex-1 min-w-0"><div className="text-sm font-medium">{m.name}</div><div className="text-2xs text-ink-3 truncate">{m.title}</div></div>
                        <ScoreBar score={m.score} compact />
                      </button>
                    ))}
                  </div>
                </td></tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
