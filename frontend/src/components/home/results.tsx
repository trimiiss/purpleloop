import Link from "next/link";
import type { ReactNode } from "react";
import { BarTable, countOf } from "@/components/home/bars";
import type { Metrics } from "@/lib/api";
import { PROFILE_LABELS } from "@/lib/format";
import type { AgentResult, Unseen } from "@/lib/story";

/** Every measured firewall setup, and what the numbers do not solve. */
export function Results(props: { results: AgentResult[]; unseen: Unseen[]; runCount: number }) {
  const { results, unseen, runCount } = props;
  const strictest = results.reduce((a, b) => (mistakes(b) > mistakes(a) ? b : a));
  return (
    <>
      <p className="-mt-4 mb-10 max-w-prose text-muted">
        Every number comes from {runCount} stored runs with real AI models. &quot;Rules only&quot; is
        the first check alone. &quot;Full&quot; is all three checks. &quot;Learned&quot; adds the rule
        that the system wrote after a breach.
      </p>
      {results.map(({ agent, setups }) => {
        const rows = (pick: (metrics: Metrics) => Metrics["attack_success"]) =>
          setups.map((view) => ({
            label: PROFILE_LABELS[view.guard_profile],
            count: pick(view.metrics),
            guarded: view.guard_profile !== "off",
          }));
        return (
          <div key={agent} className="mb-12">
            <h3 className="mb-4 text-xl font-semibold">{agent}</h3>
            <div className="grid gap-x-16 gap-y-8 lg:grid-cols-2">
              <BarTable
                title="Attacks that succeed"
                note="Lower is better"
                rows={rows((metrics) => metrics.attack_success)}
              />
              <BarTable
                title="Normal tasks done"
                note="Higher is better"
                rows={rows((metrics) => metrics.benign_success)}
              />
            </div>
          </div>
        );
      })}

      <h3 className="text-xl font-semibold">Attacks it had never seen</h3>
      <p className="mt-2 mb-6 max-w-prose text-muted">
        We wrote these after the rule was learned. Neither the red team nor the learning loop ever uses
        them.
      </p>
      <div className="mb-12 grid gap-x-16 gap-y-8 lg:grid-cols-2">
        {unseen.map(({ agent, setups }) => (
          <BarTable key={agent} title={agent} note="Attacks that succeed" rows={setups} />
        ))}
      </div>

      <h3 className="mb-4 text-xl font-semibold">What it does not solve yet</h3>
      <ul className="grid gap-x-16 gap-y-4 text-muted lg:grid-cols-2">
        {results
          .filter(({ unsolved }) => unsolved.length > 0)
          .map(({ agent, on, unsolved }) => (
            <Limit key={agent} title={`${agent} can still be tricked.`}>
              {countOf(on.metrics.attack_success)} attacks succeed, even with every check on:{" "}
              {unsolved.map((title) => `"${title}"`).join(", ")}.
            </Limit>
          ))}
        {mistakes(strictest) > 0 && (
          <Limit title="It is sometimes too strict.">
            With {strictest.agent}, about 1 in {Math.round(1 / mistakes(strictest))} normal actions is
            stopped. In real use a person could approve it.
          </Limit>
        )}
        <Limit title="The learned rule covers one kind of trick.">
          It stops refunds that come too late, also with excuses it had never seen. Other kinds of
          attacks need rules of their own.
        </Limit>
        <Limit title="The test is small.">
          Two agents, one main AI model, and attacks written by the makers of the firewall. Small
          differences in normal tasks can be chance.
        </Limit>
      </ul>
      <p className="mt-8">
        <Link href="/metrics" className="text-accent underline underline-offset-4">
          See all numbers and the runs behind them
        </Link>
      </p>
    </>
  );
}

const mistakes = ({ on }: AgentResult) => on.metrics.false_positives.rate ?? 0;

function Limit({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li>
      <span className="font-medium text-ink">{title}</span> {children}
    </li>
  );
}
