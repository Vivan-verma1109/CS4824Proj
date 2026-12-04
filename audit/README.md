# Scoring audit

This AI-assisted review used the saved incorrect outputs in [results.csv](../results.csv), without new model calls. Source SHA-256: `bc1ef7a4a28ea4fd024330945b670d93b7948a8affb33d9bdbc4cec51ad9bae8`.

## Sample and findings

[Audit records](CS4824-scoring-audit.csv) contain 50 rows each for Amharic, Yoruba, and Zulu. Eligible rows had saved `correct=0`. To reproduce the sample, initialize Python's `random.Random(4824)` once and work through `amh`, `yor`, and `zul` in that order. Sort eligible rows by numeric `problem_id` then lexical `effort`, draw 50 per language without replacement, and sort each draw again by the same key. The same problem can appear at several settings.

| Language | Different final value | Refusal, no answer | Equivalent answer missed |
| --- | ---: | ---: | ---: |
| Amharic | 47 | 3 | 0 |
| Yoruba | 48 | 0 | 2 |
| Zulu | 50 | 0 | 0 |

Both sampled Yoruba misses involve zero-based problem 140. The responses stated 20% and ended with `Answer: 1/5`. The parser extracted the numerator, `1`; the benchmark expects `20` in percentage points. Separately, we found this issue on problem 140 at low, medium, high, and max. Correcting the four confirmed records adds one correct response out of 250 (+0.4 percentage points) to Yoruba at each affected setting.

A final value that differs from the benchmark does not by itself establish a reasoning error: the wording or answer key can be ambiguous. This was not a native-speaker translation review. A sample drawn from rows labeled incorrect also cannot measure false credits in rows labeled correct. The two sampled misses involve one benchmark problem, and zero observed misses for a language is not proof of zero parser errors.

## Figure

Run `python figures/plot_accuracy_vs_tokens.py` from the repository root to rebuild the [accuracy-versus-median-tokens chart](../figures/accuracy-vs-median-output-tokens.svg) using the original scoring indicators. The chart uses 250 records per point. The max setting includes selected higher-cap reruns. Python 3 is sufficient; no other packages or API calls are needed. Use `--output` to write a separate SVG.
