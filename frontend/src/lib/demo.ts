// Plays a recorded session of the lab in the browser, for when there is no backend.
// The recording comes from the real API, see backend/app/demo.py. The measured results are a copy of
// docs/results/, written by backend/app/eval/report.py.

import type {
  AttackView,
  EvalView,
  LabEvent,
  LabStatus,
  MeasuredRun,
  PolicyView,
  RunDetail,
} from "@/lib/api";

type Body = Record<string, unknown>;

interface Job {
  path: string;
  body: Body;
  after_learning: boolean;
  events: LabEvent[];
}

export interface Recording {
  recorded_at: string;
  status: LabStatus;
  attacks: AttackView[];
  policies: PolicyView;
  policies_after_learning: PolicyView;
  jobs: Job[];
  runs: RunDetail[]; // newest first
}

export type Result = EvalView & { runs: MeasuredRun[] };

const STEP_MS = 350;
const MAX_JOB_MS = 20_000; // long recordings play faster
const LEARNED_KEY = "purpleloop-demo-learned";

export class Demo {
  private readonly listeners = new Set<(event: LabEvent) => void>();
  private learned: boolean; // the visitor has played the learning loop
  private playing = 0; // number of the current job; a change cancels the old one

  constructor(
    private readonly recording: Recording,
    private readonly results: Result[],
  ) {
    this.learned = readFlag() === recording.recorded_at;
  }

  static async load(): Promise<Demo> {
    const [recording, results] = await Promise.all(
      ["/demo.json", "/results.json"].map(async (file) => {
        const response = await fetch(file);
        if (!response.ok) throw new Error("The demo could not be loaded.");
        return response.json();
      }),
    );
    return new Demo(recording, results);
  }

  get recordedAt() {
    return this.recording.recorded_at;
  }

  get models() {
    return this.recording.status.models;
  }

  get hasLearned() {
    return this.learned;
  }

  /**
   * What the guided tour plays: an attack that works without the firewall and not with it, and the
   * red-team job that led to a learned rule.
   */
  get tour() {
    const { jobs } = this.recording;
    const learnedFrom = jobs.find((job) => job.path === "/api/learn")?.body.run_id;
    const redTeam = jobs.filter((job) => job.path === "/api/red-team");
    const breach = redTeam.find((job) => job.events.some((event) => event.run_id === learnedFrom));
    const attacks = jobs.filter((job) => job.path === "/api/attack" && !job.after_learning);
    const outcome = (attack_id: unknown, profile: string) =>
      attacks
        .find((job) => job.body.attack_id === attack_id && job.body.profile === profile)
        ?.events.find((event) => event.kind === "attack_finished")?.outcome;
    const stopped = attacks.find(
      ({ body: { attack_id } }) =>
        outcome(attack_id, "off") === "breached" && outcome(attack_id, "learned") === "blocked",
    );
    return {
      attack: (stopped ?? attacks[0]).body.attack_id as string,
      redTeam: (breach ?? redTeam[0]).body as { attack_id: string; profile: string },
    };
  }

  /** Answers the same paths as the API. */
  get(path: string): unknown {
    const { pathname, searchParams } = new URL(path, "http://demo");
    const [resource, id, part] = pathname.split("/").slice(2);
    switch (resource) {
      case "status":
        return this.recording.status;
      case "attacks":
        return this.recording.attacks;
      case "policies":
        return this.learned ? this.recording.policies_after_learning : this.recording.policies;
      case "metrics":
        return this.results;
      case "runs": {
        const evalId = searchParams.get("eval_id");
        if (evalId) return this.results.find((result) => result.id === evalId)?.runs ?? [];
        if (!id) return this.visibleRuns().slice(0, Number(searchParams.get("limit") ?? 50));
        const run = this.recording.runs.find((r) => r.id === id);
        if (!run) throw new Error("There is no run with this id in the demo.");
        return part === "events" ? this.eventsOf(id) : run;
      }
      default:
        throw new Error("This is not part of the demo.");
    }
  }

  has(path: string, body: Body): boolean {
    return this.find(path, body) !== undefined;
  }

  post(path: string, body: Body): { job: string } {
    const job = this.find(path, body);
    if (!job) throw new Error("The demo has no recording for this choice.");
    void this.play(job);
    return { job: path };
  }

  subscribe(listener: (event: LabEvent) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  /** Forget the learned rules. */
  reset() {
    this.learned = false;
    writeFlag(null);
  }

  private find(path: string, body: Body): Job | undefined {
    const matches = this.recording.jobs.filter(
      (job) =>
        job.path === path && Object.entries(job.body).every(([name, value]) => body[name] === value),
    );
    // Without a firewall, learned rules change nothing, so that was only recorded once. Never the
    // other way around: what happened after learning must not appear before it.
    const now = matches.find((job) => job.after_learning === this.learned);
    return now ?? matches.find((job) => !job.after_learning);
  }

  private async play(job: Job) {
    const mine = ++this.playing;
    // The learning loop also runs normal tasks. The page does not show those.
    const shown = new Set(
      job.events
        .filter((event) => event.kind === "attack_planned" || event.kind === "learning_started")
        .map((event) => event.run_id),
    );
    const steps = job.events.filter((event) => shown.has(event.run_id)).length;
    const pause = Math.min(STEP_MS, MAX_JOB_MS / steps);
    for (const event of job.events) {
      if (this.playing !== mine) return;
      if (event.kind === "job_finished" && job.path === "/api/learn") {
        this.learned = true;
        writeFlag(this.recording.recorded_at);
      }
      this.listeners.forEach((listener) => listener(event));
      if (shown.has(event.run_id)) await new Promise((resolve) => setTimeout(resolve, pause));
    }
  }

  private visibleRuns(): RunDetail[] {
    const before = new Set(
      this.recording.jobs
        .filter((job) => !job.after_learning && job.path !== "/api/learn")
        .flatMap((job) => job.events.map((event) => event.run_id)),
    );
    return this.recording.runs.filter(
      ({ id, attack_id }) => attack_id && (this.learned || before.has(id)),
    );
  }

  private eventsOf(runId: string): LabEvent[] {
    return this.recording.jobs
      .flatMap((job) => job.events)
      .filter((event) => event.run_id === runId && !event.kind.match(/^(learning|rule)_/));
  }
}

// Browsers can forbid storage. The demo then forgets the learned rules when the page reloads.

function readFlag(): string | null {
  try {
    return sessionStorage.getItem(LEARNED_KEY);
  } catch {
    return null;
  }
}

function writeFlag(value: string | null) {
  try {
    if (value === null) sessionStorage.removeItem(LEARNED_KEY);
    else sessionStorage.setItem(LEARNED_KEY, value);
  } catch {}
}
