# Ordinary token counts are not additive across text boundaries

The earlier local [token-count audit](../token-count-audit/README.md) compares token-count estimates with individual synthetic documents. This extension tests a distinct composition question: does the sum of separately encoded snippets and separators equal the ordinary encoding of their joined literal text? It uses exactly the same 480 synthetic documents and two pinned ordinary BPE encodings, not provider message framing, proprietary prompts, special-token semantics or actual model usage. No requests containing text, model calls, keys, provider API use or prices.

## Design and findings

For each document, split into 2, 4 or 8 contiguous nonempty chunks at fixed equal-codepoint boundaries. Join them with each of five literal separators (empty, ASCII space, LF, double LF, CRLF). The actual joined ordinary token count `A` and component-sum count `S` are deliberately measured for **the same joined text**: `S` adds tokens independently encoded for each chunk and each inserted separator. Separators may change the literal input; there is no assumption of semantic equivalence or recommendation to modify text. Compare count equality and token-sequence equality separately. The original document is exactly reconstructed when separator is empty. The fixed design includes 14,400 joined cases, 2,880 per separator, across both named encodings and three chunk counts.

| Literal separator | Component sum undercounts | Component sum overcounts | Counts equal | Token sequences differ | Equal count but sequence differs |
|---|---:|---:|---:|---:|---:|
| Empty | 3 | 1,689 | 1,188 | 1,751 | 59 |
| Space | 67 | 2,253 | 560 | 2,458 | 138 |
| LF | 0 | 2,386 | 494 | 2,396 | 10 |
| Double LF | 0 | 2,276 | 604 | 2,369 | 93 |
| CRLF | 0 | 1,542 | 1,338 | 1,553 | 11 |
| **Total** | **70** | **10,146** | **4,184** | **10,527** | **311** |

In the fixed matrix, the separately encoded count is lower than the joined count in 70 cases and higher in 10,146. The maximum undercount is 7 ordinary tokens and maximum overcount 21. These are counts on deliberately constructed short-to-long synthetic documents and fixed codepoint partitions, **not estimates of real request rates or guarantees about any separator or tokenizer**. A count match can still have a different segmentation: 311 equal-count cases have differing token sequences. The original text bytes remain exactly reproduced by the joined token sequence and by the separately encoded component token sequences; byte identity does not require token identity. These observations are diagnostic of ordinary encoding at text boundaries, not semantic differences, message overhead, or model behavior.

The prior five discrete hypothetical local input-only token caps (32,128,512,2048,8192) yield 72,000 designed case-cap comparisons for each estimate. The component sum produced zero false accept decisions on those particular caps and 590 false rejects, **despite the 70 numerical undercounts**. Zero observed false accepts on a coarse fixed grid is not a bound or guarantee. UTF-8 byte sums also produced zero false accepts but 9,217 false rejects. These synthetic diagnostics are not actual context limits, provider budgets or spending controls.

### Why bytes compose exactly in this setting

Concatenation is additive in UTF-8 byte length for the valid Unicode strings studied, including the literal inserted separators. In an ordinary byte-preserving encoding, each token emits at least one byte and the concatenated token bytes equal the original UTF-8 bytes. Therefore the joined token count cannot exceed its summed byte length. The audit checks this exact identity and nonempty-token condition in every joined case; no byte-bound undercount was observed. This statement is strictly about the literal valid Unicode text and the two ordinary local encoding implementations, **not** special handling, message/role framing, hidden reasoning, tools, schemas, output, other tokenizers, actual usage or billing. No instructions to optimize, alter or bypass a live limit are inferred from this synthetic matrix.

The component-sum assumption is thus not an exact ordinary encoding count in general, even where separate snippets and separators are individually encoded exactly. The discrepancy can be positive, negative or zero. All fixed category, encoding, chunk-count and separator cohorts are reported without selecting a preferred pattern.

## Reproduce and verify

Use the original [token-count audit source](../token-count-audit/SOURCE.md), existing synthetic corpus generator and original verified static dictionaries from the previous study. Their exact SHA-256 identifiers, original `counts.csv` and corpus hash, and tokenizer version 0.13.0 were fixed before computation in the [protocol](PROTOCOL.md). Original static vocabulary files are **not** included here; the previous study describes how to obtain its explicitly identified public vocabulary files separately. This study itself uses the existing verified local cache; it checks file hashes and disables external/cache-miss reads while loading the encodings. No additional fetch or external request was made.

From this extension directory in the existing project checkout preserving baseline `d43e0b5c0a246d239b92cad55b603953d0caa4de`, use the earlier pinned `../token-count-audit/requirements.txt` environment and path to its local verified dictionary cache:

```sh
export TIKTOKEN_CACHE_DIR=/path/to/verified/original/cache
export PYTHONDONTWRITEBYTECODE=1
python -m unittest -v
python study.py --cache "$TIKTOKEN_CACHE_DIR" --out fresh-results
python audit.py --cache "$TIKTOKEN_CACHE_DIR" --out fresh-results
diff -qr results fresh-results
```

Tested CPython 3.12.16, tiktoken 0.13.0 on Linux x86_64. The main analysis encodes every joined string with `encode_ordinary`; the independent audit regenerates the frozen corpus and partitions by separate integer-boundary arithmetic, uses the alternative literal `encode(...,allowed_special=set(),disallowed_special=())` API, independently reconstructs exact bytes from token bytes, verifies sequence/count differences, byte additivity, all 14,400 joined cases, 2,880 empty-separator original count matches, 390 aggregate group summaries and 3,900 cap rows. Six tests include a real ordinary-tokenization nonadditivity control and Unicode/partition/cap arithmetic checks. Two full aggregate runs produced byte-identical outputs. No tokenizer dictionaries, corpus text, per-document token sequences or raw per-case records included.

Only [aggregate summaries](results/summary.csv), [aggregate cap scenarios](results/cap_scenarios.csv) and [coverage/source fingerprints](results/coverage.json) are distributed. Source attribution and existing project license unchanged, no new license grant. This is a synthetic ordinary-tokenization experiment prepared with automated development assistance, not peer reviewed, a provider endorsement, service comparison, usage prediction or billing recommendation.
