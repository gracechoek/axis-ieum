/** 초대 추천: 구매 위원회에서 빠진 역할을, 그 역할에 맞는 예정 행사로 채우도록 이미 만난 분께 동반 참석을 요청합니다. */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Info, Send } from "lucide-react";
import { useAction, useApi, type PathStep } from "../lib/api";
import { PathView, STAGE_TONE } from "./Insight";
import { Badge, Callout, Card, Empty, Loading, useToast } from "./ui";

interface Item {
  account: string; key: string; missing_role: string; priority: "우선" | "검토";
  contact: { email: string; name: string; title: string; buying_role: string | null };
  stage: string | null; qualified: boolean; topic: string | null; last_event: string; paths: PathStep[][];
  draft_status: string | null;
}
interface Data { event: { id: string; name: string; type: string }; roles: string[]; items: Item[];
  pool: { role: string; accounts: number; event_types: string[] }[] }
const DRAFT: Record<string, string> = { pending: "검토 대기", approved: "승인됨", sent: "발송됨", skipped: "제외" };

export default function Invites({ eventId }: { eventId: string }) {
  const { data, isLoading } = useApi<Data>(`/api/onsite/${eventId}/invites`);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const act = useAction<{ emails: string[] }>();
  const toast = useToast();
  const nav = useNavigate();

  useEffect(() => {
    if (data) setSelected(new Set(data.items.filter((i) => i.priority === "우선" && !i.draft_status).map((i) => i.contact.email)));
  }, [data]);
  const open = useMemo(() => (data?.items ?? []).filter((i) => !i.draft_status), [data]);
  if (isLoading || !data) return <Loading />;
  const toggle = (email: string) => setSelected((s) => { const n = new Set(s); n.has(email) ? n.delete(email) : n.add(email); return n; });

  return (
    <div className="space-y-4">
      <Callout tone="info" title="어떻게 고르나요">
        같은 회사 참석자의 역할을 구매 위원회로 보고, {data.roles.join(" · ") || "이 행사에 맞는 역할"}이 빠진 계정 중 구매 의도가 보이는 곳
        (리드이거나 검토·결정 단계, 마케팅 수신 동의)을 고릅니다. 빠진 역할의 연락처는 없으므로 이미 만난 분께 동반 참석을 요청하고,
        한 회사에는 한 분께만 보냅니다. 메일에는 동료의 이름이나 참석 여부를 쓰지 않습니다.
      </Callout>

      <Card title={`동반 참석 요청 추천 ${data.items.length}곳`}
        description={`우선 ${data.items.filter((i) => i.priority === "우선").length}곳 · 리드이거나 결정 단계`}
        actions={<button className="btn-primary" disabled={!selected.size || act.isPending}
          onClick={() => act.mutateAsync({ path: `/api/onsite/${eventId}/invites`, body: { emails: [...selected] } })
            .then((r: any) => { toast(`요청 초안 ${r.saved}통을 검토함에 넣었습니다${r.skipped.length ? ` · 제외 ${r.skipped.length}` : ""}`); setSelected(new Set()); })}>
          <Send size={14} />선택한 {selected.size}곳 요청 초안 만들기</button>} pad={false}>
        {data.items.length === 0 ? <Empty title="추천할 계정이 없습니다" /> : (
          <table className="w-full">
            <thead><tr>
              <th className="th w-10" /><th className="th">계정 · 빠진 역할</th><th className="th">요청할 분</th>
              <th className="th">구매 단계</th><th className="th">근거</th><th className="th text-right">상태</th>
            </tr></thead>
            <tbody>{data.items.map((i) => {
              const done = !!i.draft_status;
              const on = selected.has(i.contact.email);
              return (
                <tr key={i.key} className={done ? "opacity-60" : "row-hover"} onClick={() => !done && toggle(i.contact.email)}>
                  <td className="td">
                    <span className={`w-[18px] h-[18px] rounded-[5px] border flex items-center justify-center ${on ? "bg-brand border-brand text-white" : "border-line-strong bg-white"}`}>{on && <Check size={12} strokeWidth={3} />}</span>
                  </td>
                  <td className="td">
                    <div className="font-medium flex items-center gap-1.5">{i.account}{i.priority === "우선" && <Badge tone="dark">우선</Badge>}</div>
                    <div className="text-2xs text-warn mt-0.5">{i.missing_role} 없음</div>
                  </td>
                  <td className="td">
                    <div className="font-medium">{i.contact.name}</div>
                    <div className="text-2xs text-ink-3">{i.contact.title} · {i.contact.buying_role}{i.qualified ? " · 리드" : ""}</div>
                  </td>
                  <td className="td">{i.stage ? <Badge tone={STAGE_TONE[i.stage]}>{i.stage}</Badge> : <span className="text-2xs text-ink-4">-</span>}</td>
                  <td className="td whitespace-normal py-2.5 min-w-[340px]"><div className="space-y-1">{i.paths.slice(0, 2).map((p, k) => <PathView key={k} path={p} />)}</div></td>
                  <td className="td text-right">{done
                    ? <button className="text-xs text-brand hover:underline" onClick={(e) => { e.stopPropagation(); nav(`/review?event=${eventId}`); }}>{DRAFT[i.draft_status!]}</button>
                    : <span className="text-2xs text-ink-4">추천</span>}</td>
                </tr>
              );
            })}</tbody>
          </table>
        )}
      </Card>

      {data.pool.map((p) => (
        <div key={p.role} className="flex items-center gap-2 text-xs text-ink-2 px-1">
          <Info size={13} className="text-ink-3" />
          {p.role}가 빠진 계정 {p.accounts}곳은 맞는 행사({p.event_types.join(" · ")})가 예정되면 같은 방식으로 추천합니다.
        </div>
      ))}
      {open.length === 0 && data.items.length > 0 && <div className="text-xs text-ink-3 px-1">모든 추천에 요청 초안을 만들었습니다. 검토함에서 승인하면 발송됩니다.</div>}
    </div>
  );
}
