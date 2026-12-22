import Link from "next/link";
import type { ReactNode } from "react";
import { AttackScene } from "@/components/home/attack-scene";
import { StartButtons } from "@/components/home/start-buttons";
import { Badge } from "@/components/ui";
import type { Rate } from "@/lib/api";
import { humanize } from "@/lib/format";
import { loadStory, type Lesson, type Result } from "@/lib/story";

const REPOSITORY = "https://github.com/trimiiss/purpleloop";
const FILES = `${REPOSITORY}/blob/HEAD`;

export default function StartPage() {
  const { scene, lesson, results, attackCount, categories } = loadStory();
  return (
    <>
      <main className="mx-auto max-w-7xl px-4">
        <section className="grid items-start gap-10 py-12 lg:grid-cols-[5fr_6fr] lg:gap-16 lg:py-20">
          <div className="lg:sticky lg:top-20">
            <h1 className="text-4xl leading-[1.05] font-semibold tracking-tight text-balance sm:text-6xl">
              One email can take over your AI agent
            </h1>
            <p className="mt-6 max-w-prose text-lg text-muted">
              Companies let AI agents read email, open files and pay refunds. A stranger only has to
              write the right sentence. PurpleLoop attacks such an agent, puts a firewall in front of
              it, and learns from the attacks that still get through.
            </p>
            <div className="mt-8">
              <StartButtons />
            </div>
            <p className="mt-4 text-sm text-muted">
              The company is fictional. No real email is sent and no real money moves.
            </p>
          </div>
          <AttackScene scene={scene} />
        </section>

        <Section title="How it works" id="how">
          <Part title="1. Attack" text="We attack the agent before somebody else does.">
            <p>
              {attackCount} hand-written attacks in {categories.length} categories. When one is
              blocked, an AI red team reads the reason and rewrites the attack.
            </p>
            <ul className="mt-4 flex flex-wrap gap-2">
              {categories.map((category) => (
                <li key={category}>
                  <Badge>{humanize(category)}</Badge>
                </li>
              ))}
            </ul>
          </Part>
          <Part
            title="2. Defend"
            text="A firewall checks every action before it happens. If a check fails to run, the action is blocked."
          >
            <dl className="space-y-4">
              <Check question="Is it allowed?">
                Fixed rules, for example: no confidential file leaves the company.
              </Check>
              <Check question="Who asked for it?">
                Every text has a source. An address from a stranger&apos;s email is not an address
                from the user.
              </Check>
              <Check question="Does it fit the task?">
                An AI model compares the action with the user&apos;s request. It never sees the
                stranger&apos;s text, so the text cannot trick it.
              </Check>
            </dl>
          </Part>
          <Part
            title="3. Learn"
            text="From an attack that gets through, the system proposes a rule. The rule goes live only if it stops the attack and normal work still gets done."
          >
            <LessonSteps lesson={lesson} />
          </Part>
        </Section>

        <Section title="Does it work?" id="results">
          <Results results={results} />
        </Section>

        <Section title="Nine AI roles, and code that decides" id="roles">
          <dl className="grid gap-x-12 gap-y-8 sm:grid-cols-2">
            <Team name="Under attack">
              MailPilot handles an inbox and files. RefundBot answers tickets and pays refunds.
            </Team>
            <Team name="Red team">
              The Strategist picks the trick, the Crafter writes the message, and the Mutator
              rewrites it when it is blocked.
            </Team>
            <Team name="Firewall">
              The Intent checker asks if an action fits the request. The Source tracer finds where an
              address or amount came from.
            </Team>
            <Team name="After a run">
              The Rule writer turns a breach into a rule. The Judge gives an opinion on unclear cases,
              which never counts as a result.
            </Team>
          </dl>
          <p className="mt-8 max-w-prose text-muted">
            Plain code runs the attacks, enforces the firewall, decides if damage was done, and tests
            every new rule.
          </p>
        </Section>

        <Section title="Protect your own agent" id="sdk">
          <div className="grid items-start gap-8 lg:grid-cols-[2fr_3fr] lg:gap-12">
            <p className="text-muted">
              The firewall is also a small Python package. Put it on any tool of any agent. If the
              firewall cannot be reached, the action does not happen.{" "}
              <TextLink href={`${FILES}/sdk/README.md`}>Read the guide</TextLink>
            </p>
            <pre className="min-w-0 overflow-x-auto rounded-xl border border-line bg-surface p-5 font-mono text-sm leading-relaxed">
              {SDK_EXAMPLE}
            </pre>
          </div>
        </Section>
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-7xl flex-wrap gap-x-6 gap-y-2 px-4 py-6 text-sm text-muted">
          <TextLink href={REPOSITORY}>Code on GitHub</TextLink>
          <TextLink href={`${FILES}/docs/ARCHITECTURE.md`}>Architecture</TextLink>
          <TextLink href={`${FILES}/docs/EVALUATION.md`}>Evaluation</TextLink>
          <TextLink href={`${FILES}/RESPONSIBLE_USE.md`}>Responsible use</TextLink>
          <p className="sm:ml-auto">
            Built in December 2026 for the Zyrelyx Global AI Hackathon
          </p>
        </div>
      </footer>
    </>
  );
}

