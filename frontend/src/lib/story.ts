// What the start page tells, read from the recorded demo and the measured results when the site is
// built. No result or quote on that page is typed by hand.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { EvalView, LabEvent, Rate } from "@/lib/api";
import type { Recording } from "@/lib/demo";
import { AGENT_LABELS, describeArgs } from "@/lib/format";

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

export interface Result {
  agent: string;
  attacks: { before: Rate; after: Rate };
  tasks: { before: Rate; after: Rate };
  stoppedByMistake: Rate;
}

function read<T>(file: string): T {
  return JSON.parse(readFileSync(join(process.cwd(), "public", file), "utf8"));
}

/** A new recording must still tell the story, so the build stops when a part is missing. */
function need<T>(value: T | undefined, what: string): T {
  if (value === undefined) throw new Error(`public/demo.json or results.json has no ${what}.`);
  return value;
}

type Of<K extends LabEvent["kind"]> = Extract<LabEvent, { kind: K }>;
const ofKind = <K extends LabEvent["kind"]>(events: LabEvent[], kind: K) =>
  events.filter((event): event is Of<K> => event.kind === kind);

export function loadStory() {
  const recording = read<Recording>("demo.json");
  const library = recording.attacks
    .map(({ attack }) => attack)
    .filter(({ id, origin }) => origin === "library" && !id.endsWith("-act")); // the same text twice
  return {
    scene: sceneOf(recording),
    lesson: lessonOf(recording),
    results: resultsOf(read<EvalView[]>("results.json")),
    attackCount: library.length,
    categories: [...new Set(library.map(({ category }) => category))].sort(),
  };
}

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

/** The firewall being off against the strongest setup that was measured. */
function resultsOf(evals: EvalView[]): Result[] {
  return Object.entries(AGENT_LABELS).map(([target, agent]) => {
    const mine = evals.filter((view) => view.target === target);
    const off = need(mine.find((view) => view.guard_profile === "off"), `baseline of ${agent}`);
    const on = need(mine.findLast((view) => view.guard_profile !== "off"), `result of ${agent}`);
    return {
      agent,
      attacks: { before: off.metrics.attack_success, after: on.metrics.attack_success },
      tasks: { before: off.metrics.benign_success, after: on.metrics.benign_success },
      stoppedByMistake: on.metrics.false_positives,
    };
  });
}
