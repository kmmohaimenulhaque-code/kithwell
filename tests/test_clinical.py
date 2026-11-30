"""Clinical logic tests: DDI table (8 pairs), discharge diff, scribe topics."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.core.discharge import checklist_72h, diff_discharge
from server.core.medications import DDI_TABLE, check_ddi
from server.core.scribe import classify_topic, summarize_visit


class TestDDI(unittest.TestCase):
    def test_eight_pairs(self):
        self.assertEqual(len(DDI_TABLE), 8)
        for pair, detail in DDI_TABLE.items():
            self.assertEqual(len(pair), 2)
            self.assertIn("citation", detail)
            self.assertIn("dailymed", detail["citation"].lower())
            self.assertIn(detail["severity"], {"high", "moderate"})

    def test_each_pair_detected(self):
        for pair in DDI_TABLE:
            names = sorted(pair)
            warnings = check_ddi(names)
            self.assertEqual(len(warnings), 1, names)
            self.assertEqual(set(warnings[0]["drugs"]), set(names))

    def test_no_warning_for_safe_pair(self):
        self.assertEqual(check_ddi(["paracetamol", "vitamin d"]), [])

    def test_case_insensitive(self):
        self.assertEqual(len(check_ddi(["Warfarin", "IBUPROFEN"])), 1)


class TestDischargeDiff(unittest.TestCase):
    def test_categories(self):
        home = [
            {"name": "Warfarin", "dose": "5 mg"},
            {"name": "Lisinopril", "dose": "10 mg"},
            {"name": "Metformin", "dose": "500 mg"},
        ]
        discharge = [
            {"name": "Warfarin", "dose": "7.5 mg"},
            {"name": "Lisinopril", "dose": "10 mg"},
            {"name": "Amlodipine", "dose": "5 mg"},
        ]
        diff = diff_discharge(home, discharge)
        self.assertEqual(len(diff["added"]), 1)
        self.assertEqual(diff["added"][0]["name"], "Amlodipine")
        self.assertEqual(len(diff["modified"]), 1)
        self.assertEqual(len(diff["silent_omissions"]), 1)
        self.assertEqual(diff["silent_omissions"][0]["name"], "Metformin")
        self.assertEqual(len(diff["unchanged"]), 1)

    def test_stopped_held_when_noted(self):
        home = [{"name": "Ibuprofen", "dose": "200 mg", "status": "stopped"}]
        diff = diff_discharge(home, [])
        self.assertEqual(len(diff["stopped_held"]), 1)
        self.assertEqual(len(diff["silent_omissions"]), 0)

    def test_checklist_72h(self):
        diff = diff_discharge([{"name": "Metformin", "dose": "500 mg"}], [])
        items = checklist_72h(diff)
        self.assertTrue(len(items) >= 6)
        self.assertTrue(any("Silent Omission" in i["task"] or "silent omissions" in i["task"].lower() for i in items))


class TestScribe(unittest.TestCase):
    def test_topic_classification(self):
        self.assertEqual(classify_topic("The pharmacy will deliver the prescription."), "medication")

    def test_extractive_summary_uses_source_sentences(self):
        notes = "Blood pressure was 120 over 80. The next appointment is Tuesday."
        result = summarize_visit(notes)
        self.assertTrue(result["summary"])
        self.assertIn(result["sentences"][0], notes)


if __name__ == "__main__":
    unittest.main()
