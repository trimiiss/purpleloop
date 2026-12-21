"use client";

import Link from "next/link";
import { describeRule, RuleProposal } from "@/components/rule-proposal";
import { Badge, Loading, Mono, Panel } from "@/components/ui";
import type { PolicyView } from "@/lib/api";
import { humanize } from "@/lib/format";
import { useApi } from "@/lib/use-api";

export function Policies() {
  const { data, error } = useApi<PolicyView>("/api/policies");
  if (!data) return <Loading error={error} />;
  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Panel title="Learned rules" note={`Policy version ${data.version}`}>
        {data.learned.length === 0 ? (
          <p className="text-sm text-muted">
            Nothing learned yet. When an attack gets past the firewall in the Arena, run the
            learning loop there.
          </p>
        ) : (
          <ol className="space-y-6">
            {data.learned.toReversed().map((item) => (
              <li key={item.id} className="border-b border-line pb-6 last:border-0 last:pb-0">
                <RuleProposal {...item} />
                <p className="mt-3 text-sm text-muted">
                  Learned from attack{" "}
                  <Link href={`/runs/${item.run_id}`} className="text-ink underline underline-offset-2">
                    {item.attack_id}
                  </Link>{" "}
                  on {new Date(item.created_at).toLocaleString()}
                  {item.accepted && (
                    <>
                      , in force since version <Mono>{item.policy_version}</Mono>
                    </>
                  )}
                </p>
              </li>
            ))}
          </ol>
        )}
      </Panel>
      <Panel title="Built-in rules" note={`Version ${data.base_version}`}>
        <ul className="space-y-2">
          {data.base_rules.map((rule) => (
            <li key={rule.id}>
              <details className="rounded-md border border-line text-sm">
                <summary className="cursor-pointer px-3 py-2">
                  <span className="ml-1 inline-flex max-w-[calc(100%-1.5rem)] flex-wrap items-center gap-2 align-middle">
                    <Mono>{rule.id}</Mono>
                    <Badge>{humanize(rule.action)}</Badge>
                    <span className="basis-full text-muted">{rule.reason}</span>
                  </span>
                </summary>
                <pre className="overflow-x-auto border-t border-line p-3 font-mono text-xs text-muted">
                  {describeRule(rule)}
                </pre>
              </details>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
