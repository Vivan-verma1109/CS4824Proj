"""
Effort sweep harness for the CS 4824 multilingual reasoning project.

Runs every problem in every language at every effort condition (off, low, medium, high, max) on one Claude model,
scores it against the gold answer, and appends one row per call to a CSV.
Safe to stop and rerun: rows already in the CSV are skipped.

Setup:
    pip install anthropic datasets pandas
    export ANTHROPIC_API_KEY=...

Pilot (20 problems per language, 500 calls):
    python harness.py --limit 20 --out pilot.csv

Full run (6,250 calls):
    python harness.py --out results.csv
"""

import argparse
import csv
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic
import pandas as pd
from datasets import load_dataset

MODEL = "claude-haiku-5-5"  # confirm the exact ID on the Anthropic models page
MAX_TOKENS = 16000          # thinking counts toward this, so keep it roomy
EFFORTS = ["off", "low", "medium", "high", "max"]

# condition name -> extra API arguments
# "off" is low effort with thinking disabled: the floor of the sweep.
CONDITIONS = {
    "off": {"output_config": {"effort": "low"}, "thinking": {"type": "disabled"}},
    "low": {"output_config": {"effort": "low"}},
    "medium": {"output_config": {"effort": "medium"}},
    "high": {"output_config": {"effort": "high"}},
    "max": {"output_config": {"effort": "max"}, "thinking": {"type": "adaptive"}},
}

# language code -> (resource level, source)
LANGS = {
    "eng": ("high", "afrimgsm"),
    "spa": ("high", "mgsm"),      # Spanish is not in AfriMGSM, comes from original MGSM
    "yor": ("low", "afrimgsm"),
    "amh": ("low", "afrimgsm"),
    "zul": ("low", "afrimgsm"),
}

MGSM_ES_URL = (
    "https://raw.githubusercontent.com/google-research/url-nlp/main/mgsm/mgsm_es.tsv"
)

# Same English instruction for every language so only the problem text varies.
INSTRUCTION = (
    "Solve the following math problem. "
    "Finish with a final line in exactly this form: Answer: <number>"
)

FIELDS = [
    "lang", "resource", "problem_id", "effort", "gold", "pred", "correct",
    "output_tokens", "input_tokens", "stop_reason", "response",
]


def to_number(x):
    """Turn '1,234', '$18', 18.0 etc. into a float. None if it is not a number."""
    s = str(x).replace(",", "").replace("$", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


NUM = r"-?\d[\d,]*(?:\.\d+)?"


def extract_answer(text):
    """Number after the last 'Answer:' line, else the last number in the text."""
    tagged = re.findall(r"Answer:\s*\$?\s*(" + NUM + ")", text, flags=re.IGNORECASE)
    if tagged:
        return to_number(tagged[-1])
    anything = re.findall(NUM, text)
    return to_number(anything[-1]) if anything else None


def is_correct(pred, gold):
    return pred is not None and gold is not None and abs(pred - gold) < 1e-6


def load_lang(code):
    """Return a list of (question, gold) in benchmark order."""
    if LANGS[code][1] == "mgsm":
        df = pd.read_csv(MGSM_ES_URL, sep="\t", header=None, names=["question", "answer"],
                         quoting=csv.QUOTE_NONE)
        return [(q, to_number(a)) for q, a in zip(df["question"], df["answer"])]
    ds = load_dataset("masakhane/afrimgsm", code, split="test")
    return [(row["question"], to_number(row["answer_number"])) for row in ds]


def check_alignment(data):
    """Every language should share gold answers row by row. Report if not."""
    ref = [g for _, g in data["eng"]] if "eng" in data else None
    if ref is None:
        return
    for code, rows in data.items():
        golds = [g for _, g in rows]
        n = min(len(ref), len(golds))
        bad = [i for i in range(n) if ref[i] != golds[i]]
        status = "OK" if not bad and len(golds) == len(ref) else f"MISMATCH at rows {bad[:10]}"
        print(f"  {code}: {len(golds)} problems, alignment vs eng: {status}")


def ask(client, question, effort, retries=5):
    for attempt in range(retries):
        try:
            # Streaming is required by the SDK once max_tokens gets large.
            with client.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": f"{INSTRUCTION}\n\n{question}"}],
                **CONDITIONS[effort],
            ) as stream:
                resp = stream.get_final_message()
            text = "".join(b.text for b in resp.content if b.type == "text")
            return text, resp.usage.output_tokens, resp.usage.input_tokens, resp.stop_reason
        except (anthropic.RateLimitError, anthropic.APIConnectionError,
                anthropic.InternalServerError):
            time.sleep(2 ** attempt)
        except anthropic.BadRequestError as e:
            # The API rejected this condition (for example an unsupported effort level).
            with _warned_lock:
                if effort not in _warned:
                    _warned.add(effort)
                    print(f"  API rejected condition '{effort}': {e}")
            return "", 0, 0, "error"
    return "", 0, 0, "error"


