import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent_cost_guard import (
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

    def test_words_cross_check(self):
        text = " ".join(["word"] * 75)
        self.assertGreaterEqual(estimate_tokens(text), 100)


class TestCost(unittest.TestCase):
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

    def test_unknown_model_exit_1(self):
        self.assertEqual(main(["--text", "hi", "--model", "nope"]), 1)


if __name__ == "__main__":
    unittest.main()
