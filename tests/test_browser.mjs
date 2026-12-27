import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

// Exercise the actual inline demo script, including its rendered budget result,
// without loading a browser, making a network request, or duplicating its logic.
function browser(text, runs = 1, budget = 10, outputTokens = 0, estimateMode = "heuristic", inputTokens = 0) {
  const elements = Object.fromEntries(Object.entries({
    text, runs, budget, outputTokens, estimateMode, inputTokens, stats: "", results: "", suggestions: "",
  }).map(([id, value]) => [id, { value: String(value), innerHTML: "", addEventListener: () => {} }]));
  const context = vm.createContext({
    TextEncoder,
    document: {
      getElementById: id => elements[id],
      querySelectorAll: () => [],
    },
  });
  vm.runInContext(script, context);
  return {
    tokens: estimateMode === "provided" ? Number(elements.inputTokens.value) : vm.runInContext("estimateTokens(document.getElementById('text').value, document.getElementById('estimateMode').value)", context),
    suggestions: elements.suggestions.innerHTML,
    disabled: elements.text.disabled,
    error: elements.stats.textContent,
    stats: elements.stats.innerHTML,
    results: elements.results.innerHTML,
  };
}

function cli(text, runs = 1, budget = 10, outputTokens = 0, estimateMode = "heuristic") {
  const process = spawnSync("python3", [
    "agent_cost_guard.py", "--json", "--runs", String(runs),
    "--budget", String(budget), "--output-tokens", String(outputTokens),
    "--estimate-mode", estimateMode,
  ], { cwd: root, input: text, encoding: "utf8" });
  assert.equal(process.stderr, "");
  assert.ok([0, 2].includes(process.status));
  return { result: JSON.parse(process.stdout), exitCode: process.status };
}

test("Unicode emoji run estimates agree on a $10 cap", () => {
  const text = "😀".repeat(12000);
  const { result, exitCode } = cli(text, 10000);
  const web = browser(text, 10000);
  assert.equal(result.estimated_input_tokens, 3000);
  assert.equal(result.budget.total_usd, 7.5);
  assert.equal(exitCode, 0);
  assert.equal(web.tokens, result.estimated_input_tokens);
  assert.ok(web.stats.includes(result.characters.toLocaleString() + " characters"));
  assert.ok(web.results.includes("Cheapest total $7.5000"));
  assert.ok(web.results.includes("WITHIN BUDGET"));
});

test("ASCII, Indic scripts, combining marks and half-even ties match CLI", () => {
  for (const text of ["", "hello world", "x".repeat(10), "x".repeat(14),
    "नवी मुंबई", "a\u0301".repeat(8), "👩‍💻".repeat(8)]) {
    const { result } = cli(text);
    const web = browser(text);
    assert.equal(web.tokens, result.estimated_input_tokens, JSON.stringify(text));
    assert.ok(web.stats.includes(result.characters.toLocaleString() + " characters"));
    assert.ok(web.stats.includes(result.words.toLocaleString() + " words"));
  }
});

test("Unicode whitespace uses the same word boundaries as the CLI", () => {
  for (const text of ["a\u0085b", "a\u001cb", "a\ufeffb", "a\u00a0b",
    "a\u2003b", "a\u202fb", "a\t\nb"]) {
    const { result } = cli(text);
    const web = browser(text);
    assert.equal(web.tokens, result.estimated_input_tokens, JSON.stringify(text));
    assert.ok(web.stats.includes(result.words.toLocaleString() + " words"));
  }
});

test("opt-in byte bound agrees on Unicode and preserves supplied output tokens", () => {
  for (const text of ["", "hello world", "नवी मुंबई", "a\u0301", "👩🏽‍🔬", "a\u0085b", "界😀"]) {
    const { result } = cli(text, 2, 1, 123, "utf8-bytes");
    const web = browser(text, 2, 1, 123, "utf8-bytes");
    assert.equal(result.estimated_input_tokens, Buffer.byteLength(text, "utf8"));
    assert.equal(result.expected_output_tokens, 123);
    assert.equal(result.estimate_mode, "utf8-bytes");
    assert.equal(result.suggestions_estimate_mode, "heuristic");
    assert.equal(web.tokens, result.estimated_input_tokens);
    assert.match(web.stats, /conservative input-text UTF-8 byte bound/);
    assert.match(web.stats, /Not a billing guarantee/);
  }
});

test("byte-bound budget guard does not round positive tiny total down to zero", () => {
  const { result, exitCode } = cli("a", 1, 0, 0, "utf8-bytes");
  const web = browser("a", 1, 0, 0, "utf8-bytes");
  assert.equal(result.budget.total_usd, 0.00000025);
  assert.equal(exitCode, 2);
  assert.match(web.results, /OVER BUDGET/);
});

test("opt-in bound can reject while default heuristic accepts same input", () => {
  const text = "😀".repeat(12000);
  const { result, exitCode } = cli(text, 10000, 10, 0, "utf8-bytes");
  const web = browser(text, 10000, 10, 0, "utf8-bytes");
  assert.equal(result.estimated_input_tokens, 48000);
  assert.equal(result.budget.total_usd, 120);
  assert.equal(exitCode, 2);
  assert.match(web.results, /OVER BUDGET/);
});

