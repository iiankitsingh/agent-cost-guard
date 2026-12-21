# Contributing

Thanks for helping make agent runs cheaper and more predictable.

## Run the tests

```bash
python3 -m unittest discover -s tests -v
```

No dependencies to install — Python 3.8+ is enough.

## Good first contributions

- **Price-table updates:** provider prices change often. Include a link to
  the provider's pricing page and the date you checked it.
- **Tokenizer support:** optional, provider-specific token counting that
  keeps the zero-dependency default working offline.
- **Compression suggestions:** new heuristics with a test showing the
  estimated saving.
- **Docs and examples:** real agent-log examples (scrubbed of secrets)
  that show the budget check catching a runaway run.

## Pull requests

Keep changes small and focused, add or update tests for behaviour changes,
and explain *why* in the PR description. Never commit API keys, prompts
containing private data, or unscrubbed logs.
