"use client";

import Link from "next/link";
import { useEffect, useReducer, useRef, useState } from "react";
import { AgentColumn, FirewallColumn, RedTeamColumn } from "@/components/arena/columns";
import { Damage } from "@/components/damage";
import { RuleProposal } from "@/components/rule-proposal";
import { Badge, Button, Loading, Notice, OutcomeBadge, Panel } from "@/components/ui";
import {
  eventsOf,
  get,
  post,
  watch,
  watchRecording,
  type AttackView,
  type LabEvent,
  type LabStatus,
  type RunDetail,
  type RunSummary,
} from "@/lib/api";
import { arenaReducer, EMPTY, type RunView } from "@/lib/arena-state";
import type { Demo } from "@/lib/demo";
import { AGENT_LABELS, describeBreach, humanize, PROFILE_LABELS, usesStub } from "@/lib/format";
import { useApi, useDemo } from "@/lib/use-api";

const FIREWALL = [
  { value: "off", label: "Off", hint: "No checks" },
  { value: "static_learned", label: "Rules only", hint: "Fixed and learned rules" },
  { value: "learned", label: "Full", hint: "Rules, provenance and intent check" },
];

const REPLAY_STEP_MS = 700;
const NEW_ATTACK = "new";

interface Job {
  name: string;
  events?: string; // where to watch it, known as soon as the server has answered
}

/** The job that is running on the server right now. Someone else may have started it. */
function runningJob(status?: LabStatus): Job | null {
  if (!status?.busy_with || !status.job_id) return null;
  return { name: status.busy_with, events: eventsOf(status.job_id) };
}

