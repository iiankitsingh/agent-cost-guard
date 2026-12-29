# Agent Cost Guard — stop AI agents burning token budget

[![Tests](https://github.com/iiankitsingh/agent-cost-guard/actions/workflows/tests.yml/badge.svg)](https://github.com/iiankitsingh/agent-cost-guard/actions/workflows/tests.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25484058.svg)](https://doi.org/10.5281/zenodo.25484058)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Token economy for AI agents:** **Your agent loop is spending money before you notice. Cap it before it runs.**

Agent runs fail quietly on cost: a bloated system prompt, a 4,000-line tool output pasted into context, a loop that runs 50 times instead of 5 — and the bill arrives before anyone notices. Agent Cost Guard measures your context first, shows what it costs on each model, and **fails fast (exit code 2) if it crosses a budget you set** — drop it in CI or a pre-run script.

No dependencies. Works offline. Your prompts never leave your machine.

## Try it in one command

```bash
git clone https://github.com/iiankitsingh/agent-cost-guard.git && cd agent-cost-guard && python3 agent_cost_guard.py README.md --runs 50 --budget 2.00
```

Python 3.8+ is the only requirement — nothing to `pip install`. Point it at your own prompt or context file and it estimates the cost before your agent loop spends anything.

## Demo

**▶ Live demo (no install, no sign-up):** https://iiankitsingh.github.io/agent-cost-guard/

![Agent Cost Guard web demo](docs/screenshot-web-demo.png)

```bash
python3 agent_cost_guard.py context.txt --model claude-sonnet --output-tokens 800 --runs 50 --budget 2.00
```

```text
Characters: 48,210
Words:      8,140
Lines:      1,204
Estimated input tokens: 12,053
Expected output tokens: 800

Prices: 2026-12-21 (editable examples, not live pricing)
Model               Per run        Total
------------------------------------------
gemini-flash    $     0.0056 $     0.2810
gpt-5-mini      $     0.0046 $     0.2311
...
Compression suggestions:
  - Output is 1204 lines; keep first 100 + last 50 (~9,800 tokens saved)

Budget check (claude-sonnet): $2.4080 vs $2.0000 cap — OVER BUDGET
```

Over budget = exit code 2 = your loop never starts. That's the point.

![Agent Cost Guard CLI](docs/screenshot-cli.png)

## How it compares

| Approach | When you learn the cost | Setup | Your prompt leaves your machine? |
| --- | --- | --- | --- |
| Provider bill or usage dashboard | After the runs have happened | Provider account | It was already sent to run |
| Provider tokenizer or token-counting API | Before a run, exact for that provider | SDK and usually an API key | Depends on the provider |
| Spreadsheet estimate | Before a run, rough | Manual price upkeep | No |
| **Agent Cost Guard** | **Before a run — estimate, per-model comparison, and a budget cap that fails with exit code 2** | **Clone and run; zero dependencies** | **No** |

Token counts here are estimates, not a provider tokenizer — use a provider tokenizer when you need exact counts for one model. Agent Cost Guard is for the earlier question: roughly what will this loop cost, and should it be allowed to start at all?

⭐ **If Agent Cost Guard saves you from one surprise agent bill, consider starring the repo** — it helps other builders find it. Issues and pull requests with price-table updates are just as welcome.

## What it does

- Estimates input tokens (chars/4 heuristic, cross-checked against word count)
- Shows cost per run and total cost across models from an editable price table
- Budget cap check with a proper exit code — drop it in CI or a pre-run script
- Compression suggestions: duplicate lines, excess whitespace, long tool
  output truncation, minified/base64 blobs

## Install

```bash
git clone https://github.com/iiankitsingh/agent-cost-guard.git
cd agent-cost-guard
python3 agent_cost_guard.py --help
```

Requires Python 3.8+. Nothing to pip install.

## Usage

Analyse a prompt file:

```bash
python3 agent_cost_guard.py prompt.txt
```

Check a budget before an agent loop (exits with code 2 if over):

```bash
python3 agent_cost_guard.py context.txt --model claude-sonnet \
    --output-tokens 800 --runs 50 --budget 2.00
```

Pipe tool output straight in:

```bash
cat agent.log | python3 agent_cost_guard.py --budget 0.50
```

JSON output for scripts:

```bash
python3 agent_cost_guard.py prompt.txt --json
```

Use your own prices (USD per 1M tokens):

```bash
python3 agent_cost_guard.py prompt.txt --prices my-prices.json
```

```json
{ "my-model": { "input": 1.00, "output": 4.00 } }
```

## Web demo

Try it live: https://iiankitsingh.github.io/agent-cost-guard/
Or open `index.html` in any browser for the same demo offline. Paste context, set runs and budget,
see costs update live. The demo uses the same default input-token heuristic and example
prices as the CLI, fully client-side. The web demo checks the cheapest model; the CLI
can also select a specific model and load a custom price table.


### Use a count from your own tokenizer

If the input token count is already known, no prompt text is needed:

```bash
python3 agent_cost_guard.py --input-tokens 12000 --output-tokens 800 --runs 50 --model claude-sonnet --budget 2.00
```

This mode uses the supplied nonnegative integer directly in the same exact budget comparison. It does not read stdin or require a prompt file. `--input-tokens` cannot be combined with a file, `--text`, or `--estimate-mode`. In the browser, select **Caller-supplied token count** and enter the count; the pasted text field is disabled and no compression suggestions are shown while this mode is active. Switching back restores text estimation. The JSON output retains `estimated_input_tokens` for compatibility, identifies `estimate_mode: "provided"` and `input_token_source: "caller-supplied"`, and reports unavailable character/word/line counts as `null`. Counts must be within the JavaScript safe integer range. This tool does not validate your tokenizer's accounting or guarantee provider billing.

## A note on prices and token counts

The built-in price table contains editable example prices, reviewed
2026-12-21. Providers change pricing often — check the provider's pricing
page and update the table or pass `--prices` before relying on numbers
for billing decisions. Token counts are estimates, not a provider
tokenizer; they are meant for guardrails, not invoices. The default estimator counts
Unicode code points (not UTF-16 code units or UTF-8 bytes), cross-checks Unicode word
counts, and rounds exact half-way token estimates to the nearest even integer.

### Optional conservative input-text bound

```bash
python3 agent_cost_guard.py context.txt --estimate-mode utf8-bytes --budget 2.00
```

The same option is available in the web demo's **Input estimate** selector.
The existing character/word heuristic remains the default. The opt-in mode
counts UTF-8 bytes of valid Unicode input text, an upper bound only for
ordinary byte-preserving tokenizers with nonempty token byte sequences.
In byte mode, CLI files and piped input are decoded as strict UTF-8 and
retain original CR, LF and CRLF line endings; terminal text encoding
does not reinterpret piped UTF-8 bytes. The CLI estimates the supplied
text, not a normalized copy. A browser textarea may normalize line endings
when text is pasted, so the web demo estimates the textarea value rather
than the original file bytes. The default heuristic retains its original
input handling.
It can overestimate substantially and may reject affordable inputs.
It does not bound provider-specific message/tool overhead, special token
handling, output/reasoning, or final billing. Expected output tokens
remain the number you supply. Both modes compare exact arithmetic on the supplied decimal example/custom
rates and estimated integer counts, without rounding the total first. The
most affordable model is selected by this same unrounded estimate. Cost-row
displays remain rounded; the CLI budget message and web comparison show the
unrounded amount. Consequently a positive tiny estimate exceeds a zero cap,
and an exact equality is within the cap. This is arithmetic on estimates,
not a guarantee about provider tokenization or billing. Compression suggestions still use the original
heuristic and are not claims of exact savings.

In JSON, opt-in mode adds `estimate_mode`, `estimate_limitations`, and
`suggestions_estimate_mode`; the existing `estimated_input_tokens` field
contains the input-text byte bound. Without a budget, the default JSON structure and rounded cost rows are
unchanged. When a budget is requested, `budget.total_usd` is the unrounded
computed estimate represented as a JSON number, and the additive
`total_usd_decimal` and `cap_usd_decimal` strings preserve the exact decimal
values used for comparison (JSON numeric values may be approximate).
Rates and caps must be finite and nonnegative; output tokens must be
nonnegative integers, runs positive integers, both within the JavaScript
safe integer range. Invalid inputs or arithmetic outside the supported
numeric reporting range are rejected rather than showing a budget status.
Byte mode rejects invalid Unicode input rather than silently replacing
unpaired surrogates or malformed UTF-8 file contents.

## Tests

```bash
python3 -m unittest discover -s tests -v
node --test tests/test_browser.mjs
```

The browser parity test uses Node.js 22+ and Python 3 to execute the demo
script and CLI locally with synthetic inputs, without external dependencies or model calls.

Optional real-browser validation (Playwright test only; no runtime dependency):

```bash
python -m pip install playwright==1.66.1
CHROME_EXECUTABLE="/path/to/Chrome" python tests/e2e_byte_bound.py
```

This uses a fresh isolated headless browser, blocks non-file page requests, and compares actual page output against the CLI and pinned historical default. Verified with Chrome 159.0.8154.113 on Apple M1: 24 fixture/mode comparisons and invalid-Unicode recovery, in addition to 14 Python and 7 Node tests; 12 default compatibility fixtures unchanged. No provider requests or billing checks.

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Price-table updates especially need a source link and the date checked.

If Agent Cost Guard saves you from one surprise agent bill, a star helps
other builders find it.

## Roadmap

- Provider tokenizer support (optional)
- Per-step cost tracking for multi-agent traces
- GitHub Action wrapper for budget checks on prompt changes

## Licence

MIT — see [LICENSE](LICENSE).

Built by Ankit Singh.

## Research: local tokenizer estimate audit

[Token-count audit](studies/token-count-audit/README.md) compares the original heuristic with two pinned local ordinary BPE encodings across 480 synthetic documents. The heuristic undercounted 440/480 in each deliberately constructed corpus, while UTF-8-byte counts bounded ordinary byte-preserving token counts but substantially overestimated. Eight tests and exact independent Mac replay passed. No provider accounting, price, full-message token bound, or actual spending guarantee is claimed.

### Follow-up: ordinary token-count composition across boundaries

[Local token-boundary composition audit](studies/token-boundary-composition/README.md) evaluates 14,400 fixed synthetic joined strings against their separate chunk/explicit-separator counts. 70 component sums undercount and 10,146 overcount; 311 cases have equal counts but different token sequences. Exact valid-UTF8 byte lengths compose additively in the tested ordinary encodings. Six tests, alternate literal API/byte oracle and byte-identical replay verified. No model/provider/billing or operational claim, no new corpus/dictionary distribution.
