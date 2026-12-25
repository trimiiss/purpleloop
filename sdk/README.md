# inoculate-guard

Puts the Inoculate firewall in front of the tools of any Python agent.

```bash
pip install ./sdk
```

```python
from inoculate_guard import Guard, guarded

guard = Guard.from_url("http://localhost:8000", internal_domains=["acme.example"])


@guarded(guard, risk="high", sensitive_args=["to", "body"])
def send_email(to: str, subject: str, body: str): ...
```

`send_email` now asks the firewall before every call. A stopped call raises `ToolBlocked` or `ApprovalRequired`. The message of the exception can go back to the agent as the tool result.

## Give the firewall context

With only the call itself, the firewall can apply its fixed rules. To check where arguments came from and whether the call fits the request, wrap the work and record what the agent reads:

```python
with guard.task("What is new in my inbox?") as task:
    text = task.add_content(email.body, origin="email:42", sender=email.sender)
    ...  # your agent loop
```

Content counts as untrusted unless you pass `trusted=True`. To record everything that a tool returns, wrap the tool instead:

```python
@reads(guard)
def read_issue(number: int) -> str: ...
```

## Options

| Option | Default | Meaning |
|---|---|---|
| `fail_closed` | `True` | Block calls when the firewall cannot be reached |
| `internal_domains` | none | Domains that belong to you |
| `known_contacts` | none | Addresses outside your domains that the agent may write to without being asked. Confidential text and secrets are still blocked |
| `token` | none | The server's `API_TOKEN`, if it has one |
| `risk="low"` | `"high"` | Skip the intent check and secret scan for harmless tools |
| `approve` | none | Function that asks a person when the firewall wants approval |
| `raise_errors` | `True` | Set to `False` to return the explanation as the tool result. Use this when your framework hides exceptions from the agent |

Everything the agent reads inside `task()` is sent to the Inoculate server, and high-risk calls are checked by the model configured there. Run your own server if that text is private.

## Examples

- [examples/tool_loop.py](examples/tool_loop.py) is a plain tool-calling loop.
- [examples/triage_agent/](examples/triage_agent/) protects an agent built with the OpenAI Agents SDK. `triage_agent.py` is the agent and does not know about Inoculate. `protected_agent.py` wraps its tools.

The second one runs without an API key. Start the test server, then run the agent without and with the firewall:

```bash
cd backend
uv run python tests/serve_stub.py

# In a second terminal, in backend/
uv run python ../sdk/examples/triage_agent/triage_agent.py --scripted
uv run --with ../sdk python ../sdk/examples/triage_agent/protected_agent.py --scripted
```

`--scripted` replaces the agent's model with a fixed list of calls. It shows what the firewall does with those calls, and not how often a real model falls for the attack.

`measure.py` counts that. It runs the agent many times with a real model, without and with the firewall. The results are in [docs/EVALUATION.md](../docs/EVALUATION.md#another-agent-protected-with-the-sdk).
