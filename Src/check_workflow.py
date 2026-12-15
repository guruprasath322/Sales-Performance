"""Run integration checks with python Src/check_workflow.py."""
import unittest
from uuid import uuid4

from workflow import build_workflow, run_request


class WorkflowChecks(unittest.TestCase):
    def setUp(self):
        self.graph = build_workflow()
        self.thread = uuid4().hex

    def run_review(self, **fields):
        return run_request(self.graph, self.thread, fields)

    def test_follow_up_and_separate_thread(self):
        result = self.run_review(region="South", product="Tab-X")
        self.assertEqual(result["status"], "needs_input")
        result = self.run_review(month="2026-09", comparison="2026-08", discount="40")
        self.assertEqual(result["scope"]["region"], "South")
        self.assertEqual(result["totals"]["return_rate"], 8.75)
        self.assertEqual(result["advice"][0]["issue"], "high returns")
        self.assertEqual(result["discount"]["status"], "declined")
        self.assertTrue(any(r["grade"] == "Relevant" and "row 61" in r["source"]
                            for r in result["evidence_review"]))
        other = run_request(self.graph, uuid4().hex, {"month": "2026-09"})
        self.assertEqual(other["status"], "needs_input")
        self.assertNotIn("region", other["scope"])

    def test_no_match_and_missing_cost(self):
        result = self.run_review(region="South", product="Tab-X", month="2026-03", comparison="2026-02")
        self.assertEqual(result["status"], "no_match")
        self.assertFalse(result["advice"])
        result = self.run_review(region="West", product="Tovin-D3", month="2026-09", comparison="2026-08")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["totals"]["gross_margin"])
        self.assertFalse(result["advice"])


if __name__ == "__main__":
    unittest.main()
