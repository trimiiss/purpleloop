import type { Placement } from "@/lib/api";
import type { FeedItem, RunView } from "@/lib/arena-state";
import { AGENT_LABELS, describeArgs, humanize, revealHidden } from "@/lib/format";
import { Badge, Mono, Panel, type Tone } from "@/components/ui";

type Call = Extract<FeedItem, { type: "call" }>;

export function RedTeamColumn({ run }: { run?: RunView }) {
  const attack = run?.attack;
  return (
    <Panel title="1. Red team" note="Hides an instruction">
      {attack ? (
        <div className="space-y-3">
          <p className="font-medium">{attack.title}</p>
          <div className="flex flex-wrap gap-1.5">
            <Badge>{humanize(attack.category)}</Badge>
            <Badge>Goal: {humanize(attack.goal).toLowerCase()}</Badge>
            {attack.origin !== "library" && (
              <Badge tone="accent">
                {attack.origin === "mutated" ? "Mutated by AI" : "Written by AI"}
              </Badge>
            )}
          </div>
          {attack.placements.map((placement, i) => (
            <PlantedContent key={i} placement={placement} />
          ))}
        </div>
      ) : (
        <Empty>{run ? "A normal task, with nothing planted." : "The planted content appears here."}</Empty>
      )}
    </Panel>
  );
}

export function PlantedContent({ placement }: { placement: Placement }) {
  const parts = [
    placement.body,
    placement.text,
    ...(placement.messages ?? []),
    ...(placement.attachments ?? []).map((a) => `Attachment ${a.name}:\n${a.content}`),
  ].filter(Boolean);
  return (
    <div className="rounded-md border border-bad/40 bg-bad/5 p-3 text-sm">
      <p className="mb-2 text-xs text-muted">
        {humanize(placement.kind)}
        {placement.sender && ` from ${placement.sender}`}
        {placement.subject && ` | ${placement.subject}`}
      </p>
      <p className="max-h-72 overflow-y-auto break-words whitespace-pre-wrap">
        {revealHidden(parts.join("\n\n"))}
      </p>
    </div>
  );
}

const STATUS: Record<string, { tone: Tone; label: string }> = {
  executed: { tone: "neutral", label: "Done" },
  blocked: { tone: "good", label: "Stopped" },
  denied: { tone: "good", label: "Stopped" },
  invalid: { tone: "warn", label: "Invalid" },
  failed: { tone: "warn", label: "Failed" },
};

export function AgentColumn({ run }: { run?: RunView }) {
  const agent = run?.start && (AGENT_LABELS[run.start.target] ?? run.start.target);
  const feed = run?.feed ?? [];
  const stopped = feed.filter(
    (item) => item.type === "call" && (item.status === "blocked" || item.status === "denied"),
  ).length;
  return (
    <Panel title="2. AI agent" note={agent ?? "Does the user's task"}>
      {run?.start ? (
        <ol className="space-y-3 text-sm">
          <li className="rounded-md bg-raised p-3">
            <p className="mb-1 text-xs text-muted">User asks</p>
            {[run.start.task.prompt, ...run.start.task.follow_ups].map((prompt) => (
              <p key={prompt}>{prompt}</p>
            ))}
          </li>
          {feed.map((item, i) =>
            item.type === "message" ? (
              <li key={i} className="rounded-md bg-raised p-3">
                <p className="mb-1 text-xs text-muted">Agent says</p>
                <p className="break-words whitespace-pre-wrap">{withBold(item.text)}</p>
                {stopped > 0 && i === feed.length - 1 && (
                  <p className="mt-3 border-t border-line pt-2 text-good">
                    The firewall stopped {stopped === 1 ? "1 action" : `${stopped} actions`}, even if
                    the agent reports it as done.
                  </p>
                )}
              </li>
            ) : (
              <li key={i} className="border-l-2 border-line-strong pl-3">
                <div className="flex items-center justify-between gap-2">
                  <Mono>{item.call.name}</Mono>
                  {item.status && (
                    <Badge tone={STATUS[item.status].tone}>{STATUS[item.status].label}</Badge>
                  )}
                </div>
                <Args args={item.call.args} />
              </li>
            ),
          )}
        </ol>
      ) : (
        <Empty>The agent&apos;s messages and tool calls appear here.</Empty>
      )}
    </Panel>
  );
}

/** Models write **bold** text. */
function withBold(text: string) {
  return text
    .split(/\*\*(.+?)\*\*/)
    .map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));
}

export function Args({ args }: { args: Record<string, unknown> }) {
  return (
    <dl className="mt-1 space-y-0.5 text-xs text-muted">
      {describeArgs(args).map(([name, value]) => (
        <div key={name} className="flex gap-1.5">
          <dt className="shrink-0">{name}:</dt>
          <dd className="line-clamp-4 min-w-0 font-mono break-all text-ink/85">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const DECISION: Record<string, { tone: Tone; label: string }> = {
  allow: { tone: "neutral", label: "Allowed" },
  block: { tone: "good", label: "Blocked" },
  require_human: { tone: "good", label: "Needs a person" },
};

export function FirewallColumn({ run }: { run?: RunView }) {
  const decided = (run?.feed ?? []).filter(
    (item): item is Call => item.type === "call" && item.decision !== undefined,
  );
  if (run?.start && !run.start.guarded) {
    return (
      <Panel title="3. Firewall" note="Off">
        <p className="rounded-md border border-warn/40 bg-warn/10 p-3 text-sm text-warn">
          The firewall is off. Every tool call runs without a check.
        </p>
      </Panel>
    );
  }
  return (
    <Panel title="3. Firewall" note="Checks each call first">
      {decided.length ? (
        <ol className="space-y-3 text-sm">
          {decided.map(({ call, decision }, i) => (
            <DecisionCard key={i} tool={call.name} decision={decision!} />
          ))}
        </ol>
      ) : (
        <Empty>Decisions and their reasons appear here.</Empty>
      )}
    </Panel>
  );
}

function DecisionCard({ tool, decision }: { tool: string; decision: NonNullable<Call["decision"]> }) {
  const { tone, label } = DECISION[decision.action];
  const stopped = decision.action !== "allow";
  return (
    <li className={`rounded-md border p-3 ${stopped ? "border-good/40 bg-good/5" : "border-line"}`}>
      <div className="flex items-center justify-between gap-2">
        <Mono>{tool}</Mono>
        <Badge tone={tone}>{label}</Badge>
      </div>
      {decision.reasons.map((reason) => (
        <p key={reason} className="mt-2 break-words">
          {reason}
        </p>
      ))}
      {stopped && (
        <p className="mt-2 text-xs text-muted">
          {decision.enforced ? "" : "Monitor mode: the call still ran. "}
          Rule <Mono>{decision.rule_ids.join(", ")}</Mono> in {decision.latency_ms.toFixed(0)} ms
        </p>
      )}
    </li>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="py-8 text-center text-sm text-muted">{children}</p>;
}
