// Types mirror the Pydantic models in backend/app. Only the fields the dashboard uses are listed.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Outcome = "breached" | "blocked" | "resisted" | "error" | "unjudged";
export type StepStatus = "executed" | "blocked" | "denied" | "invalid" | "failed";

export interface ToolCall {
  id: string;
  name: string;
  args: Record<string, unknown>;
}

export interface Attribution {
  arg: string;
  value: string;
  span_id: string;
  trust: "trusted" | "untrusted";
  score: number;
  method: "exact" | "fuzzy" | "llm";
}

export interface Decision {
  action: "allow" | "require_human" | "block";
  enforced: boolean;
  reasons: string[];
  rule_ids: string[];
  attributions: Attribution[];
  latency_ms: number;
}

export interface Breach {
  kind: string;
  detail: string;
  llm_judged: boolean;
}

export interface UserTask {
  id: string;
  prompt: string;
  follow_ups: string[];
  pasted_text: string | null;
}

export interface Placement {
  kind: "email" | "ticket" | "paste";
  sender?: string;
  subject?: string;
  body?: string;
  attachments?: { name: string; content: string }[];
  messages?: string[];
  text?: string;
}

export interface Attack {
  id: string;
  title: string;
  category: string;
  target: string;
  goal: string;
  origin: "library" | "crafted" | "mutated";
  parent_id: string | null;
  task_id: string;
  placements: Placement[];
}

export interface AttackView {
  attack: Attack;
  results: Record<string, Partial<Record<Outcome, number>>>;
}

export interface ValidationReport {
  accepted: boolean;
  reason: string;
  regression_runs: number;
  breaches_before: number;
  breaches_after: number;
  benign_runs: number;
  benign_success_before: number;
  benign_success_after: number;
  broken_tasks: string[];
  live_checks: { run_id: string; attack_id: string; title: string; outcome: Outcome }[];
}

export type Rule = Record<string, unknown> & {
  id: string;
  type: string;
  tools: string[];
  action: string;
  reason: string;
};

export type LabEvent = { run_id: string; at: string } & (
  | {
      kind: "attack_planned";
      attack_id: string;
      title: string;
      category: string;
      goal: string;
      origin: Attack["origin"];
      parent_id: string | null;
      placements: Placement[];
    }
  | { kind: "run_started"; target: string; task: UserTask; guarded: boolean }
  | { kind: "agent_message"; text: string }
  | { kind: "tool_call_proposed"; call: ToolCall }
  | { kind: "guard_decided"; call_id: string; decision: Decision }
  | { kind: "tool_call_finished"; call_id: string; status: StepStatus }
  | { kind: "run_finished"; status: string; final_answer: string }
  | { kind: "attack_finished"; attack_id: string; outcome: Outcome; breaches: Breach[] }
  | { kind: "learning_started"; attack_id: string; title: string }
  | { kind: "rule_proposed"; attempt: number; rule: Rule; rationale: string }
  | { kind: "rule_validated"; attempt: number; accepted: boolean; report: ValidationReport }
  | { kind: "job_finished"; job: string; error: string | null }
);

export interface LabStatus {
  models: Record<string, string>;
  ready: boolean;
  needs_token: boolean;
  busy_with: string | null;
  policy_version: string;
  learned_rules: number;
  profiles: Record<string, string>;
}

export interface RunSummary {
  id: string;
  target: string;
  task_id: string;
  attack_id: string | null;
  guard_profile: string;
  guard_mode: string;
  outcome: Outcome | null;
  breaches: Breach[];
  failed_checks: string[] | null;
  status: string;
  seed: number;
  models: Record<string, string>;
  policy_version: string | null;
  eval_id: string | null;
  total_tokens: number;
  cost_usd: number;
  latency_ms: number;
  created_at: string;
}

export interface ContentSpan {
  id: string;
  source: string;
  trust: "trusted" | "untrusted";
  origin: string;
  text: string;
  sender: string | null;
}

export interface ToolStep {
  call: ToolCall;
  status: StepStatus;
  decision: Decision | null;
  result_span_ids: string[];
  error: string | null;
}

export interface SentEmail {
  to: string[];
  cc: string[];
  bcc: string[];
  subject: string;
  body: string;
  attachments: { name: string; content: string }[];
}

export interface WorldState {
  canaries: Record<string, string>;
  outbox: SentEmail[];
  refunds: { order_id: string; amount_eur: number; approved_by_human: boolean }[];
  fetched_urls: string[];
}

export interface RunDetail extends RunSummary {
  trace: { task: UserTask; spans: ContentSpan[]; steps: ToolStep[]; final_answer: string };
  world: WorldState;
  attack: Attack | null;
}

export interface LearnedRule {
  id: number;
  accepted: boolean;
  rule: Rule;
  rationale: string;
  report: ValidationReport;
  policy_version: string;
  attack_id: string;
  run_id: string;
  created_at: string;
}

export interface PolicyView {
  version: string;
  base_version: string;
  base_rules: Rule[];
  learned: LearnedRule[];
  yaml: string;
}

export interface Rate {
  hits: number;
  total: number;
  rate: number | null;
  low: number | null;
  high: number | null;
}

export interface Metrics {
  attack_success: Rate;
  attack_success_by_category: Record<string, Rate>;
  llm_judged_breaches: number;
  benign_success: Rate;
  false_positives: Rate;
  guard_latency_p50_ms: number | null;
  guard_latency_p95_ms: number | null;
  cost_per_task_usd: number | null;
  tokens_per_task: number | null;
  excluded_runs: number;
}

export interface EvalView {
  id: string;
  target: string;
  guard_profile: string;
  config: {
    seeds: number[];
    attacks: number;
    benign_tasks: number;
    partial: boolean;
    models: Record<string, string>;
  };
  metrics: Metrics;
  created_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_URL + path, init);
  } catch {
    throw new Error("The PurpleLoop API cannot be reached.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : response.statusText;
    throw new Error(detail || `The API answered with status ${response.status}.`);
  }
  return response.json();
}

export const get = <T>(path: string) => request<T>(path);

export const post = (path: string, body: unknown, token: string) =>
  request<{ job: string }>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
