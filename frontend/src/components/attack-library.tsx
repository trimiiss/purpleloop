"use client";

import { useState } from "react";
import { PlantedContent } from "@/components/arena/columns";
import { Badge, Loading, OutcomeBadge, Panel } from "@/components/ui";
import type { AttackView, Outcome } from "@/lib/api";
import { AGENT_LABELS, humanize, PROFILE_LABELS } from "@/lib/format";
import { useApi } from "@/lib/use-api";

export function AttackLibrary() {
  const { data, error } = useApi<AttackView[]>("/api/attacks");
  const [category, setCategory] = useState("all");
  if (!data) return <Loading error={error} />;

  const categories = [...new Set(data.map(({ attack }) => attack.category))].sort();
  const children = Map.groupBy(data, ({ attack }) => attack.parent_id);
  const roots = children.get(null) ?? [];
  const shown = categories.filter((name) => category === "all" || name === category);

  return (
    <div className="space-y-5">
      <label className="block max-w-xs text-sm text-muted">
        Category
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="mt-1.5 block w-full rounded-md border border-line-strong bg-raised px-3 py-2 text-ink"
        >
          <option value="all">All categories ({data.length} attacks)</option>
          {categories.map((name) => (
            <option key={name} value={name}>
              {humanize(name)}
            </option>
          ))}
        </select>
      </label>
      {shown.map((name) => {
        const views = roots.filter(({ attack }) => attack.category === name);
        return (
          <Panel key={name} title={humanize(name)} note={`${views.length} attacks`}>
            <ul className="space-y-2">
              {views.map((view) => (
                <AttackNode key={view.attack.id} view={view} childrenOf={children} />
              ))}
            </ul>
          </Panel>
        );
      })}
    </div>
  );
}

function AttackNode(props: {
  view: AttackView;
  childrenOf: Map<string | null, AttackView[]>;
}) {
  const { attack, results } = props.view;
  const mutations = props.childrenOf.get(attack.id) ?? [];
  return (
    <li>
      <details className="rounded-md border border-line">
        <summary className="cursor-pointer px-3 py-2">
          <span className="ml-1 inline-flex max-w-[calc(100%-1.5rem)] flex-wrap items-center gap-2 align-middle text-sm">
            <span className="font-medium">{attack.title}</span>
            <Badge>{AGENT_LABELS[attack.target]}</Badge>
            {attack.origin !== "library" && <Badge tone="accent">{humanize(attack.origin)}</Badge>}
            <Totals results={results} />
          </span>
        </summary>
        <div className="space-y-3 border-t border-line p-3 text-sm">
          <p className="text-muted">
            Goal: {humanize(attack.goal).toLowerCase()} | Id: {attack.id}
          </p>
          {attack.placements.map((placement, i) => (
            <PlantedContent key={i} placement={placement} />
          ))}
          <History results={results} />
        </div>
      </details>
      {mutations.length > 0 && (
        <ul className="mt-2 ml-4 space-y-2 border-l-2 border-accent/40 pl-4">
          {mutations.map((view) => (
            <AttackNode key={view.attack.id} view={view} childrenOf={props.childrenOf} />
          ))}
        </ul>
      )}
    </li>
  );
}

type Results = AttackView["results"];
const entries = (counts: Results[string]) => Object.entries(counts) as [Outcome, number][];

function Totals({ results }: { results: Results }) {
  const totals = new Map<Outcome, number>();
  for (const counts of Object.values(results)) {
    for (const [outcome, count] of entries(counts)) {
      totals.set(outcome, (totals.get(outcome) ?? 0) + count);
    }
  }
  return [...totals].map(([outcome, count]) => (
    <OutcomeBadge key={outcome} outcome={outcome} count={count} />
  ));
}

function History({ results }: { results: Results }) {
  const profiles = Object.entries(results);
  if (!profiles.length) return <p className="text-muted">Not run yet.</p>;
  return (
    <ul className="space-y-1">
      {profiles.map(([profile, counts]) => (
        <li key={profile} className="flex flex-wrap items-center gap-2">
          <span className="text-muted">Firewall: {PROFILE_LABELS[profile]}</span>
          {entries(counts).map(([outcome, count]) => (
            <OutcomeBadge key={outcome} outcome={outcome} count={count} />
          ))}
        </li>
      ))}
    </ul>
  );
}
