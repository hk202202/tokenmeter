# tokenmeter

tokenmeter is a zero-dependency Python 3.9+ command line tool. It reads OpenAI, Anthropic, and Amazon Bedrock usage logs (JSONL) and prints a cost report: spend by model, feature, or user, prompt-cache hit rate and savings, days or hours that spike above a rolling median, and a budget check that exits non-zero when spend is over the limit.

Each JSONL line is one request. Parsers turn provider-specific usage fields into one record: model, timestamp, uncached input tokens, output tokens, cache-read tokens, cache-write tokens, and optional feature and user tags. Prices come from an editable table. The table shipped with tokenmeter is example data so you can check the arithmetic; it is not a live vendor rate card.

## Install

```bash
pip install -e .
tokenmeter --version
```

`python -m tokenmeter` runs the same entry point. The runtime depends only on the Python standard library. pytest is an optional extra used by the test suite.

## Usage logs

Blank lines are skipped. tokenmeter does not deduplicate retries: every line is summed. Set `provider` to `openai`, `anthropic`, or `bedrock`, or leave it unset and the parser sniffs the usage shape.

Timestamps accept ISO-8601 (`Z` or a numeric offset; a value with no offset is read as UTC) and unix time in seconds or milliseconds. `feature` and `user` may be on the record, under `metadata`, or under `tags`. `user_id` is accepted as a user tag.

Normalized token counts are exclusive. `input_tokens` does not include cache reads or cache writes.

OpenAI chat completions and the Responses API report an inclusive input total. `prompt_tokens` / `input_tokens` already contain cached tokens, and tokenmeter subtracts `prompt_tokens_details.cached_tokens` or `input_tokens_details.cached_tokens`.

```json
{"provider":"openai","model":"gpt-4o-mini","timestamp":"2026-03-01T15:04:00Z","feature":"search","user":"alice","usage":{"prompt_tokens":20000,"completion_tokens":2000,"prompt_tokens_details":{"cached_tokens":15000}}}
```

Anthropic message usage is already exclusive. `cache_read_input_tokens` is a cache read and `cache_creation_input_tokens` is a cache write.

```json
{"provider":"anthropic","model":"claude-3-5-sonnet","timestamp":"2026-03-02T18:30:00Z","feature":"summarize","user":"bob","usage":{"input_tokens":4000,"output_tokens":800,"cache_read_input_tokens":20000,"cache_creation_input_tokens":4000}}
```

Bedrock `inputTokens` and `inputTokenCount` are treated as uncached input. Cache reads and writes are the matching `cacheRead*` and `cacheWrite*` fields, on `usage`, at the top level, or under `input` / `output`. If an export already folds cache reads into `inputTokens` and also sends `cacheReadInputTokens`, split them before loading or those reads are billed twice.

```json
{"timestamp":"2026-03-06T09:00:00Z","modelId":"amazon.nova-micro-v1:0","feature":"classify","user":"alice","inputTokens":100000,"outputTokens":5000,"cacheReadInputTokens":50000,"cacheWriteInputTokens":0}
```

Sample logs live in `examples/`: `openai.jsonl`, `anthropic.jsonl`, `bedrock.jsonl`, and a one-line `worked.jsonl` used below.

## Pricing

Rates are USD per 1,000,000 tokens.

```text
cost = (input_tokens * input
        + cache_read_tokens * cache_read
        + cache_write_tokens * cache_write
        + output_tokens * output) / 1_000_000

hit_rate = cache_read_tokens / (input_tokens + cache_read_tokens + cache_write_tokens)

savings = cache_read_tokens * (input - cache_read) / 1_000_000
```

Savings are the discount on cache reads versus paying the input rate for those tokens. A cache-write premium is included in cost and is not subtracted from savings. When `cache_read` or `cache_write` is omitted for a model, that rate falls back to the model's input price (no read discount and no write premium).

The built-in table, `src/tokenmeter/prices.json`, is marked EXAMPLE and is there so the numbers below can be checked by hand. It is not a live OpenAI, Anthropic, or Bedrock price list. Edit the file, or pass `--prices your-rates.json` in the same shape, before treating a report as a bill. Unknown models use the `defaults` block and print a warning on stderr. JSON stays on stdout.

