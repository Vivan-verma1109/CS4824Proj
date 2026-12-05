# Effort-dependent multilingual reasoning gaps

We evaluate whether Claude Haiku's API effort settings change math accuracy gaps between English and four other languages. The sweep uses 250 problems per language and setting, for 6,250 scored responses in the saved run.

## Which results are which?

- [Original sweep Results section](CS%204824%20Results%20Section.pdf): Vivan's companion write-up, using the original grading of the final snapshot. The earlier `CS4824_Results_Section.pdf` is a historical draft. The original sweep uses Spanish from MGSM and the other four languages from AfriMGSM; the token counts are measured output tokens, not a direct measurement of compute.
- [Scoring audit](audit/README.md) and [retry check](audit/retry-comparison.json): offline checks on the original sweep. The first- and final-pass CSVs are preserved.
- [MGSM-Pro robustness check](robustness.md): a separate off-versus-medium experiment with fresh calls and its own matched prompts, data, and scoring summary. It does not update the original sweep tables.
- `group30-report.pdf` is the separate NeurIPS-format final report for Canvas. It includes both experiments.

## Reproduce the saved analysis

From the repository root, using PowerShell 7:

```powershell
pwsh -File ./analyze_effort.ps1
```

This uses the saved CSV and requires no API key or third-party packages. It checks the language × effort × problem keys and saved gold answers, counts answers that switch correctness between `off` and `max`, and generates two slide-sized figures.

- [Accuracy across all five effort settings](figures/accuracy-by-effort.svg)
- [Change in the accuracy gap with English](figures/gap-change.svg)
- [Accuracy versus median output tokens](figures/accuracy-vs-median-output-tokens.svg) (all five languages, five settings; selected higher-cap max retries remain in the saved results)

Regenerate the token figure with `python figures/plot_accuracy_vs_tokens.py`.

For the original analysis, which also reports median output tokens and fits the effort × resource-group regression:

```text
python -m pip install numpy pandas statsmodels
python regress.py results.csv
```

## Experimental design

- **Language coverage.** English, Amharic, Yoruba, and Zulu come from [AfriMGSM](https://huggingface.co/datasets/masakhane/afrimgsm). Spanish comes from [MGSM](https://github.com/google-research/url-nlp/tree/main/mgsm). The harness uses benchmark order for pairing and compares numeric gold answers. Matching gold answers are one alignment check.
- **Model and settings.** The harness specifies `claude-haiku-5-5` and uses five API configurations. `off` sets low effort and disables thinking, and `max` sets max effort and requests adaptive thinking. The labels are categorical API configurations. The saved output-token counts are a separate measure.
- **Scoring.** The English instruction is held fixed across languages. The original CSVs used a regex with a last-number fallback. The updated scorer uses the last explicit `Answer:` tag, parses fractions as whole values, and converts unmarked fractions to percentage points only for the audited Yoruba item documented below. It compares the parsed value with the gold answer within a numerical tolerance of `1e-6`.
- **Comparison.** Gap narrowing is the language's accuracy gain minus English's gain, in percentage points. The interval resamples problem IDs jointly across language and effort conditions. These are individual 95% intervals.

The saved experiment measures performance on these translated math questions. English and Spanish started near the accuracy ceiling. The experiment does not vary the model's training data or identify the cause of each language gap.

## Scoring audit and offline rescoring

See the [150-row scoring audit](audit/README.md). The revised scorer adds four correct labels for Yoruba question 140 (zero-based), where `1/5` is 20%, and removes two false credits for Zulu question 111, where `16/75` was read as 16. Each of the two saved 6,250-row snapshots has these same six label changes. The original CSVs and published Results PDF remain unchanged. The figures above show the original grades.

Run the tests and generate separate rescored CSVs without an API key:

```text
python -m unittest -v
python scoring.py results.csv results_rescored.csv
python scoring.py results_before_redo.csv results_before_redo_rescored.csv
```

Pass a new output name: the rescoring tool refuses to overwrite existing files. It does not fix translation or answer-key issues, and percentage conversion for unmarked fractions requires independent item metadata rather than guessing from the gold number. Keep original and rescored results labeled separately.

## Run the evaluation harness

Install `anthropic`, `datasets`, and `pandas`, then set `ANTHROPIC_API_KEY` in the environment or in an ignored local `.env` next to `file.py`. The latter uses `python-dotenv`. Use a fresh output path for a new run. Requests may incur API charges.

```text
python -m pip install anthropic datasets pandas python-dotenv
python file.py --limit 20 --out new-pilot.csv
```

## Follow-up and retry checks

- [MGSM-Pro robustness check](robustness.md): compare thinking off with medium effort on 25 original problem families and five name-and-number variants per family in English, Amharic, and Yoruba. The code, pinned prompts, and all 900 recorded responses are included.
- Compare the original 16k run with the selective 64k retries using the corrected scorer (no API key required):

```text
python compare_retries.py results_before_redo.csv results.csv
```

The script checks matched keys, identifies the replacement rows, and reports corrected counts for both snapshots. The first pass is the common-cap comparison; the final snapshot includes fresh attempts for capped rows. The two are not interchangeable.
