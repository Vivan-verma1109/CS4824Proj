"""
Analysis for the CS 4824 effort sweep.

Usage:
    python -m pip install statsmodels
    python analysis.py results.csv

Prints:
  1. Accuracy and median output tokens by language and effort
  2. Gap to English per language, with 95% CIs (paired bootstrap over problems)
  3. How much each gap changes from off to max, with 95% CI
  4. Logistic regression: correct ~ effort x resource, SEs clustered by problem
"""

import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

EFFORTS = ["off", "low", "medium", "high", "max"]
LANGS = ["eng", "spa", "yor", "amh", "zul"]
N_BOOT = 5000
rng = np.random.default_rng(0)

path = sys.argv[1] if len(sys.argv) > 1 else "results.csv"
df = pd.read_csv(path)
df = df[df["stop_reason"] != "error"].copy()
# Calls that hit max_tokens never gave an answer, so they already count as wrong.
df["effort"] = pd.Categorical(df["effort"], EFFORTS, ordered=True)

print(f"{len(df)} rows, {df['problem_id'].nunique()} problems, "
      f"{(df['stop_reason'] == 'max_tokens').sum()} hit max_tokens (scored wrong)\n")

# 1. Descriptives
acc = df.pivot_table(index="lang", columns="effort", values="correct", observed=True).loc[LANGS]
tok = df.pivot_table(index="lang", columns="effort", values="output_tokens",
                     aggfunc="median", observed=True).loc[LANGS]
print("Accuracy")
print(acc.round(3), "\n")
print("Median output tokens")
print(tok.round(0), "\n")
print("Median tokens relative to English")
print((tok / tok.loc["eng"]).round(1), "\n")

# 2 and 3. Paired bootstrap over problems.
# Same 250 problems in every language, so resample problems, not rows.
cube = (df.pivot_table(index="problem_id", columns=["lang", "effort"], values="correct",
                       observed=True)
          .reindex(columns=pd.MultiIndex.from_product([LANGS, EFFORTS])))
arr = cube.to_numpy().reshape(len(cube), len(LANGS), len(EFFORTS))  # problem x lang x effort
n = arr.shape[0]
idx = rng.integers(0, n, size=(N_BOOT, n))
boot = np.nanmean(arr[idx], axis=1)                 # boot x lang x effort
point = np.nanmean(arr, axis=0)

eng = LANGS.index("eng")
gap_point = point[eng] - point                      # lang x effort, in accuracy units
gap_boot = boot[:, eng, :][:, None, :] - boot

def ci(x):
    lo, hi = np.percentile(x, [2.5, 97.5], axis=0)
    return lo, hi

lo, hi = ci(gap_boot)
print("Gap to English in points (95% CI)")
rows = []
for li, lang in enumerate(LANGS):
    if lang == "eng":
        continue
    rows.append([lang] + [f"{100*gap_point[li, e]:5.1f} [{100*lo[li, e]:5.1f}, {100*hi[li, e]:5.1f}]"
                          for e in range(len(EFFORTS))])
print(pd.DataFrame(rows, columns=["lang"] + EFFORTS).set_index("lang").to_string(), "\n")

off, mx = EFFORTS.index("off"), EFFORTS.index("max")
change_point = gap_point[:, mx] - gap_point[:, off]
change_boot = gap_boot[:, :, mx] - gap_boot[:, :, off]
clo, chi = ci(change_boot)
print("Change in gap from off to max, in points (negative = gap shrinks)")
for li, lang in enumerate(LANGS):
    if lang == "eng":
        continue
    sig = "  *" if (chi[li] < 0 or clo[li] > 0) else ""
    print(f"  {lang}: {100*change_point[li]:5.1f}  [{100*clo[li]:5.1f}, {100*chi[li]:5.1f}]{sig}")
print("  (* = 95% CI excludes zero)\n")

# 4. Logistic regression with problem clustered SEs
model = smf.logit(
    "correct ~ C(effort, Treatment('off')) * C(resource, Treatment('high'))", data=df
)
res = model.fit(disp=0, cov_type="cluster", cov_kwds={"groups": df["problem_id"]})
print(res.summary())

inter = [i for i, name in enumerate(res.params.index) if ":" in name]
R = np.zeros((len(inter), len(res.params)))
for row, col in enumerate(inter):
    R[row, col] = 1
wald = res.wald_test(R, scalar=True)
print(f"\nJoint test that all effort x resource interactions are zero: "
      f"chi2({len(inter)}) = {float(wald.statistic):.2f}, p = {float(wald.pvalue):.4f}")
print("Small p means effort changes accuracy at a different rate for low resource languages.")