| model | input | output | cache read | cache write |
| --- | ---: | ---: | ---: | ---: |
| gpt-4o-mini | 0.15 | 0.60 | 0.075 | input rate |
| gpt-4o | 2.50 | 10.00 | 1.25 | input rate |
| claude-3-5-haiku | 0.80 | 4.00 | 0.08 | 1.00 |
| claude-3-5-sonnet | 3.00 | 15.00 | 0.30 | 3.75 |
| amazon.nova-micro-v1:0 | 0.035 | 0.14 | 0.00875 | 0.04375 |
| amazon.nova-lite-v1:0 | 0.06 | 0.24 | 0.015 | 0.075 |

A logged id matches an exact key, then an alias, then the longest priced key on a `-`, `.`, `:`, or `_` boundary. Vendor prefixes such as `anthropic.` and `us.anthropic.` are peeled off first, so `anthropic.claude-3-5-sonnet-20241022-v2:0` uses the `claude-3-5-sonnet` rate. The report still groups by the model id that was logged. Aliases such as `claude-3-5-sonnet-latest` are listed in the file.

### Check one call by hand

`examples/worked.jsonl` is a single gpt-4o-mini request: 1,500 prompt tokens, 500 of them cached, and 200 completion tokens.

- uncached input: `1000 * 0.15 / 1_000_000 = 0.00015`
- cache read: `500 * 0.075 / 1_000_000 = 0.0000375`
- output: `200 * 0.60 / 1_000_000 = 0.00012`
- cost: `0.0003075`
- savings: `500 * (0.15 - 0.075) / 1_000_000 = 0.0000375`
- hit rate: `500 / 1500 = 33.3%`

```bash
tokenmeter report examples/worked.jsonl --by model
```

<!-- demo:worked -->
```text
model        requests  input  cache_read  cache_write  output  hit_rate    cost_usd  savings_usd
-----------  --------  -----  ----------  -----------  ------  --------  ----------  -----------
gpt-4o-mini         1   1000         500            0     200     33.3%  0.00030750   0.00003750
TOTAL               1   1000         500            0     200     33.3%  0.00030750   0.00003750
prompt-cache hit rate: 33.3%    savings_usd: 0.00003750
note: example prices for verification, not live vendor rates
```

```bash
tokenmeter report examples/worked.jsonl --format json
```

<!-- demo:worked-json -->
```text
{
  "by": "model",
  "currency": "USD",
  "example_prices": true,
  "rows": [
    {
      "key": "gpt-4o-mini",
      "requests": 1,
      "input_tokens": 1000,
      "cache_read_tokens": 500,
      "cache_write_tokens": 0,
      "output_tokens": 200,
      "hit_rate": 0.333333,
      "cost_usd": 0.00030750,
      "savings_usd": 0.00003750
    }
  ],
  "totals": {
    "requests": 1,
    "input_tokens": 1000,
    "cache_read_tokens": 500,
    "cache_write_tokens": 0,
    "output_tokens": 200,
    "hit_rate": 0.333333,
    "cost_usd": 0.00030750,
    "savings_usd": 0.00003750
  }
}
```

## Commands

### report

Group spend by `model` (the default), `feature`, or `user`. A missing tag is reported as `(none)`. `--format` is `table`, `markdown`, or `json`. The totals row computes the prompt-cache hit rate from the summed token counts.

```bash
tokenmeter report examples/openai.jsonl examples/anthropic.jsonl examples/bedrock.jsonl --by model
```

<!-- demo:model -->
```text
model                                      requests   input  cache_read  cache_write  output  hit_rate    cost_usd  savings_usd
-----------------------------------------  --------  ------  ----------  -----------  ------  --------  ----------  -----------
gpt-4o-mini                                       8  535000     1605000            0  214000     75.0%  0.32902500   0.12037500
claude-3-5-sonnet                                 2    5000       25000         4000    1000     73.5%  0.05250000   0.06750000
gpt-4o                                            1    2000        6000            0    1500     75.0%  0.02750000   0.00750000
anthropic.claude-3-5-sonnet-20241022-v2:0         1    1000           0         2000     500      0.0%  0.01800000   0.00000000
amazon.nova-lite-v1:0                             1   80000       20000            0    4000     20.0%  0.00606000   0.00090000
claude-3-5-haiku                                  1    2000        8000         1000     500     72.7%  0.00524000   0.00576000
amazon.nova-micro-v1:0                            1  100000       50000            0    5000     33.3%  0.00463750   0.00131250
TOTAL                                            15  725000     1714000         7000  226500     70.1%  0.44296250   0.20334750
prompt-cache hit rate: 70.1%    savings_usd: 0.20334750
note: example prices for verification, not live vendor rates
```

