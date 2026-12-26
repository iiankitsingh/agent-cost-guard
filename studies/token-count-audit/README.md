# How reliable is the character-based token-budget heuristic?
Prepared for Ankit Singh with automated development assistance. A reproducible local token-count validation for Agent Cost Guard at commit 913cf9fb30d6cfbe0286b2613e8637da0d7b9c7a. The actual original heuristic is max(characters/4, words/0.75) rounded to the nearest integer. This benchmark compares it against two **named local ordinary BPE encodings**, not model-specific provider token accounting. No billing requests, keys, API calls, or real prompts. No service pricing, actual expenditure, provider comparisons, or production guarantees.

## Design
480 distinct original synthetic strings, 12 categories × four block lengths × ten variants. Categories include multilingual sample text (English, Devanagari, CJK, Arabic), emoji sequences, code, JSON, CSV, decimal identifier strings, generated base64, logs/whitespace, and NFC/NFD Latin examples. All categories intentionally balanced; not a sample of real users or natural language usage. Text generated with the frozen corpus code, so no corpus files or third-party text licenses required. Tiktoken 0.13.0, exact cl100k_base and o200k_base vocabulary hashes pinned. Source and protocol hashes in FROZEN.sha256 and SOURCE.md.

## Results
| Encoding | Heuristic underestimates | Median actual / estimate | Max actual / estimate | False accept decisions | False reject decisions |
|---|---:|---:|---:|---:|---:|
| cl100k_base | 440 / 480 | 1.724× | 7.556× | 275 | 40 |
| o200k_base | 440 / 480 | 1.523× | 6.222× | 165 | 40 |

False acceptance means the heuristic reports count <= a hypothetical input-only token cap while exact local count exceeds it. The five predetermined caps (32, 128, 512, 2048, 8192) produce 2,400 deterministic cap scenarios per encoding. Counts are descriptive scenario totals, not real usage rates. The max ratio in both encodings is from emoji synthetic strings. English prose templates overestimate (median actual / estimate 0.88 for both). The Devanagari category's median ratio changes 3.67× to 1.65× between encodings, illustrating why heuristic corrections do not transfer automatically. Every string from each other category underestimates in this deliberately constructed corpus. Full counts/ratios and cap confusion matrices are in CSV files. No claims of novelty or corpus representativeness.

## A strict but conservative byte bound
For valid Unicode text and ordinary byte-preserving encoding, let b_i be the decoded byte sequence of token i. Since every b_i is nonempty and their concatenation is exactly the UTF-8 input bytes, number of tokens <= sum(len(b_i)) = len(text.encode("utf-8")). Both assumptions verified on all 960 encoding/document pairs. This is an analytical bound for such ordinary encodings, **not** a bound on total API tokens, message framing, tool/schema tokens, special handling, output, reasoning, or unknown provider encoding.
A Unicode codepoint count is **not** a guaranteed bound: it underestimates all 40 emoji documents per encoding. It happens to produce zero false accept decisions on this particular discrete cap grid, which does not cure the actual underestimation. UTF-8 byte count never underestimates in this study (zero false accepts across both 2,400-scenario grids), but median bound/actual factors are 2.657 and 3.104. It produces 285 and 395 false rejects respectively, making it substantially conservative. A known exact local tokenizer is preferable to an uncalibrated heuristic for ordinary text. A byte-only fallback could be clearly labeled as conservative, but should not be represented as a provider bill or a full spend limit. No production behavior changed here.

## Reproduce
Python 3.12.16, pinned requirements.txt. Install in a new virtual environment; obtain public vocabularies once:
```
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python fetch_vocab.py
sha256sum -c FROZEN.sha256
.venv/bin/python study.py
.venv/bin/python -m unittest -v
.venv/bin/python audit.py
sha256sum -c replay.sha256
```
Use matching platform binaries for tokenizer packages. All studies after fetch use the verified local cache. fetch_vocab downloads two official public static dictionaries and checks their pinned SHA256; it sends no corpus text. Cache files are deliberately not distributed. Baseline project source preserved unchanged under upstream/ for exact reproducibility and its MIT license retained; check source hash before importing. Outputs are deterministic with fixed version/runtime. Eight tests pass; independent audit compares all 960 baseline arithmetic counts, exact local token counts using the alternate ordinary-encoding API, independent UTF-8 byte count and nonempty-token byte concatenations, 78 summary rows and 390 cap-count summaries. Two complete reference runs and an independent Apple M1 replay reproduced all output hashes; all eight Mac tests passed.

Source attribution: existing Agent Cost Guard MIT source at the pinned commit; tokenizer dependency tiktoken (MIT release 0.13.0, official links and dictionary hashes in SOURCE.md). Code integration follows existing repository license; no new license assigned, vocabularies not redistributed.
