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
function browser(text, runs = 1, budget = 10, outputTokens = 0) {
  const elements = Object.fromEntries(Object.entries({
    text, runs, budget, outputTokens, stats: "", results: "", suggestions: "",
  }).map(([id, value]) => [id, { value: String(value), innerHTML: "" }]));
  const context = vm.createContext({
    document: {
      getElementById: id => elements[id],
      querySelectorAll: () => [],
    },
  });
  vm.runInContext(script, context);
  return {
    tokens: vm.runInContext("estimateTokens(document.getElementById('text').value)", context),
    stats: elements.stats.innerHTML,
    results: elements.results.innerHTML,
  };
}

function cli(text, runs = 1, budget = 10, outputTokens = 0) {
  const process = spawnSync("python3", [
    "agent_cost_guard.py", "--json", "--runs", String(runs),
    "--budget", String(budget), "--output-tokens", String(outputTokens),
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
