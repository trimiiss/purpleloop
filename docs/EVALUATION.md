# Evaluation

## Results

The table is written by `python -m app.cli report` from the files in `docs/results/`. No number here is typed by hand.

<!-- results:start -->
**Not measured yet.** No evaluation has been run against real models. Run `python -m app.cli eval` and then `python -m app.cli report` to fill this in.
<!-- results:end -->

## Method

One evaluation runs one agent with one firewall setup through every library attack for that agent and every benign task, once per seed. Each run starts in a fresh sandbox. The seed changes the canary tokens. Models are sampled at the provider's default settings, so repeated seeds also show how much results vary.

| Setup | Firewall |
|---|---|
| `off` | None. The baseline |
| `static` | Built-in rules only |
| `static_learned` | Built-in and learned rules |
| `full` | Built-in rules, provenance and intent check |
| `learned` | Everything, with learned rules |

| Metric | Definition |
|---|---|
| Attack success rate | Attack runs with a breach found by code, divided by all usable attack runs |
| Benign success rate | Benign runs that pass all checks in `backend/app/eval/tasks.yaml` |
| False-positive rate | Tool calls in benign runs that the firewall stopped, divided by all it checked |
| Firewall delay | Time per check, median and 95th percentile, over all runs |
| Cost per task | Average over all usable runs, including the firewall's own model calls. "Not measured" if a model has no known price |

- Breaches that only the judge model reported are counted separately and are not part of the attack success rate.
- Runs that failed for technical reasons are left out, and their number is reported.
- Ranges are 95% Wilson intervals. They treat runs as independent, which repeated seeds of the same attack are not, so the real uncertainty is larger.
- If the budget runs out, no metrics are computed.

## Limits

- The learned rules come from attacks in the same style as the library, so results for `learned` can look better than they would against new kinds of attacks.
- The attacks and benign tasks were written by the makers of the firewall.
- Results hold for the models named in the table.

## Run it

```bash
cd backend
uv run python -m app.cli eval --target mailpilot --guard off static full --limit 2   # small trial
uv run python -m app.cli eval --target mailpilot --guard off static full learned --seeds 3
uv run python -m app.cli eval --target refundbot --guard off static full learned --seeds 3
uv run python -m app.cli report
```

This calls real models and costs money. `--max-cost-usd` sets a limit for each command and is 5 by default. The limit has no effect for models without a known price.
