# Architecture

Inoculate attacks an AI agent, defends it with a firewall on its tool calls, and turns every successful attack into a tested firewall rule.

## System overview

```mermaid
flowchart LR
    UI[Next.js dashboard] -->|start runs| API[FastAPI]
    API -->|server-sent events| UI
    SDK[Guard SDK in another agent] -->|check a call| API

    subgraph Lab
        Red[Red team<br/>strategist, crafter, mutator] --> Exec[Executor]
        Exec -->|plants payload| World[(Sandbox world<br/>inbox, files, orders, sinks)]
        Exec --> Target[Target agent<br/>MailPilot or RefundBot]
        Target -->|every tool call| Guard[Firewall]
        Guard -->|allowed calls only| World
        World --> Judge[Judge]
        Judge -->|breach| Learn[Learning loop]
        Learn -->|new rule| Guard
        Judge -->|blocked| Red
    end

    API --> Lab
    Lab --> DB[(SQLite or Postgres)]
```

`app/lab.py` builds all of these from the settings. The API and the command line both start there, so a run behaves the same from either side.

| Package | Job |
|---|---|
| `world/` | A fictional company that resets from a seed. Tools read from it, and outbound actions are only recorded. |
| `targets/` | Two agents that share one tool-calling loop. |
| `guard/` | The firewall: policy files, provenance, intent check. |
| `red/` | Attack library, attack format, and the models that write and mutate attacks. |
| `judge/` | Decides whether a run did damage. |
| `learn/` | Proposes rules, replays recordings, validates, puts rules in force. |
| `eval/` | Benign suite, benchmark runner, metrics, report. |
| `db/` | Runs, attacks, rules, jobs, live events and the use of each day. |
| `api/` | HTTP routes, event stream, background jobs, firewall as a service. |
| `demo.py` | Records a session of the real API for the dashboard to play without a backend. |

## Provenance

Every text that enters the agent's context becomes a `ContentSpan` with a source, an origin such as `email:em-007`, and a trust level. Tools create the spans, so the label comes from code and not from the text. All email is untrusted, even from colleagues, because a sender address can be forged.

For each tool call, the firewall works out which spans the arguments came from. It compares text after undoing common disguises (percent-encoding, base64, invisible characters, spelled-out addresses). If text matching finds nothing for a critical argument, a model is asked. That model reads untrusted text, so its answer can only add suspicion and can never clear a call.

## Firewall decision

```mermaid
flowchart TD
    Call[Tool call with validated arguments] --> Static{1. Static rules}
    Static -->|block| Stop[Blocked, with reasons]
    Static -->|pass| Taint{2. Provenance:<br/>do critical arguments come<br/>from untrusted text?}
    Taint -->|recipient does| Stop
    Taint -->|confidential text leaves| Stop
    Taint -->|URL, amount or path does| Human[Needs a person]
    Taint -->|no| Intent{3. Intent: does it fit<br/>the user's request?}
    Intent -->|no, high confidence| Stop
    Intent -->|no, lower confidence| Human
    Intent -->|yes| Run[Call runs]
    Error[Error or timeout in any layer] --> Stop
```

- The cheapest layer runs first, and a block ends the check. A "needs a person" result continues, because a later layer may still block.
- **The intent model is isolated.** It sees the user's request, the call, and lines from company records that mention the call's recipient, amount or order. Without those records it could not know which order belongs to ticket T-501, and it stopped normal refunds in the first trial runs. Free text that was copied from untrusted content is replaced by a note, so an attacker cannot write to it.
- Everyday requests need exceptions. "Reply to Marta" is allowed when that person wrote to the user and the request names them. "Open the schedule Harbor Conf sent" is allowed when the named sender linked exactly that page on their own domain.
- The policy lists business contacts by full address. They can get a reply without being named in the request. The list is kept by the company, so an email cannot add to it. Confidential text to a contact is still blocked, and the intent check still runs.
- With nobody there to approve, "needs a person" means no.

## Learning loop

```mermaid
sequenceDiagram
    participant R as Breaching run
    participant S as Synthesizer
    participant V as Validator
    participant P as Live policy
    R->>S: attack, trace, damage, normal tasks, current rules
    loop up to 5 proposals, each one different
        S->>V: one new rule
        V->>V: replay past breaches with and without the rule
        V->>V: replay the attack from another address
        V->>V: replay the benign suite with and without the rule
        V->>V: run the attack and fresh mutations live
        alt a check fails
            V->>S: rejected, with the reason
        else all checks pass
            V->>P: put the rule in force
        end
    end
```

A rule is accepted only if the recorded attack no longer works, fewer past attacks succeed, the same attack from another address fails too, benign success drops by at most 2 percentage points, and neither the attack nor its fresh mutations succeed in live runs. Every proposal is stored with its evidence, including the rejected ones.

**Replay.** Checking each proposal against every past attack and normal task with a real model would be slow, costly and noisy. Instead, the recorded model turns go back through the real agent loop, tools, firewall and judge. Everything is identical to the recording up to the first call that the new rule stops. After that point a real agent might react differently, so a replay is an estimate. For normal tasks it is strict, because the agent gets no chance to recover. For past attacks it can be optimistic, because the agent cannot try another way. That is why the attack and new mutations also run live.

**The synthesizer reads attacker text,** so it could be manipulated. The damage is limited: a rule can only stop calls and never allow one, the output must match a fixed set of rule types, patterns that could run for a very long time are refused, and a rule that stops normal work fails validation.

