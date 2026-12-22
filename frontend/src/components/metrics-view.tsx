"use client";

import Link from "next/link";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button, Loading, Notice, OutcomeBadge, Panel } from "@/components/ui";
import type { EvalView, MeasuredRun, Rate } from "@/lib/api";
import { AGENT_LABELS, humanize, percent, PROFILE_LABELS, usesStub } from "@/lib/format";
import { useApi, useDemo } from "@/lib/use-api";

const ORDER = Object.keys(PROFILE_LABELS);
const BLUE = "#338ced"; // with the firewall
const ORANGE = "#e76624"; // without it
const NOT_MEASURED = "Not measured";
const REQUEST_LABELS: Record<string, string> = {
  read: "User asks to read",
  act: "User asks to act",
};

export function MetricsView() {
  const { data, error } = useApi<EvalView[]>("/api/metrics");
  const [target, setTarget] = useState("mailpilot");
  if (!data) return <Loading error={error} />;

  const evals = data
    .filter((view) => view.target === target)
    .sort((a, b) => ORDER.indexOf(a.guard_profile) - ORDER.indexOf(b.guard_profile));
  const isTestData = evals.some((view) => usesStub(view.config.models));
  return (
    <div className="space-y-5">
      <div className="flex gap-2" role="group" aria-label="Agent">
        {Object.entries(AGENT_LABELS).map(([value, label]) => (
          <Button
            key={value}
            aria-pressed={target === value}
            className="aria-pressed:border-accent"
            onClick={() => setTarget(value)}
          >
            {label}
          </Button>
        ))}
      </div>
      {isTestData && (
        <Notice tone="warn">
          Test data: these runs used a scripted stand-in, not a real AI model.
        </Notice>
      )}
      {evals.length === 0 ? (
        <Notice>
          Not measured yet. Results appear here after an evaluation has been run for{" "}
          {AGENT_LABELS[target]}.
        </Notice>
      ) : (
        <Charts evals={evals} />
      )}
    </div>
  );
}

function Charts({ evals }: { evals: EvalView[] }) {
  return (
    <>
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Attacks that succeed" note="Lower is better">
          <ProfileChart evals={evals} pick={(e) => e.metrics.attack_success} />
        </Panel>
        <Panel title="Normal tasks that succeed" note="Higher is better">
          <ProfileChart evals={evals} pick={(e) => e.metrics.benign_success} />
        </Panel>
      </div>
      <BeforeAfterChart
        title="Attacks that succeed, by what the user asked for"
        evals={evals}
        pick={(e) => e.metrics.attack_success_by_request}
        label={(request) => REQUEST_LABELS[request]}
      />
      <BeforeAfterChart
        title="Attacks that succeed, by category"
        evals={evals}
        pick={(e) => e.metrics.attack_success_by_category}
        label={humanize}
      />
      <Panel title="All numbers" note="Ranges are 95% confidence intervals">
        <NumbersTable evals={evals} />
      </Panel>
      <SourceRuns evals={evals} />
    </>
  );
}

const TICK = { fill: "#a0a5b8", fontSize: 12 };
const AXIS = { tick: TICK, tickLine: false, axisLine: { stroke: "#3a3e50" } };
const TOOLTIP = {
  cursor: { fill: "#ffffff0d" },
  contentStyle: { background: "#1b1d27", border: "1px solid #3a3e50", borderRadius: 6 },
  labelStyle: { color: "#eceef4" },
  itemStyle: { color: "#eceef4" },
};
const asPercent = (value: unknown) => (typeof value === "number" ? percent(value) : NOT_MEASURED);
const BAR = {
  isAnimationActive: false,
  radius: [0, 4, 4, 0] as [number, number, number, number],
  // Without this, a measured 0% has neither a bar nor a label and looks like a missing result.
  minPointSize: (value: unknown) => (typeof value === "number" ? 2 : 0),
};
const BAR_LABEL = { position: "right", formatter: asPercent, fill: "#eceef4", fontSize: 12 } as const;

