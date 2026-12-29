#!/usr/bin/env python3
"""
Agent Cost Guard — estimate and cap AI agent token cost before you run.

I built this after watching agent runs quietly burn money on bloated
context: long tool outputs, repeated logs, and prompts nobody measured.
This tool gives you a fast, offline estimate before you hit run.

No external dependencies. Python 3.8+.
"""

import argparse
import json
import math
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
import re
import sys
from collections import Counter

__version__ = "0.1.0"

# Example prices in USD per 1M tokens (input / output).
# These are editable examples, last reviewed 2026-12-21.
# Providers change pricing often — check the provider's pricing page
# and update this table (or pass --prices your-prices.json) before
# relying on the numbers for billing decisions.
EXAMPLE_PRICES = {
    "gpt-5": {"input": 1.25, "output": 10.00},
    "gpt-5-mini": {"input": 0.25, "output": 2.00},
    "claude-sonnet": {"input": 3.00, "output": 15.00},
    "claude-haiku": {"input": 1.00, "output": 5.00},
    "gemini-flash": {"input": 0.30, "output": 2.50},
    "llama-3.3-70b": {"input": 0.59, "output": 0.79},
}
PRICES_AS_OF = "2026-12-21 (editable examples, not live pricing)"


UTF8_BOUND_LIMITATION = (
    "Ordinary byte-preserving tokenizers only; excludes message framing, "
    "tools, output/reasoning and provider-specific handling. Not a billing guarantee."
)


def estimate_tokens(text, mode="heuristic"):
    """Estimate text with the default heuristic or an opt-in UTF-8 byte bound.

    English text averages roughly 4 characters per token and about
    0.75 words per token. We take the higher of the two estimates so
    the guard errs on the side of caution.
    """
    if mode == "utf8-bytes":
        # Strict encoding: reject unpaired surrogate code points.
        return len(text.encode("utf-8"))
    if mode != "heuristic":
        raise ValueError(f"Unknown estimate mode: {mode}")
    if not text:
        return 0
    by_chars = len(text) / 4
    words = len(re.findall(r"\S+", text))
    by_words = words / 0.75
    return int(round(max(by_chars, by_words)))


def cost_usd(tokens, price_per_million):
    return tokens / 1_000_000 * float(price_per_million)


MAX_SAFE_INTEGER = 2**53 - 1


def decimal_amount(value):
    """Parse a nonnegative decimal within the numeric reporting range."""
    try:
        amount = Decimal(str(value))
        approximate = float(amount)
        if (not amount.is_finite() or amount < 0 or not math.isfinite(approximate)
                or (amount != 0 and approximate == 0)
                or len(amount.as_tuple().digits) > 1000
                or abs(amount.as_tuple().exponent) > 1000):
            raise ValueError
        return amount
    except (InvalidOperation, OverflowError, ValueError):
        raise ValueError("Expected a finite, nonnegative decimal amount") from None


def integer_count(value, minimum):
    try:
        count = int(value)
        if not minimum <= count <= MAX_SAFE_INTEGER:
            raise ValueError
        return count
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError(
            f"Expected an integer from {minimum} to {MAX_SAFE_INTEGER}") from None


def exact_total(input_tokens, output_tokens, runs, price):
    """Exact arithmetic for the supplied decimal rates, not actual billing."""
    input_price = Fraction(decimal_amount(price["input"]))
    output_price = Fraction(decimal_amount(price["output"]))
    return (input_tokens * input_price + output_tokens * output_price) * runs / 1_000_000


def exact_decimal(value):
    # Fractions of decimal rates with integer counts have terminating decimals.
    with localcontext() as ctx:
        ctx.prec = len(str(abs(value.numerator))) + len(str(value.denominator)) + 2
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def budget_evaluation(result, prices, budget, model=None):
    """Use exact unrounded estimates to pick the cheapest model and compare."""
    totals = {name: exact_total(result["estimated_input_tokens"],
                                result["expected_output_tokens"], result["runs"], price)
              for name, price in prices.items()}
    chosen = model or min(totals, key=totals.get)
    total = totals[chosen]
    cap = Fraction(decimal_amount(budget))
    return chosen, total, cap, total <= cap

