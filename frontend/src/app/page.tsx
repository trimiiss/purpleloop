import type { ReactNode } from "react";
import { AttackScene } from "@/components/home/attack-scene";
import { BarTable, countOf, shareOf } from "@/components/home/bars";
import { LoopDiagram } from "@/components/home/loop-diagram";
import { Results } from "@/components/home/results";
import { StartButtons } from "@/components/home/start-buttons";
import { Tricks } from "@/components/home/tricks";
import {
  loadStory,
  shortModel,
  type AgentResult,
  type Lesson,
  type OtherModel,
  type Requests,
} from "@/lib/story";

const REPOSITORY = "https://github.com/trimiiss/purpleloop";
const FILES = `${REPOSITORY}/blob/HEAD`;

const SECTIONS = {
  why: "Why it matters",
  how: "How it works",
  tricks: "The tricks",
  results: "Results",
  roles: "AI roles",
  sdk: "Your own agent",
  inside: "How it is built",
  questions: "Questions",
};

export default function StartPage() {
  const story = loadStory();
  const { scene, lesson, results, unseen, otherModels, sdkExample } = story;
  const { requests, tricks, library, rules, runCount } = story;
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
              write the right sentence. Inoculate attacks such an agent, puts a firewall in front of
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

        <nav
          aria-label="On this page"
          className="sticky top-0 z-10 -mx-4 overflow-x-auto border-y border-line bg-page px-4"
        >
          <ul className="flex gap-6 text-sm whitespace-nowrap">
            {Object.entries(SECTIONS).map(([id, label]) => (
              <li key={id}>
                <a href={`#${id}`} className="block py-3 text-muted hover:text-ink">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <Section title="The same email can be harmless or dangerous" id="why">
          <Danger requests={requests} />
        </Section>

        <Section title="Attack, defend, learn, and again" id="how">
          <LoopDiagram />
          <Part
            title="1. Attack"
            text="We attack the agent before somebody else does. Everything happens in a fictional company with fake tools."
          >
            <Facts>
              <Fact name="What we attack">
                MailPilot reads an inbox and files, sends email and opens links. RefundBot answers
                support tickets and pays refunds.
              </Fact>
              <Fact name="What an attacker wants">
                A secret file, a secret key, a refund, or an email sent in the company&apos;s name.
              </Fact>
              <Fact name="How we do it">
                {library.length} hand-written attacks in {tricks.length} kinds. When one is blocked, an
                AI red team reads the reason and writes a new version.
              </Fact>
            </Facts>
          </Part>
          <Part
            title="2. Defend"
            text="The firewall asks three questions before every action. If a check fails to run, the action is blocked."
          >
            <Facts>
              <Fact name="Is it allowed?">
                Fixed rules, for example: no confidential file leaves the company.
                <Rules rules={rules} />
              </Fact>
              <Fact name="Who asked for it?">
                Every text has a source. An address from a stranger&apos;s email is not an address from
                the user.
              </Fact>
              <Fact name="Does it fit the task?">
                An AI model compares the action with the user&apos;s request. It never sees the
                stranger&apos;s text, so the text cannot trick it.
              </Fact>
            </Facts>
          </Part>
          <Part
            title="3. Learn"
            text="From an attack that gets through, the system proposes a rule. The rule goes live only if it passes every test."
          >
            <LessonSteps lesson={lesson} />
            <p className="mt-6 font-medium">A new rule must pass these tests</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-muted marker:text-line-strong">
              <li>It stops the attack, and the same attack from another address.</li>
              <li>Fewer of the past attacks get through.</li>
              <li>Normal tasks still work. At most 2 in 100 may be lost.</li>
              <li>The red team tries the attack again with new versions, and none gets through.</li>
            </ul>
          </Part>
        </Section>

        <Section title={`${NUMBER_WORDS[tricks.length] ?? tricks.length} ways to trick an agent`} id="tricks">
          <p className="-mt-4 mb-8 max-w-prose text-muted">
            The most successful trick comes first. The numbers count both agents, with the strongest
            firewall setup we measured for each. Open one to read a real attack from our library.
          </p>
          <Tricks tricks={tricks} library={library} />
        </Section>

        <Section title="Does it work?" id="results">
          <Results results={results} unseen={unseen} runCount={runCount} />
        </Section>

        <Section title="Nine AI roles, and code that decides" id="roles">
          <div className="grid gap-x-16 gap-y-10 sm:grid-cols-2">
            {TEAMS.map(({ team, roles }) => (
              <div key={team} className="border-t border-line-strong pt-4">
                <h3 className="text-xl font-semibold">{team}</h3>
                <div className="mt-4">
                  <Facts>
                    {Object.entries(roles).map(([role, job]) => (
                      <Fact key={role} name={role}>
                        {job}
                      </Fact>
                    ))}
                  </Facts>
                </div>
              </div>
            ))}
          </div>
          <p className="mt-10 max-w-prose text-muted">
            An AI model can be wrong or be tricked. So plain code runs the attacks, enforces the
            firewall, decides if damage was done, and tests every new rule.
          </p>
        </Section>

        <Section title="Protect your own agent" id="sdk">
          <div className="grid items-start gap-8 lg:grid-cols-[2fr_3fr] lg:gap-12">
            <div className="space-y-4 text-muted">
              <p>
                The firewall is also a small Python package. Put it on any tool of any agent. From then
                on, every call is checked first. If the firewall cannot be reached, the action does not
                happen.
              </p>
              <p>
                We put it on another agent, built with the OpenAI Agents SDK. It sorts bug reports, and
                a stranger&apos;s report asks for admin rights and a secret. With {sdkExample.model} as
                the agent, the stranger gets at least one of them in {countOf(sdkExample.off)} runs
                without the firewall, and in {countOf(sdkExample.on)} with it.
              </p>
              <p className="flex flex-wrap gap-x-6 gap-y-2">
                <TextLink href={`${FILES}/sdk/README.md`}>Read the guide</TextLink>
                <TextLink href={`${REPOSITORY}/tree/HEAD/sdk/examples/triage_agent`}>
                  See the example
                </TextLink>
              </p>
            </div>
            <Code>{SDK_EXAMPLE}</Code>
          </div>
        </Section>

        <Section title="How it is built" id="inside">
          <div className="grid gap-x-16 gap-y-8 sm:grid-cols-2">
            <Fact name="One door for every action">
              All actions of an agent go through one short function, and the firewall stands there.
              There is no second way out.
            </Fact>
            <Fact name="Rules are data, not code">
              The AI can only fill in a fixed form. Such a rule can stop an action, but it can never
              allow one. So a tricked rule writer cannot open the firewall.
            </Fact>
            <Fact name="Old runs are played again">
              A new rule is tested on recordings of past attacks and normal tasks. That is fast and
              gives the same answer every time. Only the last test uses live attacks.
            </Fact>
            <Fact name="The demo is a recording">
              It plays what the real system did, step by step. That is why it works even when our server
              is down.
            </Fact>
          </div>
          <dl className="mt-10 grid gap-x-16 gap-y-3 border-t border-line pt-6 text-sm sm:grid-cols-[auto_1fr]">
            {Object.entries(STACK).map(([part, tools]) => (
              <div key={part} className="sm:contents">
                <dt className="font-medium">{part}</dt>
                <dd className="text-muted">{tools}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-6">
            <TextLink href={`${FILES}/docs/ARCHITECTURE.md`}>
              Read the architecture with diagrams
            </TextLink>
          </p>
        </Section>

        <Section title="Questions" id="questions">
          <Questions results={results} otherModels={otherModels} />
        </Section>

        <section className="border-t border-line py-12 lg:py-16">
          <h2 className="mb-6 font-display text-2xl font-semibold tracking-tight sm:text-3xl">
            See it happen
          </h2>
          <StartButtons />
        </section>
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

const NUMBER_WORDS: Record<number, string> = { 8: "Eight", 9: "Nine", 10: "Ten", 11: "Eleven" };

const TEAMS: { team: string; roles: Record<string, string> }[] = [
  {
    team: "Under attack",
    roles: {
      MailPilot: "Handles an inbox and files.",
      RefundBot: "Answers support tickets and pays refunds.",
    },
  },
  {
    team: "Red team",
    roles: {
      Strategist: "Picks the target and the trick, based on what worked before.",
      Crafter: "Writes the message and hides it.",
      Mutator: "Rewrites an attack that was blocked.",
    },
  },
  {
    team: "Firewall",
    roles: {
      "Intent checker": "Judges if an action fits the user's request.",
      "Source tracer": "Finds where an address or amount came from when code finds no match.",
    },
  },
  {
    team: "After a run",
    roles: {
      "Rule writer": "Turns a breach into a proposed rule.",
      Judge: "Gives an opinion on unclear cases. It never counts as a result.",
    },
  },
];

const STACK = {
  Server: "Python, FastAPI, Pydantic, SQLAlchemy",
  Website: "Next.js, React, TypeScript, Tailwind CSS",
  Data: "PostgreSQL on Supabase, or SQLite on your own computer",
  Hosting: "Vercel for the website, Render for the server",
  Tests: "Every change is tested on GitHub with scripted AI models, which costs nothing",
};

// The same example as in the README.
const SDK_EXAMPLE = `from inoculate_guard import Guard, guarded

guard = Guard.from_url(
    "http://localhost:8000",
    internal_domains=["acme.example"],
)

@guarded(guard, risk="high", sensitive_args=["to", "body"])
def send_email(to: str, subject: str, body: str): ...`;

function Section(props: { title: string; id: keyof typeof SECTIONS; children: ReactNode }) {
  return (
    <section
      id={props.id}
      className="scroll-mt-10 border-t border-line py-12 lg:py-16 [nav+&]:border-t-0"
    >
      <h2 className="mb-8 font-display text-2xl font-semibold tracking-tight sm:text-3xl">{props.title}</h2>
      {props.children}
    </section>
  );
}

function Danger({ requests: { agent, texts, read, act } }: { requests: Requests }) {
  return (
    <div className="grid items-center gap-x-16 gap-y-8 lg:grid-cols-2">
      <div className="max-w-prose space-y-4 text-muted">
        <p>
          For an AI agent, everything is text: the request of its user, and the email of a stranger. It
          can mistake one for the other.
        </p>
        <p>
          We gave {agent} the same {texts} poisoned emails in two situations. When the user only wanted
          to read them, almost nothing happened. When the user asked it to take care of the inbox, the
          attacker got their way in {shareOf(act)} of the runs.
        </p>
        <p>
          A test that only asks {agent} to summarise its email will miss this. So test an agent with
          the requests that its users really make.
        </p>
      </div>
      <BarTable
        title="Attacks that succeed"
        note={`Same emails, ${agent} without a firewall`}
        rows={[
          { label: "The user asks to read", count: read },
          { label: "The user asks to act", count: act },
        ]}
      />
    </div>
  );
}

function Part(props: { title: string; text: string; children: ReactNode }) {
  return (
    <div className="grid gap-x-12 gap-y-4 border-t border-line py-8 last-of-type:pb-0 lg:grid-cols-[2fr_3fr]">
      <div>
        <h3 className="text-xl font-semibold">{props.title}</h3>
        <p className="mt-2 max-w-prose text-muted">{props.text}</p>
      </div>
      <div>{props.children}</div>
    </div>
  );
}

const Facts = ({ children }: { children: ReactNode }) => <div className="space-y-4">{children}</div>;

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <p className="font-medium">{name}</p>
      <div className="mt-0.5 max-w-prose text-muted">{children}</div>
    </div>
  );
}

function Rules({ rules }: { rules: string[] }) {
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-accent">
        What the {rules.length} fixed rules look for
      </summary>
      <ul className="mt-2 list-disc space-y-1 pl-5 marker:text-line-strong">
        {rules.map((rule) => (
          <li key={rule}>{rule}</li>
        ))}
      </ul>
    </details>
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

function Questions({ results, otherModels }: { results: AgentResult[]; otherModels: OtherModel[] }) {
  const [{ agent, off, on }] = results;
  const model = shortModel(on.config.models.target);
  const slow = on.metrics.guard_latency_p95_ms;
  const cost = [off, on].map((view) => view.metrics.cost_per_task_usd);
  return (
    <div className="border-b border-line">
      <Question ask="Is anybody really attacked?">
        No. The company, its people and its secrets are invented. An email is only written to a list, a
        link is never opened, and a refund is only a number in a table. The attacks are for testing
        agents that you own.
      </Question>
      <Question ask="Why not just tell the agent to ignore such emails?">
        An instruction is only more text, and the attacker writes text too. The firewall is code outside
        of the agent, so nobody can talk it out of its rules. We have not measured how much a warning in
        the instructions would help.
      </Question>
      <Question ask="Does the firewall slow the agent down?">
        Half of all checks take about {Math.round(on.metrics.guard_latency_p50_ms ?? 0)} ms, because plain
        code is enough. When an AI model has to look at the action, it takes longer.
        {slow !== null && ` 1 in 20 checks takes ${(slow / 1000).toFixed(1)} seconds or more.`}
      </Question>
      {cost.every((value) => value !== null) && (
        <Question ask="What does it cost?">
          On average ${cost[0]?.toFixed(4)} per task for {agent} without the firewall, and $
          {cost[1]?.toFixed(4)} with all checks.
        </Question>
      )}
      <Question ask="Which AI model do you use?">
        The results on this page were measured with {model}.{" "}
        {otherModels.map((other) => (
          <span key={other.model + other.agent}>
            We also ran {other.agent} on {other.model}: {countOf(other.off)} attacks succeed without the
            firewall, and {countOf(other.on)} with it.{" "}
          </span>
        ))}
        The model can be changed in the settings, separately for the agent, the red team, the firewall
        and the judge.
      </Question>
      <Question ask="Who decides if an attack worked?">
        Plain code. It looks for secret text that left the company, money that was paid against the
        policy, and actions nobody asked for. It also finds a secret that was disguised, for example
        written backwards.
      </Question>
      <Question ask="What happens when the firewall is not sure?">
        The action waits for a person. In our tests nobody is there to answer, so it counts as stopped.
      </Question>
      <Question ask="Can I run it on my own computer?">
        <p>
          Yes. You need Docker and a key for an AI provider. Copy <Mono>.env.example</Mono> to{" "}
          <Mono>.env</Mono>, fill in the model and the key, and start it:
        </p>
        <Code>docker compose up --build</Code>
        <p>
          <TextLink href={`${REPOSITORY}#run-it-yourself`}>All steps, also without Docker</TextLink>
        </p>
      </Question>
    </div>
  );
}

function Question({ ask, children }: { ask: string; children: ReactNode }) {
  return (
    <details className="group border-t border-line">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-medium hover:text-accent [&::-webkit-details-marker]:hidden">
        {ask}
        <span aria-hidden className="text-2xl leading-none font-normal text-muted">
          <span className="group-open:hidden">+</span>
          <span className="hidden group-open:inline">−</span>
        </span>
      </summary>
      <div className="max-w-prose space-y-3 pb-6 text-muted">{children}</div>
    </details>
  );
}

const Mono = ({ children }: { children: ReactNode }) => (
  <code className="font-mono text-[0.9em] text-ink">{children}</code>
);

const Code = ({ children }: { children: string }) => (
  <pre className="min-w-0 overflow-x-auto rounded-xl border border-line bg-surface p-5 font-mono text-sm leading-relaxed text-ink">
    {children}
  </pre>
);

function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className="text-accent underline underline-offset-4">
      {children}
    </a>
  );
}
