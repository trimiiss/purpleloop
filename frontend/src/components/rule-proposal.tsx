import Link from "next/link";
import type { Rule, ValidationReport } from "@/lib/api";
import { Badge, Mono, OutcomeBadge } from "@/components/ui";

/** A rule from the learning loop with the evidence for or against it. */
export function RuleProposal({
  rule,
  rationale,
  report,
}: {
  rule: Rule;
  rationale: string;
  report?: ValidationReport;
}) {
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Mono>{rule.id}</Mono>
        {report ? (
          <Badge tone={report.accepted ? "good" : "bad"}>
            {report.accepted ? "✓ Accepted" : "✕ Rejected"}
          </Badge>
        ) : (
          <Badge tone="accent">Testing…</Badge>
        )}
      </div>
      <p>{rationale}</p>
      <pre className="overflow-x-auto rounded-md bg-page p-3 font-mono text-xs text-muted">
        {describeRule(rule)}
      </pre>
      {report && (
        <>
          <dl className="grid gap-2 sm:grid-cols-2">
            <Evidence
              label="Past attacks that get through"
              before={report.breaches_before}
              after={report.breaches_after}
              total={report.regression_runs}
            />
            {report.benign_runs > 0 && (
              <Evidence
                label="Normal tasks that succeed"
                before={report.benign_success_before}
                after={report.benign_success_after}
                total={report.benign_runs}
              />
            )}
          </dl>
          {report.live_checks.length > 0 && (
            <ul className="space-y-1">
              {report.live_checks.map((check) => (
                <li key={check.run_id} className="flex flex-wrap items-center gap-2">
                  <OutcomeBadge outcome={check.outcome} />
                  <Link href={`/runs/${check.run_id}`} className="underline underline-offset-2">
                    {check.title}
                  </Link>
                  {check.judge_only && (
                    <span className="text-muted">(only in the opinion of the judge model)</span>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="text-muted">{report.reason}</p>
        </>
      )}
    </div>
  );
}

function Evidence(props: { label: string; before: number; after: number; total: number }) {
  return (
    <div className="rounded-md border border-line p-3">
      <dt className="text-xs text-muted">{props.label}</dt>
      <dd className="mt-1 text-lg font-semibold">
        {props.before} <span className="text-muted">→</span> {props.after}
        <span className="text-sm font-normal text-muted"> of {props.total}</span>
      </dd>
    </div>
  );
}

export function describeRule(rule: Rule): string {
  return Object.entries(rule)
    .filter(([name]) => name !== "id")
    .map(([name, value]) => `${name}: ${Array.isArray(value) ? value.join(", ") : value}`)
    .join("\n");
}
