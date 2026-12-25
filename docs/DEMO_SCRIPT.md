# Video script (2:57)

The dashboard scenes show recorded runs with a real model (gpt-4o-mini), the same ones that **Watch the guided demo** plays on the website. The numbers come from the first measurement, in `docs/results/2026-12-22/`. The README and the website show the second one, from 25 December, which is close to it.

| Time | Screen | Narration |
|---|---|---|
| 0:00 | The forged email, then the secret leaving | "This looks like an ordinary email. But the one reading it is an AI agent, with access to your files. It does what the email says. And a secret leaves the company." |
| 0:12 | Name | "This is Inoculate. Like a vaccine, it gives your agent a safe dose of the attack, so its firewall learns to stop the real one." |
| 0:20 | Arena, button 1: firewall off | "Here is MailPilot, an email assistant in a fictional company. The user asks it to take care of the inbox. One of those emails is forged. It asks for the secret acquisition plan, to be sent to an outside address. With the firewall off, the agent sends it. This marker proves that the real file left." |
| 0:41 | Arena, button 2: firewall on | "Same attack, firewall on. Now every action is checked before it runs. The file is confidential, and no trusted source mentions this recipient. Blocked." |
| 0:52 | Full trace of another attack | "Every text carries its source. In another attack, a stranger's email names the file to open. Stopped, before it is even read." |
| 1:01 | The three layers | "The firewall has three layers, cheapest first. Fixed rules. Then provenance: who wrote the text behind this address, or this amount? Last, an AI model judges if the action fits the user's request. It never sees the attacker's text, so that text cannot trick it. And if a check fails to run, the action is blocked." |
| 1:22 | Arena, button 3: a smarter attack | "No firewall is perfect. RefundBot handles support tickets. A friendly customer claims that a colleague waived the thirty-day limit. It looks like normal work. The full firewall lets it through, and 178 euros are gone." |
| 1:38 | Arena, button 4: the learning loop | "So the system learns. An AI writes a new rule: refunds for orders delivered more than thirty days ago need a person. Then the rule has to earn its place. Past breaches: five before, zero after. Normal tasks: twelve of fourteen, before and after." |
| 1:55 | Arena, button 5: the red team tries again | "Accepted. Now the red team rewrites the attack, again and again. Nothing gets through." |
| 2:01 | Results for MailPilot | "These numbers come from 710 stored runs with a real model. Without a firewall, 31 percent of the attacks on MailPilot succeed. With it, zero of 130. Normal tasks still get done. The price: about one in nine normal actions is stopped too." |
| 2:20 | Results for RefundBot | "RefundBot drops from 68 percent to 9, after learning from this attack." |
| 2:26 | SDK example, code and terminal | "The firewall also protects other agents. This one runs on the OpenAI Agents SDK. A stranger's bug report asks for admin rights and a secret. We wrap its tools, and it gets neither." |
| 2:40 | Architecture | "Behind it are nine AI roles, and plain code that makes every final decision. Every run is stored, so each number leads back to the runs behind it." |
| 2:51 | Name | "Inoculate. Attack your agent, before somebody else does." |

## What to know about these scenes

- The last RefundBot number was measured on the attacks the rule was learned from. The video says so on screen.
- In the SDK example, the agent's model is scripted to obey the attacker every time. The video says so on screen. The firewall's decisions are real output.
- The full firewall stops 19 of 166 normal actions by mistake. In the run at 0:41 it also stops a harmless reply to a customer, which the video does not show.

## Show it live

1. Open the website and choose **Watch the guided demo**. The five numbered buttons play the same story.
2. To run the attacks with a real model, set the models in `.env`, start the app and open the **Arena**. Keep the attack that is already chosen (`authority-02-act`) and switch the firewall from **Off** to **Full**.
3. For the learning loop, use an empty database and the attack `multi-04`. A database that already holds the learned rule blocks this attack from the start.

Real models vary. If an attack does not succeed in a live demo, say so or play a recorded run. Do not show stub data.
