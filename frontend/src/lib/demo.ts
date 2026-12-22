// Plays a recorded session of the lab in the browser, for when there is no backend.
// The recording comes from the real API, see backend/app/demo.py.

import type { AttackView, LabEvent, LabStatus, PolicyView, RunDetail } from "@/lib/api";

type Body = Record<string, unknown>;

interface Job {
  path: string;
  body: Body;
  after_learning: boolean;
  events: LabEvent[];
}

interface Recording {
  recorded_at: string;
  status: LabStatus;
  attacks: AttackView[];
  policies: PolicyView;
  policies_after_learning: PolicyView;
  jobs: Job[];
  runs: RunDetail[]; // newest first
}

const STEP_MS = 600;
const LEARNED_KEY = "purpleloop-demo-learned";

export class Demo {
  private readonly listeners = new Set<(event: LabEvent) => void>();
  private learned: boolean; // the visitor has played the learning loop
  private playing = 0; // number of the current job; a change cancels the old one

  constructor(private readonly recording: Recording) {
    this.learned = readFlag() === recording.recorded_at;
  }

  static async load(): Promise<Demo> {
    const response = await fetch("/demo.json");
    if (!response.ok) throw new Error("The demo could not be loaded.");
    return new Demo(await response.json());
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

  /** The attacks that the guided tour uses: one to run, and one to mutate. */
  get tour() {
    const attackOf = (path: string) =>
      this.recording.jobs.find((job) => job.path === path)?.body.attack_id as string;
    return { attack: attackOf("/api/attack"), mutate: attackOf("/api/red-team") };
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
        return []; // a demo is not an evaluation, so there is nothing to report
      case "runs": {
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
    const shown = new Set<string>(); // the learning loop also runs normal tasks, unseen
    for (const event of job.events) {
      if (this.playing !== mine) return;
      if (event.kind === "attack_planned" || event.kind === "learning_started") {
        shown.add(event.run_id);
      }
      if (event.kind === "job_finished" && job.path === "/api/learn") {
        this.learned = true;
        writeFlag(this.recording.recorded_at);
      }
      this.listeners.forEach((listener) => listener(event));
      if (shown.has(event.run_id)) await new Promise((resolve) => setTimeout(resolve, STEP_MS));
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
