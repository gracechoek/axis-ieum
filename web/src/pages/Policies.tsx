import { useApi, type Finding } from "../lib/api";
import { Badge, Card, ErrorNote, LEVEL, Loading, PageHeader } from "../components/ui";

interface Data {
  approval: Finding[] & { code: string }[];
  frequency: { min_gap_days: number; capped_kinds: string[] };
  targets: { first_touch_days: number; north_star_pct: number; explicit_share_pct: number; survey_identified_pct: number };
  consent: { marketing_kinds: string[]; ops_only_for_non_consent: boolean };
  scoring: { fit: { audience: Record<string, number> }; engagement: Record<string, any>; triggers: Record<string, string>; tiers: Record<string, string>;
    stages: { key: string; label: string; min: number }[]; handoff_sla_days: number };
  style: { banned_phrases: string[]; product_misuse: Record<string, string>; max_requests: number };
  integration: { fields: Record<string, string>; endpoint: string; returns: string };
  ontology: { version: number; reviewed: boolean; concepts: { name: string; schema: string; desc: string }[];
    relations: { name: string; from: string; to: string }[]; buying_roles: { audience: string; role: string; desc: string }[];
    topic_products: { topic: string; products: string[] }[]; question_stages: { id: string; question: string; stage: string | null }[];
    industries: { match: string[]; industry: string; sector: string }[] };
}