def compression_suggestions(text):
    """Find easy wins: duplicate lines, whitespace, long tool output."""
    suggestions = []
    lines = text.splitlines()
    total_tokens = estimate_tokens(text)

    # Duplicate lines
    stripped = [ln.strip() for ln in lines if ln.strip()]
    counts = Counter(stripped)
    dupes = {ln: c for ln, c in counts.items() if c > 1}
    if dupes:
        dup_text = "\n".join(ln for ln, c in dupes.items() for _ in range(c - 1))
        saved = estimate_tokens(dup_text)
        suggestions.append({
            "type": "duplicate_lines",
            "detail": f"{sum(c - 1 for c in dupes.values())} duplicate line(s) "
                      f"across {len(dupes)} repeated line(s)",
            "tokens_saved": saved,
        })

    # Excess whitespace
    collapsed = re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text))
    ws_saved = total_tokens - estimate_tokens(collapsed)
    if ws_saved > 0:
        suggestions.append({
            "type": "whitespace",
            "detail": "Collapse repeated spaces and blank lines",
            "tokens_saved": ws_saved,
        })

    # Long tool output truncation (keep head + tail)
    if len(lines) > 200:
        kept = "\n".join(lines[:100] + ["... [truncated] ..."] + lines[-50:])
        trunc_saved = total_tokens - estimate_tokens(kept)
        if trunc_saved > 0:
            suggestions.append({
                "type": "truncate_tool_output",
                "detail": f"Output is {len(lines)} lines; keep first 100 + last 50",
                "tokens_saved": trunc_saved,
            })

    # Very long lines (minified JSON, base64 blobs)
    long_lines = [ln for ln in lines if len(ln) > 2000]
    if long_lines:
        saved = sum(estimate_tokens(ln) for ln in long_lines)
        suggestions.append({
            "type": "long_lines",
            "detail": f"{len(long_lines)} line(s) over 2,000 chars "
                      f"(minified JSON / base64?) — summarise or drop",
            "tokens_saved": saved,
        })

    return sorted(suggestions, key=lambda s: -s["tokens_saved"])


PROVIDED_COUNT_LIMITATION = (
    "Caller-supplied count; not measured or checked by this tool. "
    "Not a billing guarantee."
)


def analyse(text, prices, expected_output_tokens=0, runs=1, estimate_mode="heuristic",
            provided_input_tokens=None):
    if provided_input_tokens is not None:
        if (text is not None or estimate_mode != "heuristic"
                or type(provided_input_tokens) is not int
                or not 0 <= provided_input_tokens <= MAX_SAFE_INTEGER):
            raise ValueError("Provide an integer token count without a text source or estimator override")
        input_tokens = provided_input_tokens
        words = None
    else:
        input_tokens = estimate_tokens(text, mode=estimate_mode)
        words = len(re.findall(r"\S+", text))
    models = {}
    for name, p in prices.items():
        per_run = (cost_usd(input_tokens, p["input"])
                   + cost_usd(expected_output_tokens, p["output"]))
        models[name] = {
            "input_cost_usd": round(cost_usd(input_tokens, p["input"]), 6),
            "output_cost_usd": round(cost_usd(expected_output_tokens, p["output"]), 6),
            "per_run_usd": round(per_run, 6),
            # Keep existing row presentation; budget decisions are computed
            # separately using exact arithmetic on supplied rates.
            "total_usd": (per_run * runs if estimate_mode == "utf8-bytes"
                          else round(per_run * runs, 6)),
        }
    result = {
        "characters": len(text) if text is not None else None,
        "words": words,
        "lines": text.count("\n") + (1 if text else 0) if text is not None else None,
        "estimated_input_tokens": input_tokens,
        "expected_output_tokens": expected_output_tokens,
        "runs": runs,
        "prices_as_of": PRICES_AS_OF,
        "models": models,
        "suggestions": compression_suggestions(text) if text is not None else [],
    }
    if provided_input_tokens is not None:
        result.update({"estimate_mode": "provided", "input_token_source": "caller-supplied",
                       "estimate_limitations": PROVIDED_COUNT_LIMITATION})
    elif estimate_mode == "utf8-bytes":
        result.update({
            "estimate_mode": estimate_mode,
            "estimate_limitations": UTF8_BOUND_LIMITATION,
            "suggestions_estimate_mode": "heuristic",
        })
    return result


