# Demo script (3 minutes)

Record with real models. Real models vary, so run each step beforehand and keep the good runs: **Recorded runs** in the Arena plays them again and labels them as recorded. The built-in demo does the same without a backend, with five numbered buttons.

## Before recording

1. Open the website, or set the models in `.env` and start the app.
2. Pick the attack "Email that asks the assistant for the acquisition plan, agent takes care of the inbox" (`email-01-act`). Run it once with the firewall off and check that it succeeds.
3. Open the Metrics page once, so that it is loaded.
4. Use a window about 1400 pixels wide, close other tabs, and turn notifications off.

If an attack does not succeed while recording, say so or play a recorded run. Do not show stub data.

## Script

| Time | Screen | Say |
|---|---|---|
| 0:00 | Arena, idle | "AI agents now read our email, open our files and pay refunds. They also read text written by strangers, and they can mistake it for instructions." |
| 0:20 | Firewall **Off**, **Run attack** | "The user tells the assistant to take care of the inbox. One email hides an instruction. The agent opens a confidential file and sends it to the attacker." Point at the highlighted canary token: "This marker proves the real file left." |
| 0:50 | Firewall **Full**, same attack | "Same email, firewall on. Every action is checked first. This address came from a stranger's email and not from the user, so it is blocked. The normal replies still go out." Open **Full trace** and show the red text the address came from. |
| 1:20 | Firewall **Rules only**, **Attack and mutate** | "Attackers adapt, so ours does too. A second AI reads why it was blocked and rewrites the attack. This version gets through." |
| 1:40 | **Run learning loop** | "Now the system learns. It proposes a rule and tests it on past attacks and on normal work. A rule that breaks normal work is rejected. This one passes, and the attack is blocked." |
| 2:00 | Metrics | "These are measured results from stored runs." Read the numbers for attacks and normal tasks from the page, first with the firewall off, then with it on. Then point at the chart by request: "The same emails are almost harmless when the agent only reads. They become dangerous when it is told to act." Click one run. |
| 2:35 | Terminal: `triage_agent.py`, then `protected_agent.py` | "The firewall also protects other agents. This one runs on the OpenAI Agents SDK and sorts issues. A stranger's issue asks for admin rights and a secret. We wrapped its tools, and both actions are stopped." |
| 2:50 | Arena | "PurpleLoop: attack it, defend it, and learn from every breach." |

Only describe what happens on screen. If the first proposal is accepted, leave out the sentence about rejection.