export default function Policies() {
  const { data, error, isLoading } = useApi<Data>("/api/policies", false);
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorNote error={error} />;
  const e = data.scoring.engagement;

  return (
    <>
      <PageHeader eyebrow="설정" title="정책"
        description="자동화가 따르는 규칙입니다. 값은 config/ 폴더의 YAML에서 바꾸고, 바꾼 내용은 다음 실행부터 적용됩니다." />
      <div className="grid grid-cols-2 gap-4">
        <Card title="승인 정책" description="초안마다 위험 요인을 평가합니다. 하나라도 걸리면 가장 높은 수준을 따릅니다." pad={false} className="col-span-2">
          <table className="w-full">
            <thead><tr><th className="th">위험 요인</th><th className="th">처리</th><th className="th">설명</th></tr></thead>
            <tbody>
              {data.approval.map((r) => (
                <tr key={r.code}><td className="td font-medium">{r.label}</td><td className="td"><Badge tone={LEVEL[r.level].tone} dot>{LEVEL[r.level].label}</Badge></td>
                  <td className="td text-xs text-ink-2 whitespace-normal py-3 leading-5">{r.detail}</td></tr>
              ))}
              <tr><td className="td font-medium">위험 요인 없음</td><td className="td"><Badge tone="good" dot>자동 승인</Badge></td>
                <td className="td text-xs text-ink-2">기준 검사 통과, 검수된 답변, 본인 신호에 맞춘 개인화, 일반 리드</td></tr>
            </tbody>
          </table>
        </Card>

        <Card title="리드 점수 모델" description="고객 기준 우선순위(P1~P5)가 지켜지도록 정한 가중치입니다. 분기마다 실제 문의 결과로 보정합니다.">
          <div className="grid grid-cols-2 gap-5">
            <div>
              <div className="eyebrow mb-2">적합도 · 직무</div>
              {Object.entries(data.scoring.fit.audience).map(([k, v]) => <Row key={k} k={k} v={`+${v}`} />)}
            </div>
            <div>
              <div className="eyebrow mb-2">관여도</div>
              <Row k="행사 참석" v={`+${e.attended_once}`} />
              <Row k="2회 이상 참석 (P5)" v={`+${e.repeat_attendance}`} />
              <Row k="구체적 사전 질문 (P4)" v={`+${e.asked_question}`} />
              <Row k="설문 응답" v={`+${e.survey_responded}`} />
              {Object.entries(e.adoption as Record<string, number>).map(([k, v]) => <Row key={k} k={`도입 검토: ${k}`} v={`+${v}`} />)}
              <Row k="같은 회사 참석자" v={`+${e.account_peers}`} />
            </div>
          </div>
          <div className="mt-5 pt-4 border-t border-line grid grid-cols-2 gap-5">
            <div className="col-span-2">
              <div className="eyebrow mb-2">우선순위 (고객 기준 · 2026-11-29 통화)</div>
              <div className="flex flex-wrap gap-1.5 mb-4">{Object.entries(data.scoring.tiers).map(([k, v]) => <Badge key={k} tone={k === "1" ? "dark" : "neutral"}>P{k} {v}</Badge>)}</div>
            </div>
            <div>
              <div className="eyebrow mb-2">단계</div>
              {data.scoring.stages.map((s) => <Row key={s.key} k={s.label} v={`${s.min}점 이상`} />)}
            </div>
            <div>
              <div className="eyebrow mb-2">즉시 영업 전달</div>
              {Object.values(data.scoring.triggers).map((t) => <Row key={t} k={t} v="점수 무관" />)}
              <Row k="연락 기한 (SLA)" v={`${data.scoring.handoff_sla_days}일`} />
            </div>
          </div>
        </Card>

        <div className="space-y-4">
          <Card title="운영 목표" description="개요와 분석의 지표는 이 목표 대비로 표시됩니다.">
            <Row k="48시간 안에 본인 신호에 맞춘 연락을 받은 참석 건" v={`${data.targets.north_star_pct}%`} />
            <Row k="행사 후 첫 연락" v={`D+${data.targets.first_touch_days}`} />
            <Row k="본인 신호에 맞춘 메일 비율" v={`${data.targets.explicit_share_pct}%`} />
            <Row k="설문 식별률" v={`${data.targets.survey_identified_pct}%`} />
            <Row k="영업 연락 기한" v={`${data.scoring.handoff_sla_days}일`} />
          </Card>
          <Card title="발송 빈도" description="같은 사람이 짧은 간격으로 여러 통을 받지 않게 합니다.">
            <Row k="마케팅 메일 최소 간격" v={`${data.frequency.min_gap_days}일`} />
            <Row k="적용 대상" v="관심 주제 새 글 (D+14)" />
            <Row k="기준점에 포함" v="감사 메일, 자료 전달, 신청한 다음 행사의 감사 메일 예정일" />
          </Card>
          <Card title="수신 동의" description="마케팅 수신 동의 여부에 따른 내용">
            <Row k="수신 동의" v="감사 · 질문 답변 · 관심 글 · D+14 글 · 뉴스레터" />
            <Row k="수신 미동의" v="감사 · 발표 자료 · 설문 · 본인 질문에 대한 답" />
            <Row k="불참 + 미동의" v="보내지 않음" />
          </Card>
          <Card title="글쓰기 기준" description="06_글쓰기기준 · 발송 전 자동 검사">
            <div className="flex flex-wrap gap-1.5 mb-3">{data.style.banned_phrases.map((p) => <Badge key={p} tone="bad">{p}</Badge>)}</div>
            {Object.entries(data.style.product_misuse).map(([w, r]) => <Row key={w} k={`'${w}'`} v={`→ ${r}`} />)}
            <Row k="한 통의 요청 수" v={`최대 ${data.style.max_requests}개`} />
            <Row k="말투" v="합니다체 · 첫 문단에 연락 이유" />
          </Card>
        </div>
      </div>

      <Card title="신청 시스템 연동" className="mt-4"
        description="신청과 명단 관리는 기존 신청 어드민이 맡고, 신청이 들어오면 이 시스템으로 명단을 보냅니다(트리거). 이 시스템은 참가자별 입장 코드와 QR 주소를 돌려줍니다.">
        <div className="grid grid-cols-2 gap-6">
          <div>
            <div className="eyebrow mb-2">받는 항목</div>
            {Object.entries(data.integration.fields).filter(([, v]) => !v.includes("권장")).map(([k, v]) => <Row key={k} k={v} v={k} />)}
            <div className="text-2xs text-ink-3 mt-3 leading-4">연동 주소 <span className="num">{data.integration.endpoint}</span> · {data.integration.returns}</div>
          </div>
          <div>
            <div className="eyebrow mb-2">기존 신청 양식에 추가를 권하는 항목 (선택)</div>
            {Object.entries(data.integration.fields).filter(([, v]) => v.includes("권장")).map(([k, v]) => <Row key={k} k={v.replace(" (권장 추가 항목)", "")} v={k} />)}
            <div className="text-2xs text-ink-3 mt-3 leading-5">직무를 직접 받으면 직함으로 추정할 필요가 없어 '관심사 추정' 검토가 줄고, 관심 주제를 받으면 질문이 없는 참석자도 맞춘 글을 받습니다.
              영업 연락 동의를 따로 받으면 리드 전달에 근거가 생깁니다. 없어도 연동은 그대로 동작합니다.</div>
          </div>
        </div>
      </Card>

      <Card title="도메인 온톨로지" className="mt-4"
        description="연락처 · 계정 · 질문 · 주제 · 제품 · 글의 개념과 관계. 리드의 '왜'와 '다음 행동'을 설명하는 데만 쓰고, 리드 점수에는 쓰지 않습니다."
        actions={<Badge tone={data.ontology.reviewed ? "good" : "warn"}>{data.ontology.reviewed ? "검수 완료" : `v${data.ontology.version} · 검수 전`}</Badge>}>
        <div className="grid grid-cols-[1fr_1fr] gap-6">
          <div>
            <div className="eyebrow mb-2">개념</div>
            <div className="grid grid-cols-2 gap-2">
              {data.ontology.concepts.map((c) => (
                <div key={c.name} className="rounded-lg border border-line px-3 py-2">
                  <div className="text-sm font-semibold">{c.name}<span className="text-2xs text-ink-3 font-normal ml-1.5">schema.org/{c.schema}</span></div>
                  <div className="text-2xs text-ink-3 mt-0.5">{c.desc}</div>
                </div>
              ))}
            </div>
            <div className="eyebrow mt-5 mb-2">관계</div>
            <div className="flex flex-wrap gap-1.5">
              {data.ontology.relations.map((r) => <Badge key={r.name}>{r.from} · {r.name} → {r.to}</Badge>)}
            </div>
          </div>
          <div className="space-y-5">
            <div>
              <div className="eyebrow mb-2">직무 → 구매 역할</div>
              {data.ontology.buying_roles.map((r) => <Row key={r.audience} k={r.audience} v={r.role} />)}
            </div>
            <div>
              <div className="eyebrow mb-2">관심 주제 → 해결 제품</div>
              {data.ontology.topic_products.map((t) => <Row key={t.topic} k={t.topic} v={t.products.join(", ") || "제품 없음 (콘텐츠로만)"} />)}
            </div>
          </div>
        </div>
        <div className="grid grid-cols-[1.4fr_1fr] gap-6 mt-6 pt-5 border-t border-line">
          <div>
            <div className="eyebrow mb-2">사전 질문 → 구매 단계</div>
            <div className="grid grid-cols-1 gap-0">
              {data.ontology.question_stages.map((q) => <Row key={q.id} k={q.question} v={q.stage ?? "-"} />)}
            </div>
          </div>
          <div>
            <div className="eyebrow mb-2">회사명 → 업종 · 업종군</div>
            {data.ontology.industries.map((i) => <Row key={i.industry + i.match.join()} k={i.match.map((m) => `'${m}'`).join(", ")} v={`${i.industry} · ${i.sector}`} />)}
          </div>
        </div>
      </Card>
    </>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex items-baseline justify-between gap-4 py-1.5 text-sm border-b border-line/60 last:border-0"><span className="text-ink-2">{k}</span><span className="num text-right font-medium">{v}</span></div>;
}
