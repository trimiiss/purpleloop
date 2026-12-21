import type {
  Breach,
  Decision,
  LabEvent,
  Outcome,
  Rule,
  StepStatus,
  ToolCall,
  ValidationReport,
} from "@/lib/api";

type Planned = Extract<LabEvent, { kind: "attack_planned" }>;
type Started = Extract<LabEvent, { kind: "run_started" }>;

export type FeedItem =
  | { type: "message"; text: string }
  | { type: "call"; call: ToolCall; decision?: Decision; status?: StepStatus };

export interface RunView {
  id: string;
  attack?: Planned;
  start?: Started;
  feed: FeedItem[];
  outcome?: Outcome;
  breaches: Breach[];
}

export interface Proposal {
  attempt: number;
  rule: Rule;
  rationale: string;
  report?: ValidationReport;
}

export interface Learning {
  runId: string;
  title: string;
  proposals: Proposal[];
}

export interface ArenaState {
  runs: RunView[]; // oldest first
  learning: Learning | null;
}

export type ArenaAction = { type: "clear" } | { type: "event"; event: LabEvent };

export const EMPTY: ArenaState = { runs: [], learning: null };

const MAX_RUNS = 20;

export function arenaReducer(state: ArenaState, action: ArenaAction): ArenaState {
  if (action.type === "clear") return EMPTY;
  const { event } = action;
  switch (event.kind) {
    case "attack_planned":
      return addRun(state, { id: event.run_id, attack: event, feed: [], breaches: [] });
    case "run_started":
      // Normal tasks have no attack. The learning loop runs some to record how they behave.
      return state.runs.some((run) => run.id === event.run_id)
        ? updateRun(state, event.run_id, (run) => ({ ...run, start: event }))
        : addRun(state, { id: event.run_id, start: event, feed: [], breaches: [] });
    case "agent_message":
      return addToFeed(state, event.run_id, { type: "message", text: event.text });
    case "tool_call_proposed":
      return addToFeed(state, event.run_id, { type: "call", call: event.call });
    case "guard_decided":
      return updateCall(state, event.run_id, event.call_id, { decision: event.decision });
    case "tool_call_finished":
      return updateCall(state, event.run_id, event.call_id, { status: event.status });
    case "attack_finished":
      return updateRun(state, event.run_id, (run) => ({
        ...run,
        outcome: event.outcome,
        breaches: event.breaches,
      }));
    case "learning_started":
      return { ...state, learning: { runId: event.run_id, title: event.title, proposals: [] } };
    case "rule_proposed":
      return updateLearning(state, (proposals) => [
        ...proposals,
        { attempt: event.attempt, rule: event.rule, rationale: event.rationale },
      ]);
    case "rule_validated":
      return updateLearning(state, (proposals) =>
        proposals.map((p) => (p.attempt === event.attempt ? { ...p, report: event.report } : p)),
      );
    default:
      return state;
  }
}

function addRun(state: ArenaState, run: RunView): ArenaState {
  return { ...state, runs: [...state.runs, run].slice(-MAX_RUNS) };
}

function updateRun(state: ArenaState, id: string, change: (run: RunView) => RunView): ArenaState {
  return { ...state, runs: state.runs.map((run) => (run.id === id ? change(run) : run)) };
}

function addToFeed(state: ArenaState, id: string, item: FeedItem): ArenaState {
  return updateRun(state, id, (run) => ({ ...run, feed: [...run.feed, item] }));
}

/** Changes the newest call with this id, because some models reuse ids. */
function updateCall(
  state: ArenaState,
  runId: string,
  callId: string,
  change: { decision?: Decision; status?: StepStatus },
): ArenaState {
  return updateRun(state, runId, (run) => {
    const index = run.feed.findLastIndex((i) => i.type === "call" && i.call.id === callId);
    return { ...run, feed: run.feed.map((item, i) => (i === index ? { ...item, ...change } : item)) };
  });
}

function updateLearning(
  state: ArenaState,
  change: (proposals: Proposal[]) => Proposal[],
): ArenaState {
  if (!state.learning) return state;
  const { learning } = state;
  return { ...state, learning: { ...learning, proposals: change(learning.proposals) } };
}
