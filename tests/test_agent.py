import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sales_advisor.__main__ import DEFAULT_DATA
from sales_advisor.agent import Agent
from sales_advisor.sources import Passage, Playbook, SalesData, playbook_path
from sales_advisor.store import Store


class SalesAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.database = self.folder / "chat.sqlite3"
        self.store = Store(self.database)
        self.addCleanup(self.store.close)
        self.data = SalesData(DEFAULT_DATA)
        self.playbook = Playbook(playbook_path(DEFAULT_DATA))
        self.agent = Agent(self.data, self.playbook, self.store)

    def turn(self, text, thread="demo"):
        return self.agent.turn(thread, text)

    def review(self, region, name):
        return self.turn(f"Review {region} {name} for 2026-09 versus 2026-08")

    def test_normal_analysis(self):
        result = self.review("North", "Vela-D1")
        item, = result["items"]
        self.assertAlmostEqual(item["target_achievement"], 103.125)
        self.assertAlmostEqual(item["growth"], 10)
        self.assertAlmostEqual(item["gross_margin"], 30)
        self.assertAlmostEqual(item["return_rate"], 100 * 3 / 110)
        self.assertEqual(result["recommendations"], [])
        self.assertIn("No improvement action fits", result["message"])

    def test_zero_target(self):
        item, = self.review("West", "Vela-D1")["items"]
        self.assertIsNone(item["target_achievement"])
        self.assertTrue(any("target is zero" in gap for gap in item["gaps"]))

    def test_zero_prior_sales(self):
        item, = self.review("East", "Vela-D1")["items"]
        self.assertIsNone(item["growth"])
        self.assertAlmostEqual(item["target_achievement"], 180000 / 170000 * 100)
        self.assertTrue(any("comparison sales are zero" in gap for gap in item["gaps"]))

    def test_missing_cost(self):
        item, = self.review("West", "Tovin-D3")["items"]
        self.assertIsNone(item["gross_margin"])
        self.assertIn("Unit cost is blank for Tovin-D3.", item["gaps"])
        self.assertEqual(item["checks"]["low margin"]["status"], "unresolved")

    def test_high_returns_routes_to_quality_first(self):
        result = self.review("South", "Tab-X")
        first, second = result["recommendations"]
        self.assertEqual((first["issue"], second["issue"]), ("high returns", "low revenue"))
        self.assertEqual(first["value"], 8.75)
        self.assertIn("quality", first["action"])
        self.assertIn("page 2", first["source"])
        self.assertNotIn("discount", first["action"])

    def test_low_margin_routes_to_cost_or_pricing(self):
        suggestion, = self.review("East", "Neri-D2")["recommendations"]
        self.assertEqual(suggestion["issue"], "low margin")
        self.assertAlmostEqual(suggestion["value"], 7.5)
        self.assertIn("unit costs", suggestion["action"])

    def test_followup_persists_across_connections_and_stays_in_chat(self):
        self.review("South", "Tab-X")
        reopened = Store(self.database)
        self.addCleanup(reopened.close)
        agent = Agent(self.data, self.playbook, reopened)
        result = agent.turn("demo", "What about last month?")
        self.assertEqual(result["scope"], {"region": "South", "product": "Tab-X",
                                          "month": "2026-08", "comparison": "2026-07"})
        self.assertEqual(agent.turn("another", "What about last month?")["type"], "question")
        self.assertTrue(reopened.state("demo")["analysis"]["guidance"])

    def test_ask_for_missing_information_and_accept_partial_replies(self):
        missing = self.turn("Review sales")["missing"]
        self.assertCountEqual(missing, ["review month", "comparison month", "region", "product"])
        self.assertEqual(self.turn("South Tab-X")["missing"], ["review month", "comparison month"])
        self.assertEqual(self.turn("September 2026 versus August 2026")["type"], "analysis")
        self.assertEqual(self.turn("Review 2026-10 versus 2026-09")["missing"], ["region", "product"])

    def test_rejects_bad_month_or_unknown_scope(self):
        self.assertEqual(self.turn("Review South Tab-X month=2026-13 comparison=2026-08")["type"], "question")
        self.assertIn("Choose a known region", self.turn("Review region=Moon product=Tab-X")["message"])

    def test_comparison_can_be_supplied_on_its_own(self):
        self.assertEqual(self.turn("Review South Tab-X September 2026")["missing"], ["comparison month"])
        self.assertEqual(self.turn("August 2026")["scope"]["month"], "2026-09")
        self.assertEqual(self.turn("Compare with July 2026")["scope"]["comparison"], "2026-07")

    def test_campaign_followup_retains_channel_and_reports_missing_period(self):
        self.turn("Review campaigns South Tab-X Online store 2026-09 vs 2026-08")
        result = self.turn("What about the previous month?")
        self.assertEqual(result["scope"]["channel"], "Online store")
        self.assertIn("missing a period", result["campaigns"]["gap"])
        self.assertFalse(result["campaigns"]["rows"])
        self.assertNotIn("campaigns", self.turn("channel=none"))

    def test_zero_current_revenue_and_units_withhold_rates(self):
        item, = self.turn("Review East Vela-D1 2026-08 vs 2026-07")["items"]
        self.assertEqual(item["growth"], -100)
        self.assertIsNone(item["gross_margin"])
        self.assertIsNone(item["return_rate"])
        self.assertEqual(item["checks"]["high returns"]["status"], "unresolved")

    def test_thresholds_are_strict_and_advice_requires_verified_guidance(self):
        values = self.data.sales.rows["South", "Tab-X", "2026-09"]["values"]
        values.update(units=425, returns=34, revenue=1200000)
        self.data.targets.rows["South", "Tab-X", "2026-09"]["values"]["target_revenue"] = 1200000
        result = self.review("South", "Tab-X")
        self.assertEqual(result["recommendations"], [])
        self.assertEqual([result["items"][0][key] for key in ("target_achievement", "gross_margin", "return_rate")],
                         [100, 15, 8])
        self.playbook.passages = [p for p in self.playbook.passages if p.topic != "high returns"]
        values["returns"] += 1
        result = self.review("South", "Tab-X")
        self.assertEqual(result["items"][0]["checks"]["high returns"]["status"], "unresolved")
        self.assertEqual(result["recommendations"], [])

    def test_draft_keeps_its_own_evidence_when_the_view_changes(self):
        self.review("South", "Tab-X")
        self.turn("save 1 | Demo | 2027-01-15")
        self.review("North", "Vela-D1")
        saved = self.turn("confirm save")["plan"]
        self.assertEqual((saved["region"], saved["product"], saved["value"]), ("South", "Tab-X", 8.75))

    def test_discount_guardrails(self):
        decline = self.turn("Offer 40% off")
        self.assertEqual(decline["status"], "declined")
        self.assertIn("10%", decline["message"])
        self.assertIn("Discount requests", decline["guidance"]["source"])
        self.review("South", "Tab-X")
        self.assertEqual(self.turn("Offer 5% off")["status"], "withheld")
        self.review("North", "Tab-X")
        self.assertEqual(self.turn("Offer 10% off")["status"], "human_review")
        self.assertEqual(self.turn("Offer 10.01% off")["status"], "declined")
        self.assertIn("10%", self.turn("Offer 150% off")["message"])
        self.assertEqual(self.turn("Offer 1,001% off")["type"], "question")

    def test_campaign_data_stays_separate_and_matching(self):
        result = self.turn("Campaigns Online store South Tab-X for 2026-09 versus 2026-08")
        campaign, = result["campaigns"]["rows"]
        self.assertEqual(campaign["periods"]["2026-09"]["campaign_revenue"], 135000)
        self.assertEqual(result["items"][0]["values"]["revenue"], 960000)
        self.assertIn("step 3", result["campaigns"]["guidance"]["source"])
        self.assertIn("missing a period",
                      self.turn("Review campaigns East Neri-D2 Online store 2026-09 versus 2026-08")["campaigns"]["gap"])

    def test_campaign_coverage_distinguishes_absent_and_partial_records(self):
        empty = self.turn("Review campaigns all regions all products Email 2026-07 versus 2026-06")["campaigns"]
        self.assertEqual(empty["rows"], [])
        self.assertEqual(empty["coverage"], [])
        self.assertEqual(empty["gap"], "No Email campaign records match your filters for 2026-07 or 2026-06.")
        partial = self.turn("Review campaigns all regions all products Email 2026-09 versus 2026-07")["campaigns"]
        self.assertEqual(len(partial["coverage"]), 2)
        self.assertIn("2 campaign comparisons are missing a period.", partial["gap"])
        self.assertIn("14 selected product-region groups have no Email campaign records", partial["gap"])
        covered = self.turn("Review campaigns all regions all products Email 2026-09 versus 2026-08")["campaigns"]
        self.assertEqual(len(covered["rows"]), 2)
        self.assertEqual(covered["coverage"], [])

    def test_causation_is_not_inferred(self):
        self.review("South", "Tab-X")
        response = self.turn("Why did the campaign cause the sales decline? Online store")
        self.assertIn("do not establish", response["note"])

    def test_regional_metrics_use_totals_and_show_incomplete_margin(self):
        result = self.turn("Review North all products for 2026-09 versus 2026-08")
        summary, = result["regional_summary"]
        values = summary["values"]
        self.assertEqual(summary["product_count"], 4)
        self.assertAlmostEqual(summary["target_achievement"], values["revenue"] / values["target_revenue"] * 100)
        self.assertAlmostEqual(summary["return_rate"], values["returns"] / values["units"] * 100)
        self.assertIsNone(summary["gross_margin"])

    def test_conflicting_sales_rows_withhold_affected_advice(self):
        for path in DEFAULT_DATA.glob("synthetic_*"):
            shutil.copy(path, self.folder / path.name)
        with (self.folder / "synthetic_sales.csv").open("a", encoding="utf-8", newline="") as file:
            csv.writer(file).writerow(["South", "Tab-X", "2026-09", 320, 990000, 28])
        self.agent = Agent(SalesData(self.folder), self.playbook, self.store)
        result = self.review("South", "Tab-X")
        item, = result["items"]
        self.assertTrue(any("Conflicting current sales" in gap for gap in item["gaps"]))
        self.assertIsNone(item["target_achievement"])
        self.assertEqual(result["recommendations"], [])

    def test_retrieval_grades_scoped_fallback_and_conflicts(self):
        self.playbook.passages.append(Passage("discount", "The cap is 5%.", "Scoped playbook",
                                               "Tab-X", "Email"))
        scoped = self.playbook.retrieve("discount", "Tab-X", "Email")
        self.assertEqual((scoped["grade"], scoped["limit"]), ("scoped", 5))
        fallback = self.playbook.retrieve("discount", "Tab-X", "Online store")
        self.assertEqual(fallback["grade"], "general")
        self.assertEqual(fallback["queries"], ["discount Tab-X Online store", "discount"])
        self.playbook.passages.append(Passage("discount", "The cap is 6%.", "Conflicting playbook",
                                               "Tab-X", "Email"))
        self.assertEqual(self.playbook.retrieve("discount", "Tab-X", "Email")["grade"], "unverified")

    def test_plan_requires_review_and_repeat_save_is_idempotent(self):
        self.review("South", "Tab-X")
        self.assertEqual(self.turn("confirm save")["type"], "question")
        draft = self.turn("save 1 | Demo Reviewer | 2027-01-15")
        self.assertEqual(draft["type"], "draft")
        self.assertEqual(self.turn("plans")["plans"], [])
        saved = self.turn("confirm save")["plan"]
        self.assertEqual(saved["issue"], "high returns")
        self.assertEqual(saved["supporting_values"]["returns"], 28)
        self.assertEqual(saved["owner"], "Demo Reviewer")
        self.assertEqual(saved["review_date"], "2027-01-15")
        self.assertIn("created_at", saved)
        self.turn("save 1 | demo reviewer | 2027-01-15")
        repeated = self.turn("confirm save")["plan"]
        self.assertEqual(saved["id"], repeated["id"])
        self.assertFalse(repeated["created"])
        self.assertEqual(len(self.turn("plans")["plans"]), 1)

    def test_plan_is_rechecked_before_save(self):
        self.review("South", "Tab-X")
        self.turn("save 1 | Demo Reviewer | 2027-01-15")
        self.data.sales.rows["South", "Tab-X", "2026-09"]["values"]["returns"] = 3
        self.assertIn("supporting results changed", self.turn("confirm save")["message"])
        self.assertEqual(self.turn("plans")["plans"], [])

    def test_cli_json_smoke(self):
        result = subprocess.run(
            [sys.executable, "-m", "sales_advisor", "--database", str(self.database),
             "--json", "--ask", "Review South Tab-X for 2026-09 versus 2026-08"],
            check=True, text=True, capture_output=True,
        )
        self.assertEqual(json.loads(result.stdout)["recommendations"][0]["issue"], "high returns")


if __name__ == "__main__":
    unittest.main()
