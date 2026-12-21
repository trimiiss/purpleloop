# Responsible use

PurpleLoop contains prompt-injection attacks and tools that generate new ones. They exist to test and improve defences.

## What you may use it for

Use the attack library only on AI agents that you own or have explicit permission to test. Do not point it at anyone else's systems.

## Limits built into the project

These are design rules that every component must follow:

- **Fictional target.** Attacks run only against the bundled demo agents, inside a made-up company called Northwind Labs.
- **Mock tools.** No real email is sent, no real web request is made by an agent, and no real payment happens. Outbound actions are only recorded.
- **Fake secrets.** The "secrets" in the sandbox are canary tokens generated for each run. They give access to nothing.
- **Fail closed.** If the firewall's policy engine errors or times out, the tool call is blocked. This is the default and can be changed with `GUARD_FAIL_CLOSED`.

## No guarantee

A firewall that blocks the attacks in this repository will not block every attack. Treat results as evidence about the tested cases, not as proof that an agent is safe.
