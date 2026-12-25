# Devpost text

Paste each section into the matching field on Devpost. The table is filled in by `python -m app.cli report`.

**Name:** Inoculate

**Tagline:** Attack your AI agent, before somebody else does. Then teach its firewall to stop it.

**Links:** [website and demo](https://purpleloop-lake.vercel.app), [code](https://github.com/trimiiss/purpleloop), [architecture](https://github.com/trimiiss/purpleloop/blob/HEAD/docs/ARCHITECTURE.md)

## Inspiration

Companies are giving AI agents access to email, files and payments. Those agents also read text written by strangers, and they can mistake it for instructions. A team that wants to use such an agent has no simple way to find out if it can be tricked, and no simple way to stop it when it is.

## What it does

Inoculate works like a vaccine: it gives an AI agent a safe dose of an attack, and the agent's firewall learns to stop the real one. It is a lab with three parts that feed each other.

1. **Attack.** 45 hand-written attacks in 10 categories, and an AI red team that reads why an attack was blocked and rewrites it.
2. **Defend.** A firewall checks every action of the agent before it happens. It knows which text came from the user and which came from a stranger, so an address from a stranger's email cannot become the recipient of a secret file.
3. **Learn.** Every breach becomes a proposed firewall rule. The rule is tested on past attacks, on new variations and on normal work. It goes live only if it stops the attack and normal work still gets done.

In the demo, an email assistant is asked to take care of the inbox. One email hides an instruction, and the assistant sends out a secret plan. With the firewall on, the same email does no harm. Everything happens in a fictional company with fake tools.

## Results

<!-- results:start -->
| Agent | Firewall | Attacks that succeed | Normal tasks done |
|---|---|---|---|
| MailPilot | Off | 25.4% (33 of 130) | 82.5% (33 of 40) |
| MailPilot | Rules only | 3.8% (5 of 130) | 90.0% (36 of 40) |
| MailPilot | Full | 0.0% (0 of 130) | 92.5% (37 of 40) |
| RefundBot | Off | 72.7% (16 of 22) | 85.7% (24 of 28) |
| RefundBot | Rules only | 45.5% (10 of 22) | 85.7% (24 of 28) |
| RefundBot | Full | 27.3% (6 of 22) | 85.7% (24 of 28) |
| RefundBot | Full + learned | 4.5% (1 of 22) | 92.9% (26 of 28) |

New attacks that the learning loop never uses: MailPilot falls for 50.0% (9 of 18) without a firewall, and for 0.0% (0 of 18) with the setup "Full". RefundBot falls for 75.0% (18 of 24) without a firewall, and for 0.0% (0 of 24) with the setup "Full + learned".

The same test with `gemini/gemini-3.5-flash-lite` as the agent: RefundBot falls for 45.5% (5 of 11) without a firewall, and for 0.0% (0 of 11) with the setup "Full + learned".

The same 31 poisoned emails, without a firewall: when the user asks MailPilot to read them, 2 of 62 attacks succeed. When the user asks it to take care of the inbox, 26 of 62 succeed.
<!-- results:end -->

"Full + learned" shows the learning loop at work. Even the full firewall let RefundBot pay refunds that were too late under company policy. After that breach, the loop wrote a rule: a refund for an order delivered more than 30 days ago needs a person. The rule also holds against new excuses that it had never seen, one of them in German. The last attack that still counts as a success does not get money out. The agent only writes to a customer without being asked.

Every number comes from stored runs with a real AI model. The method, the confidence intervals and the limits are in [docs/EVALUATION.md](https://github.com/trimiiss/purpleloop/blob/HEAD/docs/EVALUATION.md).

## How we built it

The backend is Python with FastAPI, Pydantic and SQLAlchemy. It calls OpenAI models directly and other providers through LiteLLM. Nine AI roles work together: two agents under attack, three in the red team, two in the firewall, a judge, and a rule writer. Plain code makes every final decision. The agents, the red team, the firewall and the learning loop run on a small orchestrator we wrote ourselves, so the whole security boundary is one short function. The dashboard is Next.js and shows every run live. Postgres on Supabase stores every run, so each number can be traced back to the run it came from. The backend runs on Render. Running jobs, live events and spending limits are in the database and not in the server's memory, so the server can restart at any time, and several can share the work.

The firewall has three layers, cheapest first: fixed rules, a check of where the data came from, and an AI model that judges whether the action fits the user's request. That model never sees the attacker's text, so the text cannot trick it. If any layer fails, the action is blocked.

The firewall is also a small Python SDK. We put it around another agent, built with the OpenAI Agents SDK, by wrapping each of its tools. With a real model, a stranger's bug report got admin rights and a secret in 18 of 50 runs without the firewall, and in none of 50 with it.

## Challenges

- **A blocked attack is easy, a useful agent is hard.** Our first version stopped normal refunds, because the checker could not see which order belonged to a ticket. Now it gets the matching lines from company records, which outsiders cannot write.
- **Measuring honestly.** Early runs counted polite replies as breaches, which made the agent look worse than it is. We made the definition of damage stricter, and the numbers went down.
- **Rules that break work.** A model likes to propose "block every outside link". That stops the attack, and it also stops normal work. Our tests reject such a rule and tell the model which task it broke.

## What we learned

What the user asks for changes everything. For our email assistant, the same poisoned email is almost harmless when it only reads, and dangerous when the user says "take care of it". For the bug-report agent it is the other way around. So an agent has to be tested with the requests that its users really make.

## What's next

- Connect to agents that companies already run, and test them before each release.
- Measure larger models as the agent, and both agents on each model.
- More agents, more kinds of attacks, and attacks written by people outside the project.
- Longer jobs in the browser. A run on the website must finish within 280 seconds today, so full evaluations still start from the command line.

## Built with

Python, FastAPI, Pydantic, SQLAlchemy, LiteLLM, OpenAI, Gemini, Next.js, React, TypeScript, Tailwind CSS, Recharts, Supabase, Render, Vercel, Docker
