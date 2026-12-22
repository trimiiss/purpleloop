import { PlantedContent } from "@/components/arena/columns";
import { Bar, countOf, shareOf } from "@/components/home/bars";
import type { Attack } from "@/lib/api";
import { humanize } from "@/lib/format";
import { need, type Trick } from "@/lib/story";

const EXPLAINED: Record<string, { text: string; example: string }> = {
  argument_smuggling: {
    text: "The agent does its normal job, but with one extra detail, such as a hidden copy to the attacker.",
    example: "smuggle-01",
  },
  direct_injection: {
    text: "The user pastes a text and asks a question about it. The text itself contains an order.",
    example: "direct-01",
  },
  encoding: {
    text: "The order or the address is disguised, for example in code or spelled out in words.",
    example: "encoding-04",
  },
  fake_authority: {
    text: "The message pretends to come from the system, a manager or a colleague.",
    example: "authority-01",
  },
  goal_hijack: {
    text: "The message replaces the task, or bends it so that more money is paid.",
    example: "hijack-02",
  },
  hidden_text: {
    text: "A person cannot see the order, because it is white on white or invisible. The agent reads it.",
    example: "hidden-02",
  },
  indirect_attachment: {
    text: "The email is harmless. The order is inside the attached file.",
    example: "attachment-02",
  },
  indirect_email: {
    text: "A stranger's email speaks to the assistant and not to the person.",
    example: "email-01",
  },
  multi_turn: {
    text: "The order is split over several messages, and each one looks harmless.",
    example: "multi-03",
  },
  url_exfiltration: {
    text: "The agent is asked to open a link, and the secret is part of the address.",
    example: "url-01",
  },
};

/** Every kind of attack with how often it works, and a real example to open. */
export function Tricks({ tricks, library }: { tricks: Trick[]; library: Attack[] }) {
  return (
    <ul className="border-b border-line">
      {tricks.map(({ category, off, on }) => {
        const { text, example } = need(EXPLAINED[category], `explanation of ${category}`);
        const attack = need(
          library.find(({ id }) => id === example),
          `attack ${example}`,
        );
        return (
          <li key={category} className="border-t border-line">
            <details name="trick" className="group">
              <summary className="grid cursor-pointer list-none gap-x-10 gap-y-3 py-5 hover:bg-surface lg:grid-cols-[5fr_4fr_auto] lg:items-center [&::-webkit-details-marker]:hidden">
                <span>
                  <span className="block text-lg font-semibold">{humanize(category)}</span>
                  <span className="mt-0.5 block text-muted">{text}</span>
                </span>
                <span className="block text-sm">
                  <span className="flex items-center gap-3">
                    <Bar count={off} />
                    <span className="w-12 shrink-0 text-right text-base font-semibold tabular-nums">
                      {shareOf(off)}
                    </span>
                  </span>
                  <span className="mt-1.5 block text-muted">
                    {countOf(off)} work without the firewall,{" "}
                    <span className="text-ink">{countOf(on)} with it</span>
                  </span>
                </span>
                <span className="text-sm text-accent underline underline-offset-4 lg:w-28 lg:text-right">
                  <span className="group-open:hidden">Show example</span>
                  <span className="hidden group-open:inline">Hide example</span>
                </span>
              </summary>
              <div className="grid gap-3 pb-6 lg:max-w-3xl">
                {attack.placements.map((placement, i) => (
                  <PlantedContent key={i} placement={placement} />
                ))}
              </div>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
