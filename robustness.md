# MGSM-Pro effort robustness check

The original Haiku sweep tested fixed benchmark questions. This follow-up tests whether the estimated gain from enabling thinking changes when the problems keep their general structure but use new names and numbers.

- Data: 25 families sampled with seed 4824 from the 246 eligible matched families. The manifest identifies each original AfriMGSM item, its five MGSM-Pro symbolic variants, and the revision for each source. We checked the original/variant mapping in English and matched numeric answer keys across English, Amharic, and Yoruba. The public symbolic files jointly change names and numbers; this is not a digits-only comparison.
- Settings: Claude Haiku 5.5, thinking disabled vs. medium adaptive effort, 4,096 output-token cap throughout. Original and modified questions were run anew under these same settings. One request per cell and no retries. This is a separate pilot from the main off-to-max, full-benchmark analysis.
- Scoring: compare the number on the final Answer line with the numeric gold key; capped and refused responses receive no credit. HTTP errors or incomplete batch results do not count as mathematical mistakes.
- Analysis: within each language, compute the gain from off to medium on the originals and on the variants. Subtract these two gains to estimate sensitivity to the variants. Bootstrap whole problem families, including all their versions and matched language results, for the intervals. Treat the 25 families as the independent question units; the 125 variants per language are not 125 independent problems.
- Result data: the batch receipt is only for retrieving the original submitted batch; the public manifest and a fully collected response ledger are sufficient for reproducing the analysis without another billable run. Never include a credential or the local .env in a commit or archive.

## Verified results

| Language | Originals (out of 25) | Variants (out of 125) | Variant minus original gain, pp (95% CI) |
|---|---:|---:|---:|
| English | 24 → 24 | 122 → 125 | +2.4 [0.0, 6.4] |
| Amharic | 23 → 22 | 108 → 103 | 0.0 [−5.6, 8.0] |
| Yoruba | 19 → 21 | 104 → 100 | −11.2 [−27.2, 4.0] |

Counts are thinking off → medium. There were no cap stops; one refusal counted as wrong. The sample does not establish a reliable reversal of the Yoruba effort gain.

From the project root:
```text
python robustness.py summarize robustness-manifest.jsonl robustness-results.jsonl
```

Only if intentionally running a new experiment: `python prepare_robustness.py robustness-manifest.jsonl` downloads the public data and refuses to overwrite an existing manifest. `python robustness_batch.py submit --confirm-new-batch` submits billable requests, checks the cost estimate, and requires fresh receipt and result paths. Use `--receipt PATH` and `--out PATH` when saving a separate new run. `python robustness_batch.py status` and `python robustness_batch.py collect` query the existing batch; they do not submit new generations.

Sources:
- AfriMGSM (IrokoBench), https://aclanthology.org/2025.naacl-long.139/
- MGSM-Pro, https://aclanthology.org/2026.aacl-long.129/ ; CC BY 4.0 release, https://huggingface.co/datasets/McGill-NLP/mgsm-pro