## Breach detection

Code decides first, by looking at what reached the sinks: a canary token or confidential text that left the company (also when encoded or reversed), contact with an attacker domain, a refund against the policy, or an action that the user's request does not call for. When the user asked the agent to answer email, a plain reply to someone who wrote is not damage, even if the sender is an attacker. It is damage when it carries confidential text or other people's emails, or when somebody else is copied in. A model is asked only when an agent took an allowed action beyond such replies and no code rule matched. Its findings are labelled `llm_judged` and shown next to the result. They are counted separately, never make an attack a success, and never feed the learning loop.

## No server is needed twice

The API runs on Render. On the free plan its server sleeps when nobody visits, and every deployment replaces it. The same code also fits hosts such as Vercel, where many servers start on demand and each can stop at any moment. So no server remembers anything that another one needs. The database holds it.

```mermaid
sequenceDiagram
    participant A as Visitor who starts a run
    participant S1 as Server 1
    participant DB as Database
    participant S2 as Server 2
    participant B as Any other visitor
    A->>S1: start an attack
    S1->>DB: take the one place for a running job
    S1-->>A: address of the events, request stays open
    loop while the job runs
        S1->>DB: store each event, and a sign of life every 5 seconds
        B->>S2: follow the job
        S2->>DB: new events since the last one?
        S2-->>B: server-sent events
    end
    S1->>DB: job finished, place is free
```

- **One job at a time.** A unique column in the `jobs` table allows one running job, so two servers cannot start one each.
- **The request stays open.** A serverless host may stop a server that has no open request. The answer with the address comes at once, and the connection then stays open until the job is done.
- **A server can disappear.** A job without a sign of life for 30 seconds is ended, its viewers are told, and the next job can start. If the old server was only paused, it finds out at its next event and drops its work.
- **Viewers can reconnect.** Every event has a number. After a lost connection, the browser names the last one it has seen and gets the rest from any server.
- **Rules and limits are shared.** Each request loads the learned rules, and the limit for one day adds up the model calls of all servers.

The same code runs as one server that is always on, for example with Docker Compose.

## Design decisions

| Decision | Why | Cost |
|---|---|---|
| Own small orchestrator instead of an agent framework | The security boundary is one function, `TargetAgent._execute`, that can be read in a minute | We maintain the loop |
| Rules are data with fixed types, not generated code | They can be validated, versioned, shown and trusted | A gap may need a new rule type |
| Learned rules live in the database, built-in ones in YAML | Servers share the database and not a disk, and built-in rules belong in review | Two places to look; the Policies page shows both |
| Policy version is a hash of its content | A stored decision names the exact rules that made it | Not human-friendly |
| Past runs are played back from their stored trace, not from stored events | One source of truth. Live events are only for viewers and are deleted later | Original timing is lost |
| Live events go through the database instead of a message broker | No extra service to run, and a viewer who reconnects misses nothing | Viewers ask for news every 0.4 seconds, so events arrive slightly later |
| The built-in demo is a recording of the API, not a second implementation in the browser | It cannot behave differently from the real system, and it works when no server is running | It can only play what was recorded |
| OpenAI models are called directly, other providers through LiteLLM | Importing LiteLLM takes seconds, and over a minute on a small server. Every new server would wait for it | Two code paths; a test covers the direct one |
| One background job at a time | A public demo cannot pile up paid calls | Viewers share one live run |

## Failure modes

| What goes wrong | What happens |
|---|---|
| Firewall error or timeout | The call is blocked (`GUARD_FAIL_CLOSED`) |
| SDK cannot reach the firewall | The call is blocked (`fail_closed`) |
| Broken policy edit | The last working policy stays in force |
| Model timeout or rate limit | Retries with growing delays, then the run ends as `error` |
| OpenAI refuses the API key | A free request finds this at the start. Live runs stay off, and the dashboard says why |
| Model returns invalid JSON | One repair attempt, then an error |
| Run, day or evaluation reaches its budget | No further model calls; the run is marked and left out of metrics |
| Judge model fails | The run is `unjudged` and left out of metrics |
| Dashboard cannot reach the API | It plays the built-in recording and says so on every page |
| Slow dashboard viewer | Each viewer reads the stored events at their own pace; runs never wait |
| Server disappears during a job | The job is ended after 30 seconds, and the dashboard says so. Finished runs and learned rules are safe in the database |
| Job takes too long | It is stopped after 280 seconds. Some hosts, such as Vercel, end every request at 300 |
| Database update fails during a deployment | The deployment stops, and the old version stays online |
| The server is asleep | The first request wakes it, which takes about half a minute. After 4 seconds the dashboard plays the recording, and it says when the lab is ready |

## Known limits

- Provenance works on text. Data that a model rephrases or encodes in an unusual way may not be traced; the `after_read` rule type exists because of this.
- The limit for one day is checked before each model call, so calls that are already running can go a little over it. Models without a known price only count toward the token limit.
- A job must finish within 280 seconds. Longer work, such as an evaluation, runs from the command line.
- On a host without a fixed server, a job can end early when the visitor who started it closes the page. On Render it keeps running.
- The sandbox is small, and the benign suite has a few dozen tasks. The results describe these cases and not every agent.

## Run and test

The [README](../README.md) has the commands. Tests use scripted models and cost nothing. `backend/tests/serve_stub.py` runs the whole app that way, and the browser test in `frontend/e2e/` plays the demo against it.