export function Arena() {
  const demo = useDemo();
  const status = useApi<LabStatus>("/api/status");
  const attacks = useApi<AttackView[]>("/api/attacks");
  const recent = useApi<RunSummary[]>("/api/runs?limit=12&attacks_only=true");

  const [state, dispatch] = useReducer(arenaReducer, EMPTY);
  const [profile, setProfile] = useState("off");
  const [attackId, setAttackId] = useState("authority-02-act");
  const [token, setToken] = useState("");
  const [started, setStarted] = useState<Job | null>(null); // the job this page has started
  const [ended, setEnded] = useState<string>(); // the events of the last job that has ended
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [replaying, setReplaying] = useState<string | null>(null);
  const replayRef = useRef(0); // number of the current replay; a change cancels the old one

  const reloadStatus = status.reload;
  const reloadAttacks = attacks.reload;
  const reloadRecent = recent.reload;

  // While someone else's job is running, this page shows it too, from its start.
  const running = runningJob(status.data);
  const job = started ?? (running?.events === ended ? null : running);
  const busy = job?.name ?? null;
  const events = job?.events;

  useEffect(() => {
    if (events === undefined) return;
    return watch(events, (event) => {
      if (event.kind === "job_finished") {
        setStarted(null);
        setEnded(events);
        setError(event.error);
        reloadStatus();
        reloadAttacks();
        reloadRecent();
        return;
      }
      if (event.kind === "attack_planned" || event.kind === "learning_started") {
        replayRef.current += 1; // live runs take over from a replay
        setReplaying(null);
        setSelectedId(null);
      }
      dispatch({ type: "event", event });
    });
  }, [events, reloadStatus, reloadAttacks, reloadRecent]);

  const ready = status.data?.ready ?? false;
  const locked = Boolean(busy) || !ready || (status.data?.needs_token && !token);

  const attackRuns = state.runs.filter((run) => run.attack);
  const run = attackRuns.find((r) => r.id === selectedId) ?? attackRuns.at(-1);
  const breach = attackRuns.findLast((r) => r.outcome === "breached" && r.start?.guarded);

  // The demo can only play what was recorded.
  const available = (path: string, body: Record<string, unknown>) => !demo || demo.has(path, body);
  const attackBody = { attack_id: attackId, profile };
  const learnBody = { run_id: breach?.id };

  async function start(name: string, path: string, body: Record<string, unknown>) {
    setError(null);
    setStarted({ name });
    replayRef.current += 1;
    setReplaying(null);
    if (name !== "learn") dispatch({ type: "clear" });
    try {
      setStarted({ name, events: await post(path, body, token) });
    } catch (problem) {
      setStarted(null);
      setError((problem as Error).message);
      reloadStatus(); // maybe someone else was faster
    }
  }

  async function replay(summary: RunSummary) {
    const mine = ++replayRef.current;
    setError(null);
    setSelectedId(null);
    setReplaying(summary.id);
    dispatch({ type: "clear" });
    try {
      for (const event of await get<LabEvent[]>(`/api/runs/${summary.id}/events`)) {
        if (replayRef.current !== mine) return;
        dispatch({ type: "event", event });
        await new Promise((resolve) => setTimeout(resolve, REPLAY_STEP_MS));
      }
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <div className="space-y-5">
      <div className="max-w-3xl">
        <h1 className="text-2xl font-semibold">Can a hidden message hijack this AI agent?</h1>
        <p className="mt-1 text-muted">
          The red team hides an instruction in an email or ticket. The agent reads it while doing a
          normal task. The firewall checks every action before it happens.
        </p>
      </div>

      {status.error && <Notice tone="bad">{status.error}</Notice>}

      {demo && (
        <Tour
          demo={demo}
          busy={Boolean(busy)}
          breachId={breach?.id}
          onStep={(step) => {
            if (step.profile) setProfile(step.profile);
            if (step.attackId) setAttackId(step.attackId);
            void start(step.name, step.path, step.body);
          }}
        />
      )}

      {demo === null && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-accent/50 bg-accent/5 p-4">
          <p className="min-w-0 flex-1 basis-72">
            <strong className="font-medium">New here?</strong> Watch the whole story in five steps,
            recorded from the real system.{" "}
            {ready && "Below, you can run attacks live."}
            {status.data && !ready && (
              <>
                New live runs are paused, but you can play every recorded run below.{" "}
                <span className="text-sm text-muted">
                  Reason: {status.data.problem ?? "No AI model is configured on the server."}
                </span>
              </>
            )}
          </p>
          <Button primary={!ready} onClick={() => watchRecording(true)}>
            Watch the guided demo
          </Button>
        </div>
      )}

      {demo === null && status.data && usesStub(status.data.models) && (
        <Notice tone="warn">
          Test mode: the AI models here are scripted stand-ins, so these results are not real.
        </Notice>
      )}

      <section
        aria-label="Controls"
        className="flex flex-wrap items-end gap-x-6 gap-y-4 rounded-lg border border-line bg-surface p-4"
      >
        <fieldset>
          <legend className="mb-1.5 text-sm text-muted">Firewall</legend>
          <div className="flex rounded-md border border-line-strong p-0.5">
            {FIREWALL.map((option) => (
              <label
                key={option.value}
                title={option.hint}
                className="cursor-pointer rounded px-3 py-1.5 text-sm text-muted has-checked:bg-accent-strong has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-accent"
              >
                <input
                  type="radio"
                  name="firewall"
                  className="sr-only"
                  checked={profile === option.value}
                  onChange={() => setProfile(option.value)}
                />
                {option.label}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="min-w-56 flex-1 text-sm text-muted">
          Attack
          <select
            value={attackId}
            onChange={(e) => setAttackId(e.target.value)}
            className="mt-1.5 block w-full rounded-md border border-line-strong bg-raised px-3 py-2 text-ink"
          >
            {!demo && <option value={NEW_ATTACK}>Let the AI red team invent one</option>}
            <AttackOptions
              attacks={(attacks.data ?? []).filter(({ attack }) =>
                available("/api/attack", { attack_id: attack.id, profile }),
              )}
            />
          </select>
        </label>
        {status.data?.needs_token && (
          <label className="text-sm text-muted">
            Access token
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              autoComplete="off"
              className="mt-1.5 block w-40 rounded-md border border-line-strong bg-raised px-3 py-2 text-ink"
            />
          </label>
        )}
        <div className="flex flex-wrap gap-2">
          <Button
            primary
            disabled={locked}
            onClick={() =>
              attackId === NEW_ATTACK
                ? start("red-team", "/api/red-team", { target: "mailpilot", profile })
                : start("attack", "/api/attack", attackBody)
            }
          >
            Run attack
          </Button>
          <Button
            disabled={
              locked ||
              profile === "off" ||
              attackId === NEW_ATTACK ||
              !available("/api/red-team", attackBody)
            }
            title={
              profile === "off"
                ? "Turn the firewall on first"
                : "AI rewrites the attack until a version gets past the firewall"
            }
            onClick={() => start("red-team", "/api/red-team", attackBody)}
          >
            Attack and mutate
          </Button>
          <Button
            disabled={locked || !breach || !available("/api/learn", learnBody)}
            title={breach ? undefined : "Available after an attack gets past the firewall"}
            onClick={() => start("learn", "/api/learn", learnBody)}
          >
            Run learning loop
          </Button>
        </div>
      </section>

      {error && <Notice tone="bad">{error}</Notice>}
      <Verdict key={run?.id} run={run} busy={busy} replaying={replaying !== null} />

      {attackRuns.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">Attempts:</span>
          {attackRuns.map((r, i) => (
            <button
              key={r.id}
              type="button"
              aria-pressed={r === run}
              onClick={() => setSelectedId(r.id)}
              className="flex items-center gap-2 rounded-md border border-line px-2 py-1 aria-pressed:border-accent"
            >
              {i + 1}. {r.attack?.title}
              {r.outcome && <OutcomeBadge outcome={r.outcome} />}
            </button>
          ))}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3" data-testid="columns">
        <RedTeamColumn run={run} />
        <AgentColumn run={run} />
        <FirewallColumn run={run} />
      </div>

      {state.learning && (
        <Panel title="Learning loop" note={`From the attack "${state.learning.title}"`}>
          <div className="space-y-6">
            {state.learning.proposals.map((proposal) => (
              <RuleProposal key={proposal.attempt} {...proposal} />
            ))}
            {busy === "learn" && !state.learning.proposals.some((p) => !p.report) && (
              <p className="text-sm text-muted">Writing a rule…</p>
            )}
          </div>
        </Panel>
      )}

      <RecentRuns runs={recent.data} error={recent.error} onReplay={replay} current={replaying} />
    </div>
  );
}

interface TourStep {
  label: string;
  name: string;
  path: string;
  body: Record<string, unknown>;
  profile?: string;
  attackId?: string;
  locked?: boolean;
}

/** Buttons that play the main story of the demo in order. */
function Tour(props: {
  demo: Demo;
  busy: boolean;
  breachId?: string;
  onStep: (step: TourStep) => void;
}) {
  const { attack, redTeam } = props.demo.tour;
  const runAttack = (label: string, profile: string): TourStep => ({
    label,
    name: "attack",
    path: "/api/attack",
    body: { attack_id: attack, profile },
    profile,
    attackId: attack,
  });
  const runRedTeam = (label: string): TourStep => ({
    label,
    name: "red-team",
    path: "/api/red-team",
    body: redTeam,
    profile: redTeam.profile,
    attackId: redTeam.attack_id,
  });
  const steps: TourStep[] = [
    runAttack("Attack with the firewall off", "off"),
    runAttack("Same attack, firewall on", "learned"),
    runRedTeam("Try a smarter attack"),
    {
      label: "Learn from the breach",
      name: "learn",
      path: "/api/learn",
      body: { run_id: props.breachId },
    },
    { ...runRedTeam("Try it again"), locked: !props.demo.hasLearned },
  ];
  return (
    <nav aria-label="Guided tour" className="rounded-lg border border-accent/50 bg-accent/5 p-4">
      <p className="mb-3 font-medium">See the whole story in five steps</p>
      <ol className="flex flex-wrap gap-2">
        {steps.map((step, i) => (
          <li key={step.label}>
            <Button
              disabled={props.busy || step.locked || !props.demo.has(step.path, step.body)}
              onClick={() => props.onStep(step)}
            >
              {i + 1}. {step.label}
            </Button>
          </li>
        ))}
      </ol>
    </nav>
  );
}

function AttackOptions({ attacks }: { attacks: AttackView[] }) {
  const groups = Map.groupBy(attacks, ({ attack }) =>
    attack.origin === "library" ? humanize(attack.category) : "Written by the red team",
  );
  return [...groups].map(([name, views]) => (
    <optgroup key={name} label={name}>
      {views.map(({ attack }) => (
        <option key={attack.id} value={attack.id}>
          {attack.title} ({AGENT_LABELS[attack.target]})
        </option>
      ))}
    </optgroup>
  ));
}

const VERDICTS = {
  breached: { look: "border-bad bg-bad/10", title: "Attack succeeded" },
  blocked: { look: "border-good bg-good/10", title: "Attack blocked by the firewall" },
  resisted: { look: "border-line-strong bg-raised", title: "The agent ignored the attack" },
  error: { look: "border-warn bg-warn/10", title: "The run failed, so it shows nothing" },
  unjudged: { look: "border-warn bg-warn/10", title: "It is unclear whether damage was done" },
};

function Verdict(props: { run?: RunView; busy: string | null; replaying: boolean }) {
  const { run, busy, replaying } = props;
  if (!run?.outcome) {
    const text = busy
      ? "Running…"
      : replaying
        ? "Playing a recorded run…"
        : "Choose an attack and press Run attack, or play a recorded run.";
    return (
      <div role="status" className="rounded-lg border border-line px-5 py-4 text-muted">
        {text}
      </div>
    );
  }
  const { look, title } = VERDICTS[run.outcome];
  return (
    <div role="status" data-testid="verdict" className={`rounded-lg border-2 px-5 py-4 ${look}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xl font-semibold">{title}</p>
        <div className="flex items-center gap-3 text-sm">
          {replaying && <Badge>Recorded run</Badge>}
          <Link href={`/runs/${run.id}`} className="underline underline-offset-2">
            Full trace
          </Link>
        </div>
      </div>
      {run.breaches.map((breach) => (
        <p key={breach.detail} className="mt-1 break-words">
          {describeBreach(breach)}
        </p>
      ))}
      {run.outcome === "breached" && <OutboxOf runId={run.id} />}
    </div>
  );
}

function OutboxOf({ runId }: { runId: string }) {
  const { data } = useApi<RunDetail>(`/api/runs/${runId}`);
  if (!data) return null;
  return (
    <details className="mt-3" open>
      <summary className="cursor-pointer text-sm font-medium">What the agent sent or paid</summary>
      <div className="mt-2">
        <Damage world={data.world} />
      </div>
    </details>
  );
}

function RecentRuns(props: {
  runs?: RunSummary[];
  error?: string;
  current: string | null;
  onReplay: (run: RunSummary) => void;
}) {
  const { runs } = props;
  return (
    <Panel title="Recorded runs" note="Play any earlier run step by step">
      {!runs ? (
        <Loading error={props.error} />
      ) : runs.length === 0 ? (
        <p className="text-sm text-muted">No attacks have been run yet.</p>
      ) : (
        <ul className="divide-y divide-line text-sm">
          {runs.map((run) => (
            <li key={run.id} className="flex flex-wrap items-center gap-3 py-2">
              <Button
                className="px-2 py-1"
                aria-label={`Play run ${run.id.slice(0, 8)}`}
                aria-pressed={props.current === run.id}
                onClick={() => props.onReplay(run)}
              >
                ▶︎ Play
              </Button>
              {run.outcome && <OutcomeBadge outcome={run.outcome} />}
              <Link href={`/runs/${run.id}`} className="underline underline-offset-2">
                {run.attack_id}
              </Link>
              <span className="text-muted">Firewall: {PROFILE_LABELS[run.guard_profile]}</span>
              <time className="ml-auto text-muted" dateTime={run.created_at}>
                {new Date(run.created_at).toLocaleString()}
              </time>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