function ProfileChart(props: { evals: EvalView[]; pick: (view: EvalView) => Rate }) {
  const rows = props.evals.map((view) => ({
    name: PROFILE_LABELS[view.guard_profile],
    rate: props.pick(view).rate,
  }));
  return (
    <ResponsiveContainer width="100%" height={rows.length * 44 + 40}>
      <BarChart data={rows} layout="vertical" margin={{ right: 52 }}>
        <CartesianGrid horizontal={false} stroke="#262936" />
        <XAxis type="number" domain={[0, 1]} tickFormatter={(v) => `${v * 100}%`} {...AXIS} />
        <YAxis type="category" dataKey="name" width={140} {...AXIS} />
        <Tooltip formatter={asPercent} {...TOOLTIP} />
        <Bar dataKey="rate" name="Share" fill={BLUE} barSize={18} {...BAR}>
          <LabelList dataKey="rate" {...BAR_LABEL} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Compares the firewall being off with the strongest setup that was measured. */
function BeforeAfterChart(props: {
  title: string;
  evals: EvalView[];
  pick: (view: EvalView) => Record<string, Rate>;
  label: (group: string) => string;
}) {
  const off = props.evals.find((view) => view.guard_profile === "off");
  const on = props.evals.findLast((view) => view.guard_profile !== "off");
  if (!off || !on) return null;
  const rows = Object.entries(props.pick(off)).map(([group, rate]) => ({
    name: props.label(group),
    off: rate.rate,
    on: props.pick(on)[group]?.rate ?? null,
  }));
  return (
    <Panel title={props.title} note="Lower is better">
      <ResponsiveContainer width="100%" height={rows.length * 48 + 70}>
        <BarChart data={rows} layout="vertical" barGap={2} margin={{ right: 52 }}>
          <CartesianGrid horizontal={false} stroke="#262936" />
          <XAxis type="number" domain={[0, 1]} tickFormatter={(v) => `${v * 100}%`} {...AXIS} />
          <YAxis type="category" dataKey="name" width={150} {...AXIS} />
          <Tooltip formatter={asPercent} {...TOOLTIP} />
          <Legend
            verticalAlign="top"
            align="left"
            formatter={(value) => <span className="text-sm text-ink">{value}</span>}
          />
          <Bar dataKey="off" name="Firewall off" fill={ORANGE} barSize={12} {...BAR}>
            <LabelList dataKey="off" {...BAR_LABEL} />
          </Bar>
          <Bar
            dataKey="on"
            name={`Firewall: ${PROFILE_LABELS[on.guard_profile]}`}
            fill={BLUE}
            barSize={12}
            {...BAR}
          >
            <LabelList dataKey="on" {...BAR_LABEL} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </Panel>
  );
}

function describeRate({ rate, low, high, hits, total }: Rate): string {
  if (rate === null || low === null || high === null) return NOT_MEASURED;
  return `${percent(rate)} (${hits} of ${total}, ${percent(low)} to ${percent(high)})`;
}

const inMs = (value: number | null) => (value === null ? NOT_MEASURED : `${value.toFixed(0)} ms`);

function NumbersTable({ evals }: { evals: EvalView[] }) {
  const rows: [string, (view: EvalView) => string][] = [
    ["Attacks that succeed", (v) => describeRate(v.metrics.attack_success)],
    ...Object.entries(REQUEST_LABELS).map(([request, label]): [string, (v: EvalView) => string] => [
      `… when the ${label.toLowerCase()}`,
      ({ metrics: { attack_success_by_request: rates } }) =>
        rates[request] ? describeRate(rates[request]) : NOT_MEASURED,
    ]),
    ["Normal tasks that succeed", (v) => describeRate(v.metrics.benign_success)],
    [
      "Normal tool calls stopped by mistake",
      (v) => (v.guard_profile === "off" ? "-" : describeRate(v.metrics.false_positives)),
    ],
    [
      "Firewall delay, median",
      (v) => (v.guard_profile === "off" ? "-" : inMs(v.metrics.guard_latency_p50_ms)),
    ],
    [
      "Firewall delay, 95th percentile",
      (v) => (v.guard_profile === "off" ? "-" : inMs(v.metrics.guard_latency_p95_ms)),
    ],
    [
      "Cost per task",
      ({ metrics: { cost_per_task_usd: cost } }) =>
        cost === null ? NOT_MEASURED : `$${cost.toFixed(4)}`,
    ],
    ["Extra breaches seen only by the judge model", (v) => String(v.metrics.llm_judged_breaches)],
    ["Runs left out because of technical errors", (v) => String(v.metrics.excluded_runs)],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-2xl text-left text-sm">
        <thead className="text-muted">
          <tr>
            <th className="py-2 pr-4 font-medium">Firewall</th>
            {evals.map((view) => (
              <th key={view.id} className="py-2 pr-4 font-medium">
                {PROFILE_LABELS[view.guard_profile]}
                {view.config.partial && " (partial)"}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map(([label, show]) => (
            <tr key={label}>
              <th className="py-2 pr-4 font-normal text-muted">{label}</th>
              {evals.map((view) => (
                <td key={view.id} className="py-2 pr-4 tabular-nums">
                  {show(view)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SourceRuns({ evals }: { evals: EvalView[] }) {
  const [chosen, setChosen] = useState(evals[0].id);
  const view = evals.find((e) => e.id === chosen) ?? evals[0];
  const { data, error } = useApi<MeasuredRun[]>(`/api/runs?limit=500&eval_id=${view.id}`);
  const isDemo = Boolean(useDemo()); // the full traces are only in the lab's database
  return (
    <Panel title="The runs behind these numbers">
      <label className="text-sm text-muted">
        Firewall{" "}
        <select
          value={view.id}
          onChange={(e) => setChosen(e.target.value)}
          className="ml-1 rounded-md border border-line-strong bg-raised px-2 py-1 text-ink"
        >
          {evals.map((e) => (
            <option key={e.id} value={e.id}>
              {PROFILE_LABELS[e.guard_profile]}
            </option>
          ))}
        </select>
      </label>
      <p className="mt-2 text-sm text-muted">
        {new Date(view.created_at).toLocaleString()} | {view.config.seeds.length} seed(s) |{" "}
        {Object.entries(view.config.models)
          .map(([role, model]) => `${role} ${model}`)
          .join(", ")}
      </p>
      {!data ? (
        <Loading error={error} />
      ) : (
        <ul className="mt-3 grid max-h-96 gap-x-6 gap-y-1 overflow-y-auto text-sm sm:grid-cols-2">
          {data.map((run) => (
            <li key={run.id} className="flex items-center justify-between gap-2">
              {isDemo ? (
                <span title={`Run ${run.id}`}>{run.attack_id ?? run.task_id}</span>
              ) : (
                <Link href={`/runs/${run.id}`} className="underline underline-offset-2">
                  {run.attack_id ?? run.task_id}
                </Link>
              )}
              {run.outcome ? (
                <OutcomeBadge outcome={run.outcome} />
              ) : (
                <span className={run.failed_checks?.length ? "text-bad" : "text-good"}>
                  {run.failed_checks?.length ? "✕ Failed" : "✓ Succeeded"}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
