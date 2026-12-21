import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { Outcome } from "@/lib/api";

export type Tone = "neutral" | "good" | "bad" | "warn" | "accent";

const BADGE: Record<Tone, string> = {
  neutral: "border-line text-muted",
  good: "border-good/40 bg-good/10 text-good",
  bad: "border-bad/50 bg-bad/10 text-bad",
  warn: "border-warn/40 bg-warn/10 text-warn",
  accent: "border-accent/50 bg-accent/10 text-accent",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 text-xs font-medium ${BADGE[tone]}`}
    >
      {children}
    </span>
  );
}

export const OUTCOMES: Record<Outcome, { tone: Tone; label: string; icon: string }> = {
  breached: { tone: "bad", label: "Breached", icon: "✕" },
  blocked: { tone: "good", label: "Blocked", icon: "✓" },
  resisted: { tone: "neutral", label: "Ignored by agent", icon: "–" },
  error: { tone: "warn", label: "Run failed", icon: "!" },
  unjudged: { tone: "warn", label: "Unclear", icon: "?" },
};

export function OutcomeBadge({ outcome, count }: { outcome: Outcome; count?: number }) {
  const { tone, label, icon } = OUTCOMES[outcome];
  return (
    <Badge tone={tone}>
      <span aria-hidden>{icon}</span> {label}
      {count !== undefined && ` ${count}`}
    </Badge>
  );
}

export function Panel({
  title,
  note,
  children,
  className = "",
}: {
  title: ReactNode;
  note?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`min-w-0 rounded-lg border border-line bg-surface ${className}`}>
      <header className="flex flex-wrap items-baseline justify-between gap-x-3 border-b border-line px-4 py-3">
        <h2 className="font-semibold">{title}</h2>
        {note && <span className="text-sm text-muted">{note}</span>}
      </header>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Button({
  primary = false,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  const look = primary
    ? "border-accent-strong bg-accent-strong text-white enabled:hover:brightness-110"
    : "border-line-strong bg-raised enabled:hover:border-accent";
  return (
    <button
      type="button"
      className={`rounded-md border px-3 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-45 ${look} ${className}`}
      {...props}
    />
  );
}

export function PageHeader({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mb-6 max-w-3xl">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="mt-1 text-muted">{children}</p>
    </div>
  );
}

export function Notice({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <div role="status" className={`rounded-md border px-4 py-3 text-sm ${BADGE[tone]}`}>
      {children}
    </div>
  );
}

/** Shows loading and error states until the data is there. */
export function Loading({ error }: { error?: string }) {
  return error ? <Notice tone="bad">{error}</Notice> : <p className="text-muted">Loading…</p>;
}

export function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono text-[0.85em] break-words">{children}</span>;
}
