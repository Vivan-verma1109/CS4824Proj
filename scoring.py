"""Numeric answer grading shared by the harness and the offline rescoring CLI."""
import argparse
import csv
from fractions import Fraction
import math
from pathlib import Path
import re
import unicodedata

# Independently audited: AfriMGSM Yoruba item 140 asks for a proportion
# represented by the benchmark in percentage points. Do not infer units from gold.
PERCENTAGE_ITEMS = frozenset({("yor", 140)})
NUMBER = r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
FRACTION = re.compile(rf"({NUMBER})\s*/\s*({NUMBER})\s*(%)?$")
SCALAR = re.compile(rf"\$?\s*({NUMBER})\s*(%)?$")
UNIT_SUFFIX = re.compile(
    r"\s+(?:minutes?|minutos?|mins?|litres?|liters?|seconds?|segundos?|hours?|horas?|km|kg|lbs?)$",
    re.IGNORECASE,
)
APPROX_SUFFIX = re.compile(r"\s+\((?:≈|~)\s*[^()]*\)$")
TAG = re.compile(r"\bAnswer:[ \t]*", re.IGNORECASE)


def to_number(value):
    """Read a scalar benchmark answer; reject missing and non-finite values."""
    try:
        number = float(str(value).replace(",", "").replace("$", "").strip())
        return number if math.isfinite(number) else None
    except (ValueError, OverflowError):
        return None


def extract_answer(text, *, percentage=False):
    """Parse the last explicit tagged answer, never an intermediate calculation."""
    text = unicodedata.normalize("NFKC", text or "").replace("\u2212", "-").replace("\u2044", "/")
    tags = list(TAG.finditer(text))
    if not tags:
        return None
    tail = text[tags[-1].end():].split("\n", 1)[0].strip()
    tail = tail.strip("*_ " + chr(96)).removesuffix(".").rstrip()
    if tail.startswith("$") and tail.endswith("$"):
        tail = tail.strip("$").strip()
    tail = UNIT_SUFFIX.sub("", APPROX_SUFFIX.sub("", tail))
    frac = FRACTION.fullmatch(tail)
    if frac:
        a, b, mark = frac.groups()
        try:
            value = Fraction(a.replace(",", "")) / Fraction(b.replace(",", ""))
            return float(value * 100 if percentage and not mark else value)
        except (ValueError, ZeroDivisionError, OverflowError):
            return None
    scalar = SCALAR.fullmatch(tail)
    if not scalar:
        return None
    return to_number(scalar.group(1))


def is_correct(pred, gold):
    return pred is not None and gold is not None and abs(pred - gold) < 1e-6


def grade_answer(text, lang, problem_id, stop_reason=None):
    if stop_reason in {"error", "refusal"}:
        return None
    # Without a line terminator, a cap may have cut off the answer mid-number.
    if stop_reason == "max_tokens" and not (text or "").endswith(("\n", "\r")):
        tags = list(TAG.finditer(text or ""))
        if not tags or "\n" not in text[tags[-1].end():]:
            return None
    return extract_answer(text, percentage=(lang, int(problem_id)) in PERCENTAGE_ITEMS)


def rescore(source, target):
    """Write a new CSV from saved responses without API calls or overwrites."""
    with Path(source).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"lang", "problem_id", "response", "stop_reason", "gold", "pred", "correct"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("Input must be a results CSV with the original harness columns")
        fields = reader.fieldnames
        rows = list(reader)
    changed = 0
    for r in rows:
        pred = grade_answer(r["response"], r["lang"], r["problem_id"], r["stop_reason"])
        correct = str(int(is_correct(pred, to_number(r["gold"]))))
        changed += correct != r["correct"]
        r["pred"], r["correct"] = pred, correct
    with Path(target).open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows), changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="a saved harness CSV")
    parser.add_argument("target", type=Path, help="a new CSV; never overwrites an existing file")
    args = parser.parse_args()
    try:
        n, changed = rescore(args.source, args.target)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Scored {n} saved responses; {changed} correctness labels changed.")


if __name__ == "__main__":
    main()
