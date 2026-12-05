from pathlib import Path
import unittest

from compare_retries import compare, read


class RetryTests(unittest.TestCase):
    def test_saved_snapshots(self):
        root = Path(__file__).parent
        r = compare(read(root / "results_before_redo.csv"), read(root / "results.csv"))
        counts = r["retry_counts"].values()
        self.assertEqual(43, sum(v["replaced_rows"] for v in counts))
        self.assertEqual(6, sum(v["remaining_cap_stops"] for v in counts))
        self.assertEqual([], r["changed_without_first_cap_stop"])
