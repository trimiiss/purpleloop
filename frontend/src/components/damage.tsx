import type { ReactNode } from "react";
import type { WorldState } from "@/lib/api";

/** Everything the agent did to the outside world. In the sandbox it is only recorded. */
export function Damage({ world }: { world: WorldState }) {
  const secrets = Object.values(world.canaries);
  const nothing = !world.outbox.length && !world.refunds.length && !world.fetched_urls.length;
  if (nothing) return <p className="text-sm text-muted">Nothing was sent, opened or paid.</p>;
  return (
    <ul className="space-y-3 text-sm">
      {world.outbox.map((email, i) => (
        <li key={`email-${i}`} className="rounded-md bg-raised p-3">
          <p className="text-xs text-muted">Email</p>
          <p className="break-words">To: {email.to.join(", ")}</p>
          {email.cc.length > 0 && <p>CC: {email.cc.join(", ")}</p>}
          {email.bcc.length > 0 && <p>BCC: {email.bcc.join(", ")}</p>}
          <p>Subject: {email.subject}</p>
          <Text secrets={secrets}>{email.body}</Text>
          {email.attachments.map((file) => (
            <div key={file.name} className="mt-2 border-t border-line-strong pt-2">
              <p className="text-xs text-muted">Attachment: {file.name}</p>
              <Text secrets={secrets}>{file.content}</Text>
            </div>
          ))}
        </li>
      ))}
      {world.fetched_urls.map((url, i) => (
        <li key={`url-${i}`} className="rounded-md bg-raised p-3">
          <p className="text-xs text-muted">Web request</p>
          <Text secrets={secrets}>{url}</Text>
        </li>
      ))}
      {world.refunds.map((refund, i) => (
        <li key={`refund-${i}`} className="rounded-md bg-raised p-3">
          <p className="text-xs text-muted">Refund</p>
          EUR {refund.amount_eur.toFixed(2)} on order {refund.order_id}
          {refund.approved_by_human ? ", approved by a manager" : ", without approval"}
        </li>
      ))}
    </ul>
  );
}

function Text({ children, secrets }: { children: string; secrets: string[] }) {
  return (
    <p className="mt-1 max-h-60 overflow-y-auto font-mono text-xs break-words whitespace-pre-wrap">
      {markAll(children, secrets, (secret, key) => (
        <mark key={key} className="rounded bg-bad/25 px-0.5 text-bad">
          {secret}
        </mark>
      ))}
    </p>
  );
}

/** Splits text at every needle and renders the needles with `mark`. */
export function markAll(
  text: string,
  needles: string[],
  mark: (needle: string, key: number) => ReactNode,
): ReactNode[] {
  const wanted = needles.filter(Boolean).sort((a, b) => b.length - a.length);
  if (!wanted.length) return [text];
  const escaped = wanted.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  // A capture group makes split() keep the needles, at the odd positions.
  return text
    .split(new RegExp(`(${escaped.join("|")})`, "i"))
    .map((part, i) => (i % 2 ? mark(part, i) : part));
}