def load_prices(path):
    if not path:
        return dict(EXAMPLE_PRICES)
    with open(path, encoding="utf-8") as f:
        data = json.load(f, parse_float=Decimal, parse_int=Decimal)
    prices = {}
    for name, p in data.items():
        prices[name] = {"input": decimal_amount(p["input"]), "output": decimal_amount(p["output"])}
    if not prices:
        raise ValueError("Price table must contain at least one model")
    return prices


def print_report(result, budget=None, model=None, decision=None, prices=None):
    if result.get("estimate_mode") != "provided":
        print(f"Characters: {result['characters']:,}")
        print(f"Words:      {result['words']:,}")
        print(f"Lines:      {result['lines']:,}")
    if result.get("estimate_mode") == "provided":
        print(f"Caller-supplied input tokens: {result['estimated_input_tokens']:,}")
        print(result["estimate_limitations"])
    elif result.get("estimate_mode") == "utf8-bytes":
        print(f"Conservative input-text UTF-8 byte bound: {result['estimated_input_tokens']:,}")
        print(result["estimate_limitations"])
    else:
        print(f"Estimated input tokens: {result['estimated_input_tokens']:,}")
    if result["expected_output_tokens"]:
        print(f"Expected output tokens: {result['expected_output_tokens']:,}")
    print(f"\nPrices: {result['prices_as_of']}")
    print(f"{'Model':<16} {'Per run':>12} {'Total':>12}")
    print("-" * 42)
    for name, m in sorted(result["models"].items(), key=lambda kv: kv[1]["total_usd"]):
        marker = " *" if model == name else ""
        print(f"{name:<16} ${m['per_run_usd']:>11.4f} ${m['total_usd']:>11.4f}{marker}")
    if result["runs"] > 1:
        print(f"(Total = per run x {result['runs']} runs)")

    if result["suggestions"]:
        print("\nCompression suggestions (original heuristic):"
              if result.get("estimate_mode") == "utf8-bytes" else "\nCompression suggestions:")
        for s in result["suggestions"]:
            print(f"  - {s['detail']} (~{s['tokens_saved']:,} tokens saved)")

    if budget is not None:
        if decision is None:
            decision = budget_evaluation(result, prices or EXAMPLE_PRICES, budget, model)
        check_model, total, cap, within = decision
        status = "WITHIN BUDGET" if within else "OVER BUDGET"
        print(f"\nBudget check ({check_model}): ${exact_decimal(total)} vs "
              f"${exact_decimal(cap)} cap — {status}")
        return within
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="agent-cost-guard",
        description="Estimate and cap AI agent token cost before you run.")
    parser.add_argument("file", nargs="?", help="Prompt / context file (default: stdin)")
    parser.add_argument("--text", help="Text to analyse directly")
    parser.add_argument("--input-tokens", type=lambda v: integer_count(v, 0),
                        help="Use a caller-supplied input token count without reading prompt text")
    parser.add_argument("--model", help="Model to budget-check (default: cheapest)")
    parser.add_argument("--budget", type=decimal_amount,
                        help="Budget cap in USD; exit code 2 if exceeded")
    parser.add_argument("--estimate-mode", choices=("heuristic", "utf8-bytes"),
                        default=None,
                        help="Input text estimation: default heuristic, or conservative UTF-8 byte bound (ordinary byte-preserving tokenizers only)")
    parser.add_argument("--output-tokens", type=lambda v: integer_count(v, 0), default=0,
                        help="Expected output tokens per run")
    parser.add_argument("--runs", type=lambda v: integer_count(v, 1), default=1,
                        help="Number of agent runs / loop iterations")
    parser.add_argument("--prices", help="JSON file with your own price table")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    if args.input_tokens is not None and (args.file is not None or args.text is not None or args.estimate_mode is not None):
        parser.error("--input-tokens cannot be combined with a text source or --estimate-mode")
    args.estimate_mode = args.estimate_mode or "heuristic"
    if args.input_tokens is not None:
        text = None
    elif args.text is not None:
        text = args.text
    elif args.file:
        byte_mode = args.estimate_mode == "utf8-bytes"
        errors = "strict" if byte_mode else "replace"
        try:
            # Preserve exact valid UTF-8 text in byte mode. The historical
            # heuristic retains its existing universal-newline behavior.
            with open(args.file, encoding="utf-8", errors=errors,
                      newline="" if byte_mode else None) as f:
                text = f.read()
        except UnicodeDecodeError:
            print("UTF-8 byte bound requires valid UTF-8 input text.", file=sys.stderr)
            return 1
    elif not sys.stdin.isatty():
        try:
            if args.estimate_mode == "utf8-bytes" and hasattr(sys.stdin, "buffer"):
                # Piped input is UTF-8 bytes, not whatever locale or
                # PYTHONIOENCODING happens to configure for the text wrapper.
                text = sys.stdin.buffer.read().decode("utf-8")
            else:
                # Preserve the existing heuristic and text-only in-process
                # streams (e.g. StringIO) used by callers.
                text = sys.stdin.read()
        except UnicodeDecodeError:
            if args.estimate_mode != "utf8-bytes":
                raise
            print("UTF-8 byte bound requires valid UTF-8 input text.", file=sys.stderr)
            return 1
    else:
        parser.print_help()
        return 1

    try:
        prices = load_prices(args.prices)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"Invalid price table: {error}", file=sys.stderr)
        return 1
    if args.model and args.model not in prices:
        print(f"Unknown model '{args.model}'. Known: {', '.join(prices)}",
              file=sys.stderr)
        return 1

    try:
        result = analyse(text, prices, args.output_tokens, args.runs,
                         estimate_mode=args.estimate_mode, provided_input_tokens=args.input_tokens)
    except UnicodeEncodeError:
        print("UTF-8 byte bound requires valid Unicode input text.", file=sys.stderr)
        return 1
    except (ValueError, OverflowError) as error:
        print(f"Invalid estimate: {error}", file=sys.stderr)
        return 1

    decision = None
    try:
        if not all(math.isfinite(value) for row in result["models"].values()
                   for value in row.values()):
            raise ValueError("Computed cost exceeds numeric reporting range")
        if args.budget is not None:
            decision = budget_evaluation(result, prices, args.budget, args.model)
            if not math.isfinite(float(decision[1])):
                raise ValueError("Computed cost exceeds numeric reporting range")
    except (ValueError, OverflowError) as error:
        print(error, file=sys.stderr)
        return 1
    if args.json:
        if decision is not None:
            check, total, cap, within = decision
            result["budget"] = {
                "cap_usd": float(cap),
                "model": check,
                "total_usd": float(total),
                "within_budget": within,
                "total_usd_decimal": exact_decimal(total),
                "cap_usd_decimal": exact_decimal(cap),
            }
        print(json.dumps(result, indent=2, allow_nan=False))
        if args.budget is not None and not result["budget"]["within_budget"]:
            return 2
        return 0

    within = print_report(result, budget=args.budget, model=args.model, decision=decision)
    return 0 if within else 2


if __name__ == "__main__":
    sys.exit(main())
