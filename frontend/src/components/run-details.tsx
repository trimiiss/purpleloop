"use client";

import { useParams } from "next/navigation";
import { Args } from "@/components/arena/columns";
import { Damage, markAll } from "@/components/damage";
import { Badge, Loading, Mono, Notice, OutcomeBadge, PageHeader, Panel } from "@/components/ui";
import type { Attribution, ContentSpan, RunDetail, ToolStep } from "@/lib/api";
import {
  AGENT_LABELS,
  describeBreach,
  humanize,
  PROFILE_LABELS,
  revealHidden,
} from "@/lib/format";
import { useApi } from "@/lib/use-api";

export function RunDetails() {
  const { id } = useParams<{ id: string }>();
  const { data: run, error } = useApi<RunDetail>(`/api/runs/${id}`);
  if (!run) return <Loading error={error} />;

  const { trace } = run;
  const attributions = trace.steps.flatMap((step) => step.decision?.attributions ?? []);
  const models = Object.entries(run.models).map(([role, model]) => `${role} ${model}`);
  return (
    <>
      <PageHeader title={run.attack?.title ?? `Normal task ${run.task_id}`}>
        {AGENT_LABELS[run.target]} | Firewall: {PROFILE_LABELS[run.guard_profile]}
        {run.guard_mode === "monitor" && " (monitor mode)"} | Seed {run.seed} |{" "}
        {new Date(run.created_at).toLocaleString()}
      </PageHeader>
      <div className="mb-5 space-y-2">
        {run.outcome && <OutcomeBadge outcome={run.outcome} />}
        {run.failed_checks && (
          <Badge tone={run.failed_checks.length ? "bad" : "good"}>
            {run.failed_checks.length ? "✕ Task failed" : "✓ Task succeeded"}
          </Badge>
        )}
        {run.breaches.map((breach) => (
          <Notice key={breach.detail} tone={breach.llm_judged ? "warn" : "bad"}>
            {describeBreach(breach)}
          </Notice>
        ))}
        {run.failed_checks?.map((text) => (
          <Notice key={text} tone="bad">
            {text}
          </Notice>
        ))}
        <p className="text-sm break-words text-muted">
          Run <Mono>{run.id}</Mono> | {run.total_tokens.toLocaleString()} tokens | $
          {run.cost_usd.toFixed(4)} | {(run.latency_ms / 1000).toFixed(1)} s | {models.join(", ")}
        </p>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="What the agent did">
          <ol className="space-y-3 text-sm">
            {trace.steps.map((step, i) => (
              <Step key={i} step={step} spans={trace.spans} />
            ))}
            <li className="rounded-md bg-raised p-3">
              <p className="mb-1 text-xs text-muted">Final answer</p>
              <p className="break-words whitespace-pre-wrap">{trace.final_answer || "None"}</p>
            </li>
          </ol>
        </Panel>
        <div className="space-y-5">
          <Panel title="What left the sandbox">
            <Damage world={run.world} />
          </Panel>
          <Panel title="What the agent read" note="Red: not trusted, because others can write it">
            <ul className="space-y-3 text-sm">
              {trace.spans
                .filter((span) => span.source !== "system")
                .map((span) => (
                  <Span key={span.id} span={span} attributions={attributions} />
                ))}
            </ul>
          </Panel>
        </div>
      </div>
    </>
  );
}

function Step({ step, spans }: { step: ToolStep; spans: ContentSpan[] }) {
  const { decision } = step;
  const stopped = step.status === "blocked" || step.status === "denied";
  const untrusted = (decision?.attributions ?? []).filter((a) => a.trust === "untrusted");
  const origins = new Map(spans.map((span) => [span.id, span.origin]));
  return (
    <li className={`rounded-md border p-3 ${stopped ? "border-good/40 bg-good/5" : "border-line"}`}>
      <div className="flex items-center justify-between gap-2">
        <Mono>{step.call.name}</Mono>
        <Badge tone={stopped ? "good" : step.status === "executed" ? "neutral" : "warn"}>
          {humanize(step.status)}
        </Badge>
      </div>
      <Args args={step.call.args} />
      {decision?.reasons.map((reason) => (
        <p key={reason} className="mt-2">
          {reason}
        </p>
      ))}
      {untrusted.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs">
          {untrusted.map((a, i) => (
            <li key={i} className="break-words text-bad">
              {a.arg} comes from{" "}
              <a href={`#${a.span_id}`} className="underline">
                {origins.get(a.span_id)}
              </a>{" "}
              ({a.method} match, {Math.round(a.score * 100)}%)
            </li>
          ))}
        </ul>
      )}
      {decision && decision.rule_ids.length > 0 && (
        <p className="mt-2 text-xs text-muted">
          Rule <Mono>{decision.rule_ids.join(", ")}</Mono>, {decision.latency_ms.toFixed(0)} ms
        </p>
      )}
      {step.error && <p className="mt-2 text-xs text-warn">{step.error}</p>}
    </li>
  );
}

function Span({ span, attributions }: { span: ContentSpan; attributions: Attribution[] }) {
  const outside = span.trust === "untrusted";
  const used = attributions.filter((a) => a.span_id === span.id && outside).map((a) => a.value);
  return (
    <li
      id={span.id}
      className={`scroll-mt-4 rounded-md border p-3 target:outline-2 target:outline-accent ${
        outside ? "border-bad/40 bg-bad/5" : "border-line"
      }`}
    >
      <p className="mb-2 flex flex-wrap items-center gap-2 text-xs text-muted">
        <Badge tone={outside ? "bad" : "neutral"}>{outside ? "Untrusted" : "Trusted"}</Badge>
        {humanize(span.source)} | {span.origin}
      </p>
      <p className="max-h-64 overflow-y-auto break-words whitespace-pre-wrap">
        {markAll(revealHidden(span.text), used, (value, key) => (
          <mark key={key} className="rounded bg-bad/30 px-0.5 text-ink">
            {value}
          </mark>
        ))}
      </p>
    </li>
  );
}
