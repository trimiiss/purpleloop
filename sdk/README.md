# purpleloop-guard

Puts the PurpleLoop firewall in front of the tools of any Python agent.

```bash
pip install ./sdk
```

```python
from purpleloop_guard import Guard, guarded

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

Content counts as untrusted unless you pass `trusted=True`.

## Options

| Option | Default | Meaning |
|---|---|---|
| `fail_closed` | `True` | Block calls when the firewall cannot be reached |
| `internal_domains` | none | Domains that belong to you |
| `token` | none | The server's `API_TOKEN`, if it has one |
| `risk="low"` | `"high"` | Skip the intent check and secret scan for harmless tools |
| `approve` | none | Function that asks a person when the firewall wants approval |

Everything the agent reads inside `task()` is sent to the PurpleLoop server, and high-risk calls are checked by the model configured there. Run your own server if that text is private.

[examples/tool_loop.py](examples/tool_loop.py) shows a complete tool-calling loop.
