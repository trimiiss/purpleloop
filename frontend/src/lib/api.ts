// Types mirror the Pydantic models in backend/app. Only the fields the dashboard uses are listed.

import { Demo } from "@/lib/demo";

/** Empty when the dashboard was built without a backend. It then plays the built-in demo. */
export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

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
  live_checks: {
    run_id: string;
    attack_id: string;
    title: string;
    outcome: Outcome;
    judge_only: boolean; // only the judge model saw a breach, so it did not count
  }[];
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
  problem?: string | null; // why live runs are off
  needs_token: boolean;
  busy_with: string | null;
  job_id?: number | null; // the running job, to watch it live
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

/** What the metrics page shows about one run. */
export type MeasuredRun = Pick<
  RunSummary,
  "id" | "attack_id" | "task_id" | "outcome" | "failed_checks"
>;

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
  attack_success_by_request: Record<string, Rate>; // "read" or "act"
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

const CONNECT_TIMEOUT_MS = 4000;
const WAKE_TIMEOUT_MS = 90_000; // a sleeping server on Render needs about half a minute
let connection: Promise<Demo | null> | undefined;

/** Decides once per page load: null means the live API, otherwise the demo takes its place. */
export function connect(): Promise<Demo | null> {
  connection ??= isLive().then((live) => (live ? null : Demo.load().catch(() => null)));
  return connection;
}

const RECORDED_KEY = "inoculate-watch-recording";

/** The visitor chose the recorded demo, although the live lab may be available. */
export function choseRecording(): boolean {
  try {
    return sessionStorage.getItem(RECORDED_KEY) !== null;
  } catch {
    return false; // browsers can forbid storage
  }
}

/** Switches between the recorded demo and the live lab, and opens the page from the beginning. */
export function watchRecording(on: boolean, page = location.pathname) {
  try {
    if (on) sessionStorage.setItem(RECORDED_KEY, "yes");
    else sessionStorage.removeItem(RECORDED_KEY);
  } catch {}
  location.assign(page);
}

/** The hosted server stops when nobody uses it. Waking it early saves the visitor a wait. */
export function wakeLab() {
  if (API_URL) void fetch(`${API_URL}/health`).catch(() => {});
}

/** Waits for a server that is starting. False when it still does not answer. */
export const waitForLab = () => answers(WAKE_TIMEOUT_MS);

async function isLive(): Promise<boolean> {
  return Boolean(API_URL) && !choseRecording() && answers(CONNECT_TIMEOUT_MS);
}

async function answers(timeoutMs: number): Promise<boolean> {
  try {
    const signal = AbortSignal.timeout(timeoutMs);
    return (await fetch(`${API_URL}/health`, { signal })).ok;
  } catch {
    return false;
  }
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(API_URL + path, init);
  } catch {
    throw new Error("The Inoculate API cannot be reached.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : response.statusText;
    throw new Error(detail || `The API answered with status ${response.status}.`);
  }
  return response;
}

export async function get<T>(path: string): Promise<T> {
  const demo = await connect();
  return demo ? (demo.get(path) as T) : (await request(path)).json();
}

/** Where to watch a job. */
export const eventsOf = (jobId: number) => `/api/jobs/${jobId}/events`;

/** Starts a job and returns where to watch it. */
export async function post(
  path: string,
  body: Record<string, unknown>,
  token: string,
): Promise<string> {
  const demo = await connect();
  if (demo) return demo.post(path, body);
  const response = await request(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
  // The answer comes at once, but it stays open: the server only works as long as someone waits.
  void response.text().catch(() => {});
  return response.headers.get("Location")!;
}

type Listener = (event: LabEvent) => void;

/**
 * Calls `onEvent` for everything that happens in a job, from its start until its end.
 * Returns a function that stops it.
 */
export function watch(events: string, onEvent: Listener): () => void {
  let stopped = false;
  let stop = () => {};
  void connect().then((demo) => {
    if (!stopped) stop = demo ? demo.watch(events, onEvent) : listen(events, onEvent);
  });
  return () => {
    stopped = true;
    stop();
  };
}

const RETRY_MS = 3000;
const MAX_FAILURES = 5;
const LOST =
  "The connection to the lab was lost, so this page missed the end of the run. " +
  "Look for it under Recorded runs, or try again.";

function listen(events: string, onEvent: Listener): () => void {
  let source: EventSource;
  let retry: ReturnType<typeof setTimeout>;
  let seen = 0; // id of the last event
  let failures = 0;

  function open() {
    source = new EventSource(API_URL + events);
    source.onmessage = ({ data, lastEventId }) => {
      failures = 0;
      if (Number(lastEventId) <= seen) return; // a second source starts from the beginning
      seen = Number(lastEventId);
      const event: LabEvent = JSON.parse(data);
      if (event.kind === "job_finished") source.close();
      onEvent(event);
    };
    source.onerror = () => {
      // The browser comes back by itself after a lost connection, but not after an error page.
      if (source.readyState !== EventSource.CLOSED) return;
      failures += 1;
      if (failures < MAX_FAILURES) retry = setTimeout(open, RETRY_MS);
      else onEvent({ kind: "job_finished", run_id: "", at: "", job: "", error: LOST });
    };
  }
  open();
  return () => {
    clearTimeout(retry);
    source.close();
  };
}
