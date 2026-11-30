import { useNavigate } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useApi, type EventRow } from "../lib/api";
import { Badge, Card, ErrorNote, Loading, PageHeader, fmtDate, pct } from "../components/ui";
import { STAGE } from "./Overview";

const BLUEPRINT = [
  { day: "D0", title: "행사", detail: "참석·질문·동의가 연락처에 기록됨" },
  { day: "D+1", title: "감사 메일", detail: "질문 답변 · 재참석 인사 · 관심 글. 미동의자는 운영 안내만" },
  { day: "D+1", title: "자료 전달", detail: "불참한 수신 동의자에게 발표 자료" },
  { day: "D+0~6", title: "설문 수집", detail: "개인별 링크로 응답자 식별" },
  { day: "매일", title: "리드 재평가", detail: "MQL 또는 연락 요청 시 영업 전달 · SLA 7일" },
  { day: "D+14", title: "관심 주제 새 글", detail: "관심 신호가 있는 동의자에게만 · 7일 간격 정책" },
];

export default function Programs() {
  const { data, error, isLoading } = useApi<EventRow[]>("/api/events", false);
  const nav = useNavigate();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;

  return (
    <>
      <PageHeader eyebrow="운영" title="행사 여정"
        description="모든 행사는 같은 후속 여정을 따릅니다. 행사가 끝나면 종료 처리만 하면 이후 단계가 정책에 따라 진행됩니다." />

      <Card title="표준 후속 여정" description="행사 유형과 관계없이 같은 구조, 내용은 사람마다 다르게" className="mb-4">
        <ol className="grid grid-cols-6 gap-0 relative">
          {BLUEPRINT.map((s, i) => (
            <li key={i} className="relative pr-4">
              <div className="flex items-center gap-2 mb-2">
                <span className={`num text-2xs font-semibold px-1.5 h-5 leading-5 rounded ${i === 0 ? "bg-night text-white" : "bg-brand-50 text-brand"}`}>{s.day}</span>
                {i < BLUEPRINT.length - 1 && <span className="flex-1 h-px bg-line" />}
              </div>
              <div className="text-sm font-semibold">{s.title}</div>
              <div className="text-2xs text-ink-3 leading-4 mt-0.5">{s.detail}</div>
            </li>
          ))}
        </ol>
      </Card>

      <div className="grid grid-cols-2 gap-4">
        {data.map((e) => (
          <button key={e.event_id} onClick={() => nav(`/programs/${e.event_id}`)} className="card text-left px-5 py-4 hover:shadow-pop transition-shadow group">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[15px] font-semibold tracking-[-0.01em]">{e.name}</span>
                  <Badge tone={STAGE[e.stage].tone} dot>{STAGE[e.stage].label}</Badge>
                </div>
                <div className="text-xs text-ink-3 mt-1 num">{e.event_id} · {fmtDate(e.date, true)} · {e.type} · 신청 {e.applied} · 참석 {e.attended}</div>
              </div>
              <ChevronRight size={16} className="text-ink-4 group-hover:text-ink-2 mt-1" />
            </div>
            <div className="grid grid-cols-5 gap-3 mt-4 pt-4 border-t border-line">
              {[
                ["첫 연락", e.first_touch_days === null ? "-" : `D+${e.first_touch_days}`],
                ["맞춤 비율", `${pct(e.explicit, e.thanks_sent)}%`],
                ["D+14 글", `${e.followups}통`],
                ["리드", `${e.leads}명`],
                ["검토 대기", `${e.pending}통`],
              ].map(([k, v]) => (
                <div key={k}>
                  <div className="text-2xs text-ink-3">{k}</div>
                  <div className={`num text-sm font-semibold mt-0.5 ${k === "검토 대기" && e.pending ? "text-warn" : ""}`}>{v}</div>
                </div>
              ))}
            </div>
          </button>
        ))}
      </div>
    </>
  );
}
