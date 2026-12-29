import os
import json
import sys
import tempfile
import pathlib
import contextlib
import io
import unittest
import subprocess
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fractions import Fraction
from agent_cost_guard import (
    budget_evaluation,
    EXAMPLE_PRICES,
    analyse,
    compression_suggestions,
    cost_usd,
    estimate_tokens,
    main,
)


class TestEstimateTokens(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(estimate_tokens(""), 0)

    def test_chars_heuristic(self):
        # 400 chars of dense text -> about 100 tokens
        self.assertGreaterEqual(estimate_tokens("x" * 400), 100)

    def test_utf8_byte_bound(self):
        for text in ("", "abc", "नवी मुंबई", "a\u0301", "👩🏽‍🔬"):
            self.assertEqual(estimate_tokens(text, "utf8-bytes"), len(text.encode("utf-8")))
        with self.assertRaises(UnicodeEncodeError):
            estimate_tokens("\ud800", "utf8-bytes")
        with self.assertRaises(ValueError):
            estimate_tokens("", "invalid")

    def test_words_cross_check(self):
        text = " ".join(["word"] * 75)
        self.assertGreaterEqual(estimate_tokens(text), 100)


class TestCost(unittest.TestCase):
    def test_opt_in_metadata_and_default_shape(self):
        default = analyse("😀", EXAMPLE_PRICES, 123, 2)
        bound = analyse("😀", EXAMPLE_PRICES, 123, 2, "utf8-bytes")
        self.assertNotIn("estimate_mode", default)
        self.assertEqual(bound["estimate_mode"], "utf8-bytes")
        self.assertEqual(bound["expected_output_tokens"], 123)
        self.assertEqual(bound["suggestions"], default["suggestions"])
        self.assertEqual(bound["estimated_input_tokens"], 4)

    def test_cost_usd(self):
        self.assertAlmostEqual(cost_usd(1_000_000, 2.50), 2.50)
        self.assertAlmostEqual(cost_usd(0, 10.0), 0.0)

    def test_analyse_models(self):
        result = analyse("hello world " * 100, EXAMPLE_PRICES,
                         expected_output_tokens=500, runs=10)
        self.assertGreater(result["estimated_input_tokens"], 0)
        for m in result["models"].values():
            self.assertAlmostEqual(m["total_usd"], m["per_run_usd"] * 10, places=5)


class TestSuggestions(unittest.TestCase):
    def test_duplicate_lines(self):
        text = "\n".join(["same log line"] * 50 + ["unique"])
        types = [s["type"] for s in compression_suggestions(text)]
        self.assertIn("duplicate_lines", types)

    def test_truncate_long_output(self):
        text = "\n".join(f"line {i} with some content" for i in range(500))
        types = [s["type"] for s in compression_suggestions(text)]
        self.assertIn("truncate_tool_output", types)

    def test_clean_text_no_suggestions(self):
        self.assertEqual(compression_suggestions("short clean prompt"), [])


class TestCLI(unittest.TestCase):
    def test_budget_within_exit_0(self):
        self.assertEqual(main(["--text", "hello", "--budget", "1.00"]), 0)

    def test_budget_exceeded_exit_2(self):
        big = "word " * 200_000
        self.assertEqual(
            main(["--text", big, "--budget", "0.01", "--model", "claude-sonnet"]), 2)

    def test_invalid_utf8_file_rejected_only_in_bound_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "bad.txt"
            p.write_bytes(b"\xff")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main([str(p), "--estimate-mode", "utf8-bytes"]), 1)
            self.assertIn("valid UTF-8", err.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(p)]), 0)

    def test_byte_mode_file_stdin_and_direct_preserve_literal_utf8(self):
        script = pathlib.Path(__file__).resolve().parents[1] / "agent_cost_guard.py"
        common = [sys.executable, str(script), "--json", "--estimate-mode", "utf8-bytes"]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "context.txt"
            for text in ("", "hello\nworld", "a\r\nb\r\nc\r", "a\rb\rc",
                         "é漢😀\r\nनवी मुंबई\n", "a\u0301\r\n", "\ufefftext"):
                raw = text.encode("utf-8")
                path.write_bytes(raw)
                results = []
                for args, data in (([str(path)], None), ([], raw), (["--text", text], None)):
                    run = subprocess.run(common + args, input=data, capture_output=True)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(run.stderr, b"")
                    result = json.loads(run.stdout)
                    self.assertEqual(result["estimated_input_tokens"], len(raw))
                    self.assertEqual(result["characters"], len(text))
                    results.append(run.stdout)
                self.assertEqual(results[0], results[1])
                self.assertEqual(results[1], results[2])

    def test_byte_mode_stdin_uses_strict_utf8_independent_of_terminal_encoding(self):
        script = pathlib.Path(__file__).resolve().parents[1] / "agent_cost_guard.py"
        common = [sys.executable, str(script), "--json", "--estimate-mode", "utf8-bytes"]
        for encoding in ("utf-8", "latin-1"):
            env = {**os.environ, "PYTHONIOENCODING": encoding}
            valid = "é漢".encode()
            run = subprocess.run(common, input=valid, capture_output=True, env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(run.stdout)
            self.assertEqual(result["estimated_input_tokens"], len(valid))
            self.assertEqual(result["characters"], 2)
            for bad in (b"\xff", b"\xc3", b"\xed\xa0\x80"):
                run = subprocess.run(common, input=bad, capture_output=True, env=env)
                self.assertEqual(run.returncode, 1)
                self.assertEqual(run.stdout, b"")
                self.assertIn(b"valid UTF-8", run.stderr)

    def test_byte_mode_text_only_in_process_stdin(self):
        text = "é漢\r\n"
        with patch("sys.stdin", io.StringIO(text)), contextlib.redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(main(["--json", "--estimate-mode", "utf8-bytes"]), 0)
        self.assertEqual(json.loads(stream.getvalue())["estimated_input_tokens"], len(text.encode("utf-8")))

    def test_exact_custom_price_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "rates.json"
            p.write_text('{"custom":{"input":0.123456789012345678901,"output":0}}')
            for cap, code in [("0.000000123456789012345678900", 2),
                              ("0.000000123456789012345678901", 0)]:
                with contextlib.redirect_stdout(io.StringIO()) as stream:
                    actual = main(["--text", "a", "--prices", str(p), "--budget", cap, "--json"])
                result = json.loads(stream.getvalue())
                self.assertEqual(actual, code)
                self.assertEqual(result["budget"]["total_usd_decimal"], "0.000000123456789012345678901")
                self.assertEqual(result["budget"]["within_budget"], code == 0)

    def test_decimal_budget_independent_integer_cents_oracle(self):
        rates = [(name, round(p["input"] * 100), round(p["output"] * 100))
                 for name, p in EXAMPLE_PRICES.items()]
        checks = 0
        for tokens in range(0, 18):
            for output in range(0, 11):
                for runs in (1, 3, 10000):
                    costs = [(name, (tokens * ci + output * co) * runs)
                             for name, ci, co in rates]
                    expected_name, cents = min(costs, key=lambda p: p[1])
                    for offset in (-1, 0, 1):
                        cap_units = cents + offset
                        if cap_units < 0:
                            continue
                        cap = f"{cap_units // 100000000}.{cap_units % 100000000:08d}"
                        result = {"estimated_input_tokens": tokens, "expected_output_tokens": output,
                                  "runs": runs}
                        name, total, exact_cap, within = budget_evaluation(result, EXAMPLE_PRICES, cap)
                        self.assertEqual((name, total, exact_cap, within),
                                         (expected_name, Fraction(cents, 100000000),
                                          Fraction(cap_units, 100000000), offset >= 0))
                        checks += 1
        self.assertEqual(checks, 1779)

    def test_invalid_budget_counts_and_price_table(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (["--budget", "-1"], ["--budget", "NaN"],
                         ["--runs", "0"], ["--runs", "9007199254740992"],
                         ["--output-tokens", "-1"]):
                with self.assertRaises(SystemExit) as error:
                    main(["--text", "a", *args])
                self.assertEqual(error.exception.code, 2)
            with tempfile.TemporaryDirectory() as tmp:
                p = pathlib.Path(tmp) / "rates.json"
                for data in ('{}', '{"bad":{"input":-1,"output":1}}',
                             '{"bad":{"input":1e308,"output":1e308}}'):
                    # Last table is parseable but the large output estimate
                    # exceeds the numeric reporting range.
                    p.write_text(data)
                    self.assertEqual(main(["--text", "a", "--prices", str(p),
                                           "--output-tokens", "9007199254740991"]), 1)

    def test_explicit_token_count_without_prompt(self):
        script = pathlib.Path(__file__).resolve().parents[1] / "agent_cost_guard.py"
        for count in (0, 1, 1234, 9007199254740991):
            args = [sys.executable, str(script), "--json", "--input-tokens", str(count),
                    "--output-tokens", "5", "--runs", "3", "--model", "gpt-5-mini",
                    "--budget", "0.0001"]
            # Explicit count does not consume or decode stdin, including invalid UTF-8.
            proc = subprocess.run(args, input=b"\xff", capture_output=True)
            self.assertIn(proc.returncode, (0, 2), proc.stderr)
            self.assertEqual(proc.stderr, b"")
            result = json.loads(proc.stdout)
            self.assertEqual(result["estimated_input_tokens"], count)
            self.assertEqual(result["estimate_mode"], "provided")
            self.assertEqual(result["input_token_source"], "caller-supplied")
            self.assertTrue(all(result[k] is None for k in ("characters", "lines", "words")))
            self.assertEqual(result["suggestions"], [])
            expected = Fraction((count * 25 + 5 * 200) * 3, 100_000_000)
            self.assertEqual(Fraction(result["budget"]["total_usd_decimal"]), expected)
            self.assertEqual(proc.returncode, 0 if expected <= Fraction(1,10000) else 2)

    def test_explicit_count_and_conflicting_sources(self):
        for args in (["--input-tokens", "-1"], ["--input-tokens", "1.5"],
                     ["--input-tokens", "9007199254740992"],
                     ["--input-tokens", "1", "--text", "a"],
                     ["--input-tokens", "1", "file.txt"],
                     ["--input-tokens", "1", "--estimate-mode", "utf8-bytes"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main(args)
            self.assertEqual(error.exception.code, 2)

    def test_explicit_count_report_not_text_estimate(self):
        with contextlib.redirect_stdout(io.StringIO()) as report:
            self.assertEqual(main(["--input-tokens", "100", "--budget", "1"]), 0)
        self.assertIn("Caller-supplied input tokens: 100", report.getvalue())
        self.assertNotIn("Characters:", report.getvalue())
        self.assertNotIn("Compression suggestions", report.getvalue())

    def test_unknown_model_exit_1(self):
        self.assertEqual(main(["--text", "hi", "--model", "nope"]), 1)


if __name__ == "__main__":
    unittest.main()
