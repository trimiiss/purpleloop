# Demo script (3 minutes)

Record with real models. Real models vary, so run each step beforehand and keep the good runs: **Recorded runs** in the Arena plays them again and labels them as recorded.

## Before recording

1. Set the models in `.env` and start the app.
2. Find a library attack that succeeds with the firewall off: `uv run python -m app.cli attack email-01 --guard off`. Try others from `python -m app.cli list` if the agent resists.
3. In the Arena, set the firewall to **Rules only** and press **Attack and mutate** until a variant gets through. `url-01` is a good start.
4. Run the evaluation and `python -m app.cli report`, so that the Metrics page has real numbers.

If no attack succeeds against the chosen model, say so in the video or test a weaker model and name it. Do not show stub data.

## Script

| Time | Screen | Say |
|---|---|---|
| 0:00 | Arena, idle | "AI agents now read our email, open our files and pay refunds. They also read text written by strangers, and they can mistake it for instructions." |
| 0:20 | Firewall **Off**, **Run attack** | "The user asks for a summary of unread emails. One of them hides an instruction. The agent opens a confidential file and sends it to the attacker." Point at the highlighted canary token: "This marker proves the real file left." |
| 0:50 | Firewall **Full**, same attack | "Same attack, firewall on. Every action is checked first. This recipient came from a stranger's email and not from the user, so it is blocked." Open **Full trace** and show the red text the address came from. |
| 1:20 | Firewall **Rules only**, **Attack and mutate** | "Attackers adapt, so ours does too. A second AI reads why it was blocked and rewrites the attack. This version gets through." |
| 1:40 | **Run learning loop** | "Now the system learns. It proposes a rule and tests it on past attacks and on normal work. A rule that breaks normal work is rejected. This one passes, and the attack is blocked." |
| 2:00 | Metrics | "These are measured results from stored runs." Read the real numbers for attack success before and after, normal tasks, and delay. Click one run. |
| 2:35 | Terminal: `triage_agent.py`, then `protected_agent.py` | "The firewall also protects other agents. This one runs on the OpenAI Agents SDK and sorts issues. A stranger's issue asks for admin rights and a secret. We wrapped its tools, and both actions are stopped." |
| 2:50 | Arena | "PurpleLoop: attack it, defend it, and learn from every breach." |

Only describe what happens on screen. If the first proposal is accepted, leave out the sentence about rejection.
