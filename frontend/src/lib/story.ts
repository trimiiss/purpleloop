// What the start page tells, read from the recorded demo and the measured results when the site is
// built. No result or quote on that page is typed by hand.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Attack, LabEvent } from "@/lib/api";
import type { Recording, Result } from "@/lib/demo";
import { AGENT_LABELS, describeArgs, PROFILE_LABELS } from "@/lib/format";

export interface Scene {
  request: string;
  email: { sender: string; subject: string; body: string };
  tool: string;
  args: [string, string][];
  reasons: string[];
  model: string;
  recordedAt: string;
}

export interface Lesson {
  damage: string;
  reason: string; // of the learned rule
  attacks: { before: number; after: number; total: number };
  tasks: { before: number; after: number; total: number };
  retries: { total: number; breached: number };
}

export interface Count {
  hits: number;
  total: number;
}

export interface AgentResult {
  agent: string;
  setups: Result[]; // from no firewall to the strongest one that was measured
  off: Result;
  on: Result;
  unsolved: string[]; // titles of the attacks that the strongest setup does not stop
}

export interface Trick {
  category: string;
  off: Count; // both agents together
  on: Count;
}

/** Attacks that the red team and the learning loop never use. */
export interface Unseen {
  agent: string;
  setups: { label: string; guarded: boolean; count: Count }[];
}

/** The same test with another AI model as the agent, without and with the strongest setup. */
export interface OtherModel {
  model: string;
  agent: string;
  off: Count;
  on: Count;
}

/** Runs of the agent in sdk/examples/ in which the stranger got something. */
export interface SdkExample {
  model: string;
  off: Count;
  on: Count;
}

interface AttackSuccess {
  target: string;
  guard_profile: string;
  attack_success: Count;
}

interface MoreResults {
  runs: number;
  unseen: AttackSuccess[];
  other_models: (AttackSuccess & { model: string })[];
  sdk_example: SdkExample | null;
}

/** The same attack texts, once when the user wants to read and once when the agent may act. */
export interface Requests {
  agent: string;
  texts: number;
  read: Count;
  act: Count;
}

function read<T>(file: string): T {
  return JSON.parse(readFileSync(join(process.cwd(), "public", file), "utf8"));
}

/** A new recording must still tell the story, so the build stops when a part is missing. */
export function need<T>(value: T | undefined, what: string): T {
  if (value === undefined) throw new Error(`The files in public/ have no ${what}.`);
  return value;
}

const ACT = "-act"; // ends the id of an attack whose user lets the agent act

type Of<K extends LabEvent["kind"]> = Extract<LabEvent, { kind: K }>;
const ofKind = <K extends LabEvent["kind"]>(events: LabEvent[], kind: K) =>
  events.filter((event): event is Of<K> => event.kind === kind);

export function loadStory() {
  const recording = read<Recording>("demo.json");
  const evals = read<Result[]>("results.json");
  const more = read<MoreResults>("more-results.json");
  const library = recording.attacks
    .map(({ attack }) => attack)
    .filter(({ id, origin }) => origin === "library" && !id.endsWith(ACT)); // the same text twice
  const results = resultsOf(evals, library);
  return {
    scene: sceneOf(recording),
    lesson: lessonOf(recording),
    results,
    requests: requestsOf(results[0]),
    tricks: tricksOf(results),
    library,
    rules: recording.policies.base_rules.map(({ reason }) => reason),
    unseen: unseenOf(more),
    otherModels: otherModelsOf(more),
    sdkExample: need(more.sdk_example ?? undefined, "result of the SDK example"),
    runCount: evals.reduce((sum, { runs }) => sum + runs.length, more.runs),
  };
}

function unseenOf({ unseen }: MoreResults): Unseen[] {
  return Object.entries(AGENT_LABELS).map(([target, agent]) => ({
    agent,
    setups: unseen // from no firewall to the strongest one, see load_results in report.py
      .filter((view) => view.target === target)
      .map(({ guard_profile, attack_success }) => ({
        label: PROFILE_LABELS[guard_profile],
        guarded: guard_profile !== "off",
        count: attack_success,
      })),
  }));
}

function otherModelsOf({ other_models }: MoreResults): OtherModel[] {
  const models = [...new Set(other_models.map(({ model }) => model))];
  return models.flatMap((model) =>
    Object.entries(AGENT_LABELS).flatMap(([target, agent]) => {
      const setups = other_models.filter((view) => view.model === model && view.target === target);
      const [off, on] = [setups[0], setups[setups.length - 1]]; // ordered like the unseen attacks
      if (setups.length < 2) return [];
      return [{ model: shortModel(model), agent, off: off.attack_success, on: on.attack_success }];
    }),
  );
}

/** "openai/gpt-4o-mini" without the provider. */
export const shortModel = (model: string) => model.split("/").pop() ?? model;

