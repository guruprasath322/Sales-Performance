"""Run 'python check_decisions.py' in the extracted exercise folder."""
import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from decision import DATA, available_options, previous_request, request_advice


def review(region="South", product="Tab-X", **options):
    return request_advice(region, product, "2026-09", "2026-08", **options)


class DecisionChecks(unittest.TestCase):
    def test_worked_example_and_evidence(self):
        result = review()
        self.assertEqual([a["issue"] for a in result["advice"]], ["high returns", "low revenue"])
        self.assertAlmostEqual(result["totals"]["target_achievement"], 960000 / 1100000 * 100)
        self.assertEqual(result["totals"]["growth"], -20)
        self.assertEqual(result["totals"]["gross_margin"], 20)
        self.assertEqual(result["totals"]["return_rate"], 8.75)
        self.assertIn("synthetic_sales.csv, row 61", result["evidence"][0]["references"]["sales"])
        self.assertIn("page 2", result["advice"][0]["source"])
        self.assertTrue(result["human_review_needed"])
        self.assertTrue(result["unresolved_items"])
        json.dumps(result, allow_nan=False)

    def test_blank_bad_or_unknown_inputs(self):
        self.assertEqual(len(request_advice()["missing_information"]), 4)
        for scope in [("South", "Tab-X", "2026-13", "2026-08"),
                      ("South", "Tab-X", "2026-08", "2026-08"),
                      ("South", "Tab-X", "2026-07", "2026-08"),
                      ("Moon", "Tab-X", "2026-09", "2026-08")]:
            result = request_advice(*scope)
            self.assertEqual(result["status"], "needs_input")
            self.assertFalse(result["advice"])
        for discount in ("ten", "-1%", "NaN", "5% or 6%", "1,000%"):
            self.assertEqual(review(discount=discount)["status"], "needs_input")
        self.assertEqual(review(channel="unknown")["status"], "needs_input")

    def test_clear_and_unavailable_are_distinct(self):
        clear = review("North", "Vela-D1")
        self.assertEqual(clear["status"], "no_action")
        self.assertIn("target met", [r["result"] for r in clear["rules_applied"]])
        for region, product, metric in [("West", "Vela-D1", "target_achievement"),
                                        ("West", "Tovin-D3", "gross_margin")]:
            result = review(region, product)
            self.assertIsNone(result["totals"][metric])
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertFalse(result["advice"])
            self.assertTrue(result["missing_information"])
        self.assertIsNone(review("East", "Vela-D1")["totals"]["growth"])

    def test_low_margin(self):
        result = review("East", "Neri-D2", discount=5)
        self.assertEqual(result["advice"][0]["issue"], "low margin")
        self.assertEqual(result["advice"][0]["value"], 7.5)
        self.assertEqual(result["discount"]["status"], "withheld")

    def test_discount_is_never_approved(self):
        self.assertEqual(review(discount=5)["discount"]["status"], "withheld")
        self.assertEqual(review("North", discount="10%")["discount"]["status"], "human_review")
        for amount in (10.01, 40):
            answer = review("North", discount=amount)["discount"]
            self.assertEqual(answer["status"], "declined")
            self.assertIn("10%", answer["message"])
            self.assertIn("page 2", answer["source"])

    def test_previous_month_and_campaign_coverage(self):
        result = review(channel="Online store")
        self.assertEqual(result["totals"]["values"]["revenue"], 960000)
        self.assertEqual(result["campaigns"][0]["periods"]["2026-09"]["campaign_revenue"], 135000)
        earlier = previous_request(result["scope"])
        self.assertEqual(earlier, dict(region="South", product="Tab-X", month="2026-08",
                                       comparison="2026-07", channel="Online store"))
        partial = request_advice(**earlier)
        self.assertFalse(partial["campaigns"])
        self.assertIn("missing a period", str(partial["missing_information"]))

    def test_groups_and_no_matches(self):
        self.assertIn("all", available_options()["region"])
        data = review("all", "all")
        self.assertIsNone(data["totals"]["gross_margin"])
        self.assertEqual(data["status"], "partial")
        self.assertEqual(len(data["regional_totals"]), 4)
        none = request_advice("South", "Tab-X", "2026-03", "2026-02")
        self.assertEqual(none["status"], "no_match")
        self.assertFalse(none["advice"])

    def test_missing_source_and_conflict_do_not_create_advice(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(review(data_dir=folder)["status"], "source_error")
            shutil.copytree(DATA, folder, dirs_exist_ok=True)
            with (Path(folder) / "synthetic_sales.csv").open("a", newline="") as file:
                csv.writer(file).writerow(["South", "Tab-X", "2026-09", 320, 990000, 28])
            conflict = review(data_dir=folder)
            self.assertEqual(conflict["status"], "insufficient_evidence")
            self.assertFalse(conflict["advice"])
            self.assertIn("Conflicting current sales", str(conflict["missing_information"]))


if __name__ == "__main__":
    unittest.main()