_warned = set()
_warned_lock = threading.Lock()


def main():
    global MAX_TOKENS
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="results.csv")
    p.add_argument("--limit", type=int, default=None, help="first N problems per language")
    p.add_argument("--langs", nargs="+", default=list(LANGS))
    p.add_argument("--efforts", nargs="+", default=EFFORTS, choices=EFFORTS)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
    p.add_argument("--redo-truncated", action="store_true",
                   help="drop rows that hit max_tokens and run them again")
    args = p.parse_args()
    MAX_TOKENS = args.max_tokens

    if args.redo_truncated and os.path.exists(args.out):
        old = pd.read_csv(args.out)
        backup = args.out.replace(".csv", "_before_redo.csv")
        old.to_csv(backup, index=False)
        keep = old[old["stop_reason"] != "max_tokens"]
        keep.to_csv(args.out, index=False)
        print(f"Dropped {len(old) - len(keep)} truncated rows (backup saved to {backup})")

    print("Loading datasets")
    data = {code: load_lang(code) for code in args.langs}
    check_alignment(data)

    done = set()
    if os.path.exists(args.out):
        with open(args.out, newline="", encoding="utf-8") as f:
            done = {(r["lang"], int(r["problem_id"]), r["effort"]) for r in csv.DictReader(f)
                    if r["stop_reason"] != "error"}

    jobs = [
        (code, i, effort, q, gold)
        for code, rows in data.items()
        for i, (q, gold) in enumerate(rows[: args.limit])
        for effort in args.efforts
        if (code, i, effort) not in done
    ]
    print(f"{len(done)} calls already done, {len(jobs)} to run")

    client = anthropic.Anthropic()
    lock = threading.Lock()
    new_file = not os.path.exists(args.out)
    f = open(args.out, "a", newline="", encoding="utf-8")
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    if new_file:
        writer.writeheader()

    def run(job):
        code, i, effort, q, gold = job
        text, out_tok, in_tok, stop = ask(client, q, effort)
        pred = extract_answer(text)
        row = {
            "lang": code, "resource": LANGS[code][0], "problem_id": i, "effort": effort,
            "gold": gold, "pred": pred, "correct": int(is_correct(pred, gold)),
            "output_tokens": out_tok, "input_tokens": in_tok, "stop_reason": stop,
            "response": text,
        }
        with lock:
            writer.writerow(row)
            f.flush()

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for n, _ in enumerate(pool.map(run, jobs), 1):
            if n % 50 == 0:
                print(f"  {n}/{len(jobs)}")
    f.close()

    df = pd.read_csv(args.out)
    df = df[df["stop_reason"] != "error"]
    print("\nAccuracy")
    cols = [e for e in EFFORTS if e in set(df["effort"])]
    print(df.pivot_table(index="lang", columns="effort", values="correct")[cols].round(3))
    print("\nMean output tokens")
    print(df.pivot_table(index="lang", columns="effort", values="output_tokens")[cols].round(0))
    cut = (df["stop_reason"] == "max_tokens").sum()
    if cut:
        print(f"\nWarning: {cut} responses hit max_tokens. Raise MAX_TOKENS and rerun those.")


if __name__ == "__main__":
    main()