test("actual mode-change handler clears invalid UTF-16 and recovers", () => {
  const callbacks = {};
  const elements = Object.fromEntries(Object.entries({
    text: "a", runs: 1, budget: 1, outputTokens: 0, estimateMode: "heuristic", inputTokens: 0,
    stats: "", results: "", suggestions: "",
  }).map(([id, value]) => [id, {
    value: String(value), innerHTML: "", textContent: "",
    addEventListener: (event, handler) => { callbacks[id + ":" + event] = handler; },
  }]));
  const context = vm.createContext({
    TextEncoder,
    document: {
      getElementById: id => elements[id],
      querySelectorAll: () => [elements.text, elements.runs, elements.budget, elements.outputTokens],
    },
  });
  vm.runInContext(script, context);
  assert.match(elements.stats.innerHTML, /estimated input tokens/);
  elements.estimateMode.value = "utf8-bytes";
  callbacks["estimateMode:change"]();
  assert.match(elements.stats.innerHTML, /conservative input-text UTF-8 byte bound/);
  elements.text.value = "\ud800";
  callbacks["text:input"]();
  assert.match(elements.stats.textContent, /valid Unicode/);
  assert.equal(elements.results.innerHTML, "");
  assert.equal(elements.suggestions.innerHTML, "");
  elements.text.value = "👩‍🔬";
  callbacks["text:input"]();
  assert.match(elements.results.innerHTML, /WITHIN BUDGET/);
  assert.match(elements.stats.innerHTML, /conservative input-text UTF-8 byte bound/);
  elements.estimateMode.value = "heuristic";
  callbacks["estimateMode:change"]();
  assert.match(elements.stats.innerHTML, /estimated input tokens/);
  elements.estimateMode.value = "provided";
  elements.inputTokens.value = "19";
  callbacks["estimateMode:change"]();
  assert.match(elements.stats.innerHTML, /19<\/strong> caller-supplied input tokens/);
  assert.equal(elements.text.disabled, true);
  assert.equal(elements.inputTokens.disabled, false);
  elements.estimateMode.value = "heuristic";
  callbacks["estimateMode:change"]();
  assert.equal(elements.text.disabled, false);
  assert.equal(elements.inputTokens.disabled, true);
  assert.equal(elements.text.value, "👩‍🔬");
  assert.match(elements.stats.innerHTML, /estimated input tokens/);
});

test("default guard rejects positive sub-micro-dollar estimate at zero cap", () => {
  for (const mode of ["heuristic", "utf8-bytes"]) {
    const { result, exitCode } = cli("a", 1, 0, 0, mode);
    assert.equal(result.budget.total_usd, .00000025);
    assert.equal(exitCode, 2);
    assert.match(browser("a", 1, 0, 0, mode).results, /OVER BUDGET/);
  }
});

test("actual cheapest budget comparison is exact at, below and above cap", () => {
  // 1 input and 5 output tokens at .59 / .79 USD per million: $0.00000454.
  // Binary64 initially computed 0.000004540000000000001 in the browser.
  for (const mode of ["heuristic", "utf8-bytes"]) {
    for (const [cap, expected] of [
      ["0.000004539999999999999", 2], ["4.54e-6", 0], ["0.000004540000000000001", 0],
    ]) {
      const { result, exitCode } = cli("a", 1, cap, 5, mode);
      assert.equal(result.budget.model, "llama-3.3-70b");
      assert.equal(exitCode, expected);
      assert.match(browser("a", 1, cap, 5, mode).results, expected ? /OVER BUDGET/ : /WITHIN BUDGET/);
    }
  }
});

test("cheapest row chosen by exact amount, not rounded tie", () => {
  const { result, exitCode } = cli("a", 1, "0.00000025");
  assert.equal(result.budget.model, "gpt-5-mini");
  assert.equal(exitCode, 0);
  assert.match(browser("a", 1, "0.00000025").results, /WITHIN BUDGET/);
});

test("invalid ordinary budget inputs clear the result rather than accepting them", () => {
  for (const [runs, budget, output] of [[0, 1, 0], [1, "-1", 0], [1, "", 0],
    [1.5, 1, 0], [1, 1, -1], [9007199254740992, 1, 0]]) {
    assert.equal(browser("a", runs, budget, output).results, "");
  }
});


test("caller-supplied counts bypass prompt and agree exactly with CLI budgets", () => {
  for (const count of [0, 1, 1234, 9007199254740991]) {
    for (const cap of ["0", "0.0001", "1000"]) {
      const proc = spawnSync("python3", ["agent_cost_guard.py", "--json", "--input-tokens", String(count),
        "--output-tokens", "5", "--runs", "3", "--budget", cap], {cwd: root, input: "ignored text", encoding: "utf8"});
      assert.equal(proc.stderr, "");
      const result = JSON.parse(proc.stdout);
      const web = browser("unrelated duplicate\nunrelated duplicate", 3, cap, 5, "provided", count);
      assert.equal(web.tokens, result.estimated_input_tokens);
      assert.match(web.stats, /caller-supplied input tokens/);
      assert.ok(web.disabled);
      assert.equal(web.suggestions, "");
      assert.match(web.results, proc.status === 0 ? /WITHIN BUDGET/ : /OVER BUDGET/);
      assert.ok(web.results.includes("Cheapest total $" + result.budget.total_usd_decimal));
    }
  }
});

test("caller-supplied count rejects invalid and out-of-range values", () => {
  for (const count of ["", "-1", "1.5", "1e3", "9007199254740992", "NaN"]) {
    const web = browser("ignored", 1, 1, 0, "provided", count);
    assert.equal(web.results, "");
    assert.match(web.error, /nonnegative integer input token count/);
  }
});
