"""Compare first-pass and final snapshots, using the corrected scorer."""
from collections import Counter, defaultdict
import argparse
import csv
import json
from pathlib import Path

from scoring import grade_answer, is_correct, to_number


def read(path):
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            key = (r["lang"], int(r["problem_id"]), r["effort"])
            if key in result:
                raise ValueError(f"{path}: duplicate {key}")
            # One snapshot was exported with Windows line endings inside quoted text.
            r["response"] = r["response"].replace("\r\n", "\n")
            result[key] = r
    return result


def compare(first, final):
    if set(first) != set(final):
        raise ValueError("First and final snapshots do not have identical keys")
    retry = defaultdict(Counter)
    accuracy = defaultdict(Counter)
    unexpected = []
    for (lang, i, effort), before in first.items():
        after = final[lang, i, effort]
        gold = to_number(before["gold"])
        if gold is None or gold != to_number(after["gold"]):
            raise ValueError(f"Answer key mismatch: {lang}/{i}/{effort}")

        def correct(row):
            return is_correct(grade_answer(row["response"], lang, i, row["stop_reason"]), gold)

        old, new = correct(before), correct(after)
        totals = accuracy[f"{lang}/{effort}"]
        totals.update({"n": 1, "first_correct": int(old), "final_correct": int(new)})
        if before["stop_reason"] == "max_tokens":
            r = retry[f"{lang}/{effort}"]
            r.update({"first_cap_stops": 1, "replaced_rows": int(before != after),
                      "remaining_cap_stops": int(after["stop_reason"] == "max_tokens"),
                      "gains": int(new and not old), "losses": int(old and not new)})
        elif before != after:
            unexpected.append((lang, i, effort))
    return {"accuracy_counts": accuracy, "retry_counts": retry,
            "changed_without_first_cap_stop": unexpected}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("first", type=Path)
    p.add_argument("final", type=Path)
    args = p.parse_args()
    print(json.dumps(compare(read(args.first), read(args.final)), indent=2, sort_keys=True))