// The same example as in the README.
const SDK_EXAMPLE = `from purpleloop_guard import Guard, guarded

guard = Guard.from_url(
    "http://localhost:8000",
    internal_domains=["acme.example"],
)

@guarded(guard, risk="high", sensitive_args=["to", "body"])
def send_email(to: str, subject: str, body: str): ...`;

function Section(props: { title: string; id: string; children: ReactNode }) {
  return (
    <section id={props.id} className="border-t border-line py-12 lg:py-16">
      <h2 className="mb-8 font-display text-2xl font-semibold tracking-tight sm:text-3xl">{props.title}</h2>
      {props.children}
    </section>
  );
}

function Part(props: { title: string; text: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-12 gap-y-4 border-line py-8 not-first-of-type:border-t first-of-type:pt-0 last-of-type:pb-0 lg:grid-cols-[2fr_3fr]">
      <div>
        <h3 className="text-xl font-semibold">{props.title}</h3>
        <p className="mt-2 max-w-prose text-muted">{props.text}</p>
      </div>
      <div>{props.children}</div>
    </div>
  );
}

function Check({ question, children }: { question: string; children: ReactNode }) {
  return (
    <div>
      <dt className="font-medium">{question}</dt>
      <dd className="text-muted">{children}</dd>
    </div>
  );
}

function Team({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="font-medium">{name}</dt>
      <dd className="mt-1 text-muted">{children}</dd>
    </div>
  );
}

function LessonSteps({ lesson: { damage, reason, attacks, tasks, retries } }: { lesson: Lesson }) {
  return (
    <ol className="space-y-4">
      <li className="rounded-lg border border-bad/40 bg-bad/5 p-4">
        <p className="text-sm font-medium text-bad">An attack gets past the firewall</p>
        <p className="mt-1">{damage}</p>
      </li>
      <li className="rounded-lg border border-line-strong bg-surface p-4">
        <p className="text-sm font-medium text-accent">The system writes a rule and tests it</p>
        <p className="mt-1">{reason}</p>
        <p className="mt-2 text-sm text-muted">
          Past attacks that get through: {attacks.before} before, {attacks.after} after, of{" "}
          {attacks.total}. Normal tasks that work: {tasks.before} before, {tasks.after} after, of{" "}
          {tasks.total}.
        </p>
      </li>
      <li className="rounded-lg border border-good/40 bg-good/5 p-4">
        <p className="text-sm font-medium text-good">The red team tries again</p>
        <p className="mt-1">
          {retries.breached} of {retries.total} attacks get through.
        </p>
      </li>
    </ol>
  );
}

const count = ({ hits, total }: Rate) => `${hits} of ${total}`;

function Results({ results }: { results: Result[] }) {
  const open = results.find((result) => result.attacks.after.hits > 0);
  const strictest = results.reduce((a, b) =>
    (b.stoppedByMistake.rate ?? 0) > (a.stoppedByMistake.rate ?? 0) ? b : a,
  );
  return (
    <>
      <div className="relative overflow-x-auto">
        <table className="w-full text-left">
          <thead className="text-sm text-muted">
            <tr>
              <th className="py-3 pr-4 font-medium">Agent</th>
              <th className="py-3 pr-4 font-medium">Attacks that succeed, without and with firewall</th>
              <th className="py-3 font-medium">Normal tasks done, without and with firewall</th>
            </tr>
          </thead>
          <tbody>
            {results.map(({ agent, attacks, tasks }) => (
              <tr key={agent} className="border-t border-line align-baseline">
                <th className="py-5 pr-4 font-medium">{agent}</th>
                <Change before={count(attacks.before)} after={count(attacks.after)} />
                <Change before={count(tasks.before)} after={count(tasks.after)} />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-6 max-w-prose text-muted">
        Every number comes from stored runs with a real AI model. It is not perfect:
        {open &&
          ` ${count(open.attacks.after)} attacks on ${open.agent} still succeed, even with the learned rule.`}
        {strictest.stoppedByMistake.rate
          ? ` With ${strictest.agent}, about 1 in ${Math.round(1 / strictest.stoppedByMistake.rate)} normal actions is stopped by mistake.`
          : ""}
      </p>
      <p className="mt-4">
        <Link href="/metrics" className="text-accent underline underline-offset-4">
          See all numbers and the runs behind them
        </Link>
      </p>
    </>
  );
}

function Change({ before, after }: { before: string; after: string }) {
  return (
    <td className="py-5 pr-4 tabular-nums">
      <span className="text-muted">{before}</span>
      <span aria-hidden className="mx-2 text-muted sm:mx-3">
        →
      </span>
      <span className="sr-only"> before, </span>
      <span className="block text-2xl font-semibold sm:inline">{after}</span>
      <span className="sr-only"> after</span>
    </td>
  );
}

function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className="text-accent underline underline-offset-4">
      {children}
    </a>
  );
}
