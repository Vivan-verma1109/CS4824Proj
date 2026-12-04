import csv
from pathlib import Path
import tempfile
import unittest

from scoring import extract_answer, grade_answer, is_correct, rescore


class ScorerTests(unittest.TestCase):
    def test_ordinary_and_formatted_numbers(self):
        for text, answer in (
            ("Answer: 1,234.5", 1234.5),
            ("**Answer: $18**", 18),
            ("Answer: −3.25.", -3.25),
            ("Answer: 95 minutes", 95),
            ("Answer: 95 minutos", 95),
            ("Answer: 20%", 20),
            ("Answer: 95\nAnswer: 92", 92),
        ):
            with self.subTest(text=text):
                self.assertEqual(extract_answer(text), answer)

    def test_malformed_answer_does_not_fall_back_to_working(self):
        for text in ("Working: 20 + 5 = 25", "Answer: 20\nAnswer: unknown",
                     "Answer: 1,23", "Answer: 1/0", "Answer: 3/"):
            with self.subTest(text=text):
                self.assertIsNone(extract_answer(text))

    def test_only_verified_percentage_item_converts_fraction_to_points(self):
        text = "Answer: 1/5"
        self.assertEqual(grade_answer(text, "yor", 140), 20)
        self.assertAlmostEqual(grade_answer(text, "yor", 139), 0.2)
        self.assertAlmostEqual(grade_answer("Answer: 1/5%", "yor", 140), 0.2)
        self.assertAlmostEqual(grade_answer("Answer: 1/5%", "yor", 139), 0.2)

    def test_zulu_fraction_is_not_its_numerator(self):
        for text in ("Answer: 16/75", "Answer: 16/75 litres (≈ 0.21 litres)"):
            pred = grade_answer(text, "zul", 111)
            self.assertAlmostEqual(pred, 16 / 75)
            self.assertFalse(is_correct(pred, 16))

    def test_refused_or_unterminated_answers(self):
        self.assertIsNone(grade_answer("Answer: 1", "eng", 0, "refusal"))
        self.assertIsNone(grade_answer("Working\nAnswer: 16", "eng", 0, "max_tokens"))
        self.assertEqual(grade_answer("Answer: 16\nOther", "eng", 0, "max_tokens"), 16)

    def test_offline_cli_keeps_source_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            source, target = Path(d) / "old.csv", Path(d) / "new.csv"
            data = "lang,problem_id,stop_reason,gold,pred,correct,response\n"
            data += "yor,140,end_turn,20,1,0,Answer: 1/5\n"
            source.write_text(data, encoding="utf-8")
            self.assertEqual(rescore(source, target), (1, 1))
            with target.open(encoding="utf-8", newline="") as f:
                self.assertEqual(next(csv.DictReader(f))["correct"], "1")
            with self.assertRaises(FileExistsError):
                rescore(source, target)
            with self.assertRaises(FileExistsError):
                rescore(source, source)
            self.assertEqual(source.read_text(encoding="utf-8"), data)


if __name__ == "__main__":
    unittest.main()