The same logs grouped by feature, as markdown:

```bash
tokenmeter report examples/openai.jsonl examples/anthropic.jsonl examples/bedrock.jsonl --by feature --format markdown
```

<!-- demo:feature -->
```text
| feature | requests | input | cache_read | cache_write | output | hit_rate | cost_usd | savings_usd |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| search | 5 | 520000 | 1560000 | 0 | 208000 | 75.0% | 0.31980000 | 0.11700000 |
| summarize | 3 | 6000 | 25000 | 6000 | 1500 | 67.6% | 0.07050000 | 0.06750000 |
| rewrite | 1 | 2000 | 6000 | 0 | 1500 | 75.0% | 0.02750000 | 0.00750000 |
| classify | 3 | 182000 | 78000 | 1000 | 9500 | 29.9% | 0.01593750 | 0.00797250 |
| chat | 3 | 15000 | 45000 | 0 | 6000 | 75.0% | 0.00922500 | 0.00337500 |
| TOTAL | 15 | 725000 | 1714000 | 7000 | 226500 | 70.1% | 0.44296250 | 0.20334750 |
prompt-cache hit rate: 70.1%    savings_usd: 0.20334750
note: example prices for verification, not live vendor rates
```

`--by user` uses the same columns. `--format json` prints the same figures as numbers for scripts.

### spikes

Flag UTC days or hours whose spend is strictly greater than `--multiple` (default 3) times the median of the previous `--periods` buckets. The default window is 7 days, or 24 hours when `--window hour`. The current bucket is not part of its own baseline. Calendar gaps between the first and last timestamp count as zero, so a quiet day pulls the median down. A median of zero flags any positive spend, and the ratio is shown as `inf`. Lines with no timestamp are skipped and do not change the exit code.

```bash
tokenmeter spikes examples/openai.jsonl --window day --multiple 3
```

<!-- demo:spikes -->
```text
1 spike above 3x the rolling median (window=day, periods=7)
bucket       spend_usd  median_usd   ratio  threshold_usd
----------  ----------  ----------  ------  -------------
2026-03-08  0.30750000  0.00307500  100.00     0.00922500
note: example prices for verification, not live vendor rates
```

2026-03-08 is 100 times the median of the previous seven days (`0.3075 / 0.003075`). Spend on that day is above `3 * 0.003075`.

### check

Compare total spend with `--budget` in USD. Exit 0 when spend is less than or equal to the budget. Exit 1 when spend is greater. Exit 2 when a log, price table, or budget is invalid.

```bash
tokenmeter check examples/openai.jsonl examples/anthropic.jsonl examples/bedrock.jsonl --budget 1
```

<!-- demo:check-ok -->
```text
spend_usd=0.44296250 budget_usd=1.00000000 status=ok
note: example prices for verification, not live vendor rates
```

```bash
tokenmeter check examples/openai.jsonl examples/anthropic.jsonl examples/bedrock.jsonl --budget 0.10
```

<!-- demo:check-over -->
```text
spend_usd=0.44296250 budget_usd=0.10000000 status=over
note: example prices for verification, not live vendor rates
```

Sample spend is `$0.44296250`. That is inside a `$1` budget (exit 0) and over a `$0.10` budget (exit 1). `--format json` prints the same spend, budget, and status.

```yaml
- run: tokenmeter check logs/*.jsonl --budget 25 --prices rates.json
```

## Development

```bash
pip install -e ".[dev]"
pytest
```

GitHub Actions runs that suite on Python 3.9, 3.10, 3.11, and 3.12.

## License

MIT. See [LICENSE](LICENSE).
