import { createContext, useContext } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export const AsOfContext = createContext<{ asOf: string; setAsOf: (v: string) => void }>({
  asOf: "2026-09-30",
  setAsOf: () => {},
});
export const useAsOf = () => useContext(AsOfContext);

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
  if (!res.ok) {
    const text = await res.text();
    let detail = text;
    try { detail = JSON.parse(text).detail ?? text; } catch { /* plain text */ }
    throw new Error(detail || res.statusText);
  }
  return res.json();
}

export function useApi<T>(path: string | null, withAsOf = true) {
  const { asOf } = useAsOf();
  const url = path && withAsOf ? `${path}${path.includes("?") ? "&" : "?"}as_of=${asOf}` : path;
  return useQuery<T>({ queryKey: [url], queryFn: () => request<T>(url!), enabled: !!url });
}

export function useAction<B = unknown>(method: "POST" | "PUT" = "POST") {
  const qc = useQueryClient();
  const { asOf } = useAsOf();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: B }) =>
      request(`${path}${path.includes("?") ? "&" : "?"}as_of=${asOf}`, {
        method, body: body ? JSON.stringify(body) : undefined,
      }),
    onSuccess: () => qc.invalidateQueries(),
  });
}

// ── 타입 ──────────────────────────────────────────────────────────────
export type Level = "auto" | "review" | "block";
export interface Finding { code: string; level: Level; label: string; detail: string }

export interface EventRow {
  event_id: string; name: string; date: string; type: string; applied: number; attended: number;
  first_touch_days: number | null; first_touch_on_target: boolean; messages: number; pending: number; sent: number;
  thanks_sent: number; explicit: number; mix: { explicit: number; inferred: number; generic: number };
  followups: number; articles: number; leads: number;
  survey_responses: number; stage: "not_started" | "review" | "nurture" | "complete";
}

export interface Kpis {
  north_star: { value: number; base: number; label: string; target_pct: number };
  speed: { median_days: number | null; on_target: number; events: number; target_days: number };
  relevance: { explicit: number; inferred: number; generic: number; total: number; target_pct: number };
  reach: { articles_delivered: number; contacts_reached: number };
  leads: { total: number; triggers: number; mql: number; open: number; overdue: number; sla_met: number;
    closed: number; simulated: number };
}
export interface Stage { key: string; label: string; count: number }
export interface Health {
  registrations: number; contacts: number; duplicates_merged: number; companies: number;
  company_variants_merged: number; survey_total: number; survey_identified: number;
  unidentified_contact_requests: number; questions_total: number; question_types: number; schemas: number;
  survey_target_pct: number;
}
export interface Overview {
  as_of: string; kpis: Kpis; lifecycle: Stage[]; events: EventRow[]; health: Health;
  attention: { review: { code: string; label: string; level: Level; count: number }[]; auto_ready: number;
    leads_overdue: number; leads_due_soon: number; answers_unreviewed: number; events_not_closed: string[] };
}

export interface MessageRow {
  id: string; event_id: string; kind: string; kind_label: string; name: string; company: string; title: string;
  email: string; consent: boolean; subject: string; scheduled_on: string; status: string; level: Level;
  findings: Finding[]; tags: string[]; relevance: "explicit" | "inferred" | "generic"; edited: boolean;
}
export interface PersonBrief {
  email: string; name: string; company: string; title: string; audience: string | null; consent: boolean;
  attended: number; interests: string[]; score: number; stage: string; qualified: boolean;
  tier: number | null; tier_label: string | null;
}
export interface MessageDetail extends MessageRow {
  body: string; rationale: { type: string; title: string; detail: string }[]; person: PersonBrief;
  sent_at: string | null; approved_at: string | null;
}
export interface Signal { label: string; points: number; kind: "fit" | "engagement" | "trigger" }
export interface TimelineItem { date: string; type: string; title: string; detail: string | null; status?: string }
export interface ContactDetail extends PersonBrief {
  score_detail: { total: number; fit: number; engagement: number; stage: string; signals: Signal[]; triggers: string[] };
  attendances: { event_id: string; event: string; date: string; attended: boolean; question: string | null }[];
  timeline: TimelineItem[]; peers: PersonBrief[]; insight: Insight; account_insight: AccountInsight;
}
export interface Lead {
  email: string; event_id: string; reasons: string[]; priority: number; created_on: string; due_on: string;
  status: string; contacted_on: string | null; note: string | null; simulated: boolean; name: string; company: string; title: string;
  event: string; days_left: number; insight: Insight; account_insight: AccountInsight; sla: "met" | "late" | "overdue" | "due_soon" | "on_track";
  card: { score: number; fit: number; engagement: number; stage: string; signals: Signal[]; tier: number | null; tier_label: string | null;
    questions: { event: string; question: string; answer?: string; answered_by?: string; next_articles?: string[];
      needs_sales?: boolean; sales_reason?: string; reference?: string }[];
    surveys: { event: string; satisfaction: number; adoption: string; wanted_topic: string; wants_contact: boolean }[];
    prior_contacts: string[]; sent: string[];
    staff_notes?: { date: string; staff: string; note: string; follow_up: boolean }[]; consent_sales?: boolean | null };
}
export interface Account {
  account: string; key: string; contacts: number; attendances: number; max_score: number; qualified: number;
  members: { email: string; name: string; title: string; score: number }[]; insight?: AccountInsight;
}
export interface Gap {
  topics: { topic: string; questions: number; interest: number; articles: number }[];
  audiences: { audience: string; attendees: number; articles: number; attendee_share: number; article_share: number }[];
}

export interface PathStep { node?: string; type?: string; rel?: string; label?: string }
export interface Insight {
  buying_role: string | null; role_desc: string | null; industry: string | null; sector: string | null;
  stage: string | null; stage_trend: string | null; stage_paths: PathStep[][];
  products: { product: string; weight: number; paths: PathStep[][] }[]; next_action: string;
  case_articles: { no: number; title: string; url: string }[];
}
export interface AccountInsight {
  account: string; key: string; industry: string | null; sector: string | null;
  roles: Record<string, { email: string; name: string; title: string }[]>; missing_core: string[];
  committee_complete: boolean; stage: string | null; products: string[]; action: string | null;
}
