# Examples

Try Agent Cost Guard on a sample prompt:

```bash
python3 agent_cost_guard.py examples/sample-prompt.txt --runs 50 --budget 2.00
```

Expected output (abridged; price table reviewed 2026-12-21, editable examples — the full run also prints a per-model cost table before the budget check, and the $0.0008 below is the total for all 50 runs, not the per-run cost):

```text
Characters: 257
Words:      43
Lines:      5
Estimated input tokens: 64
Budget check (gpt-5-mini): $0.0008 vs $2.0000 cap — WITHIN BUDGET
```

Use your own prices instead of the built-in table:

```bash
python3 agent_cost_guard.py examples/sample-prompt.txt \
    --prices examples/my-prices.json --runs 50 --budget 2.00
```

`my-prices.json` uses USD per 1M tokens:

```json
{ "my-model": { "input": 1.00, "output": 4.00 } }
```

A run over budget exits with code 2, so the same command works as a
pre-run check in scripts and CI.