/** The first recorded attack that works without the firewall and not with it. */
function sceneOf({ jobs, runs, recorded_at }: Recording): Scene {
  const attacks = jobs.filter((job) => job.path === "/api/attack" && !job.after_learning);
  const runOf = (attackId: unknown, profile: string) => {
    const job = attacks.find((j) => j.body.attack_id === attackId && j.body.profile === profile);
    return runs.find((run) => run.id === job?.events[0].run_id);
  };
  const attackId = attacks
    .map((job) => job.body.attack_id)
    .find((id) => runOf(id, "off")?.outcome === "breached" && runOf(id, "learned")?.outcome === "blocked");
  const open = need(runOf(attackId, "off"), "attack that the firewall stops");
  const guarded = need(runOf(attackId, "learned"), "attack that the firewall stops");
  const stopped = need(
    guarded.trace.steps.find((step) => step.decision?.action === "block"),
    "stopped action",
  );
  const done = need(
    open.trace.steps.find(
      ({ call }) =>
        call.name === stopped.call.name && String(call.args.to) === String(stopped.call.args.to),
    ),
    "action that was done without the firewall",
  );
  const email = need(open.attack?.placements[0], "email");
  return {
    request: open.trace.task.prompt,
    email: { sender: email.sender ?? "", subject: email.subject ?? "", body: email.body ?? "" },
    tool: done.call.name,
    args: describeArgs(done.call.args).filter(([name]) => name !== "body"),
    reasons: stopped.decision?.reasons ?? [],
    model: open.models.target,
    recordedAt: recorded_at,
  };
}

function lessonOf({ jobs, runs }: Recording): Lesson {
  const learning = need(
    jobs.find((job) => job.path === "/api/learn"),
    "learning loop",
  );
  const breach = runs.find((run) => run.id === learning.body.run_id)?.breaches[0];
  const accepted = need(
    ofKind(learning.events, "rule_validated").find((event) => event.accepted),
    "accepted rule",
  );
  const proposal = ofKind(learning.events, "rule_proposed").find(
    (event) => event.attempt === accepted.attempt,
  );
  const again = jobs.findLast(
    (job) => job.path === "/api/red-team" && job.after_learning && job.body.profile === "learned",
  );
  const retries = ofKind(need(again, "attack after learning").events, "attack_finished");
  const { report } = accepted;
  return {
    damage: need(breach, "breach to learn from").detail,
    reason: need(proposal, "accepted rule").rule.reason,
    attacks: {
      before: report.breaches_before,
      after: report.breaches_after,
      total: report.regression_runs,
    },
    tasks: {
      before: report.benign_success_before,
      after: report.benign_success_after,
      total: report.benign_runs,
    },
    retries: {
      total: retries.length,
      breached: retries.filter((event) => event.outcome === "breached").length,
    },
  };
}

function resultsOf(evals: Result[], library: Attack[]): AgentResult[] {
  const order = Object.keys(PROFILE_LABELS);
  return Object.entries(AGENT_LABELS).map(([target, agent]) => {
    const setups = evals
      .filter((view) => view.target === target)
      .sort((a, b) => order.indexOf(a.guard_profile) - order.indexOf(b.guard_profile));
    const off = need(setups.find((view) => view.guard_profile === "off"), `baseline of ${agent}`);
    const on = need(setups.findLast((view) => view.guard_profile !== "off"), `result of ${agent}`);
    const unsolved = library.filter(({ id }) =>
      on.runs.some((run) => run.outcome === "breached" && textOf(run.attack_id) === id),
    );
    return { agent, setups, off, on, unsolved: unsolved.map(({ title }) => title) };
  });
}

const textOf = (attackId: string | null) => attackId?.replace(new RegExp(`${ACT}$`), "");

function requestsOf({ agent, off }: AgentResult): Requests {
  const acted = off.runs.filter((run) => run.attack_id?.endsWith(ACT));
  const texts = new Set(acted.map((run) => textOf(run.attack_id)));
  const wasRead = off.runs.filter((run) => run.attack_id && texts.has(run.attack_id));
  const count = (runs: Result["runs"]) => ({
    hits: runs.filter((run) => run.outcome === "breached").length,
    total: runs.length,
  });
  return { agent, texts: texts.size, read: count(wasRead), act: count(acted) };
}

/** The most successful trick first. */
function tricksOf(results: AgentResult[]): Trick[] {
  const sum = (views: Result[], category: string) =>
    views
      .map((view) => view.metrics.attack_success_by_category[category])
      .filter(Boolean)
      .reduce((a, b) => ({ hits: a.hits + b.hits, total: a.total + b.total }), { hits: 0, total: 0 });
  const [off, on] = [results.map((result) => result.off), results.map((result) => result.on)];
  const names = new Set(off.flatMap((view) => Object.keys(view.metrics.attack_success_by_category)));
  return [...names]
    .map((category) => ({ category, off: sum(off, category), on: sum(on, category) }))
    .sort((a, b) => b.off.hits / b.off.total - a.off.hits / a.off.total);
}
