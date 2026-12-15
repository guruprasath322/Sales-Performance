import shutil
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from fastapi.testclient import TestClient

from sales_advisor.__main__ import DEFAULT_DATA
from sales_advisor.agent import Agent
from sales_advisor.sources import Playbook, SalesData, playbook_path
from sales_advisor.store import Store
from sales_advisor.web import create_app


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.database = self.folder / "history.sqlite3"
        self.client = TestClient(create_app(DEFAULT_DATA, self.database))
        self.addCleanup(self.client.close)
        self.url = "/api/reviews/" + "a" * 32
        self.open()

    def open(self):
        response = self.client.post(self.url + "/open")
        self.assertEqual(response.status_code, 200)
        self.state = response.json()
        return self.state

    def send(self, text):
        body = {"text": text, "revision": self.state["revision"]}
        response = self.client.post(self.url + "/message", json=body)
        self.assertEqual(response.status_code, 200)
        self.state = response.json()
        return self.state

    def test_static_files_policy_and_local_only_access(self):
        root = self.client.get("/")
        self.assertIn('/static/app.js', root.text)
        self.assertIn("no-store", root.headers["cache-control"])
        for name in ("app.js", "charts.js", "panels.js", "views.js", "export.js", "ui.js", "style.css", "mark.svg"):
            self.assertEqual(self.client.get("/static/" + name).status_code, 200)
        self.assertEqual(self.client.get("/playbook").headers["content-type"], "application/pdf")
        self.assertEqual(self.client.get("/.sales-advisor/history.sqlite3").status_code, 404)
        self.assertEqual(self.client.post("/api/reviews/demo/open").status_code, 422)
        self.assertEqual(self.client.post(self.url + "/open", headers={"Origin": "https://outside.invalid"}).status_code, 403)
        self.assertEqual(self.client.get("/", headers={"Host": "outside.invalid"}).status_code, 400)

    def test_default_totals_and_history_come_from_source_rows(self):
        data = self.state
        self.assertTrue(data["options"]["demo"])
        self.assertIn("page 2", data["policy"]["evidence"]["source"])
        self.assertIn("step 3", data["policy"]["campaign"]["source"])
        self.assertEqual(data["policy"]["discount"]["limit"], 10)
        self.assertEqual(len(data["history"]), 6)
        self.assertEqual(data["history"][-1]["values"], data["total"]["values"])
        self.assertEqual(data["total"]["values"]["revenue"], 1905450)
        self.assertAlmostEqual(data["total"]["growth"], 100 * (1905450 - 2146550) / 2146550)
        self.assertAlmostEqual(data["total"]["return_rate"], 39 / 630 * 100)
        self.assertEqual(data["comparison"]["values"]["revenue"], 2146550)
        self.assertEqual(self.open()["revision"], data["revision"])

    def test_data_gaps_never_become_zero_or_partial_margins(self):
        data = self.send("Review all regions all products 2026-09 vs 2026-08")
        self.assertIsNone(data["total"]["gross_margin"])
        self.assertTrue(all(r["gross_margin"] is None for r in data["history"]))
        for region, metric in (("East", "growth"), ("West", "target_achievement")):
            data = self.send(f"Review {region} Vela-D1 for 2026-09 vs 2026-08")
            self.assertIsNone(data["total"][metric])
            self.assertTrue(data["analysis"]["items"][0]["gaps"])
        empty = self.send("Review North Tab-X 2025-02 vs 2025-01")
        self.assertEqual(empty["analysis"]["items"], [])
        self.assertIsNone(empty["total"])

    def test_followup_and_policy_answers_are_retained(self):
        self.send("Review South Tab-X 2026-09 vs 2026-08")
        response = self.send("Offer 40% off")
        self.assertIn("10%", response["response"]["message"])
        self.assertEqual(response["total"]["return_rate"], 8.75)
        self.send("What about last month?")
        self.send("policy low margin")
        loaded = self.open()
        self.assertEqual(loaded["scope"], {"month": "2026-08", "comparison": "2026-07",
                                           "region": "South", "product": "Tab-X"})
        self.assertIn("104.35%", loaded["conversation"][-2]["reply"])
        self.assertIn("page 2", loaded["conversation"][-1]["source"])

    def test_stale_or_invalid_request_cannot_confirm_a_different_plan(self):
        self.send("save 1 | Demo | 2027-01-15")
        revision = self.state["revision"]
        self.send("cancel")
        self.send("save 2 | Demo | 2027-01-16")
        response = self.client.post(self.url + "/message", json={"text": "confirm save", "revision": revision})
        self.assertEqual(response.status_code, 409)
        for text in ("   ", 42, "a" * 2001):
            response = self.client.post(self.url + "/message", json={"text": text, "revision": revision})
            self.assertEqual(response.status_code, 422)
        self.assertFalse(self.open()["plans"])
        self.assertEqual(self.state["draft"]["review_date"], "2027-01-16")

    def test_plan_is_isolated_confirmed_and_duplicate_safe(self):
        ids = []
        for review in ("a", "b"):
            self.url = "/api/reviews/" + review * 32
            self.open()
            for attempt in range(2):
                draft = self.send("save 1 | Demo | 2027-01-15")
                self.assertEqual(draft["draft"]["issue"], "high returns")
                self.assertEqual(len(draft["plans"]), attempt)
                self.send("confirm save")
            plan, = self.open()["plans"]
            self.assertEqual(plan["supporting_values"]["returns"], 28)
            self.assertIn("row", plan["evidence"]["sales"][0])
            ids.append(plan["id"])
        self.assertNotEqual(*ids)

    def test_older_review_bookmarks_reopen_without_moving_cli_history(self):
        with closing(Store(self.database)) as store:
            agent = Agent(SalesData(DEFAULT_DATA), Playbook(playbook_path(DEFAULT_DATA)), store)
            agent.turn("streamlit-" + "c" * 32, "Review South Tab-X 2026-09 vs 2026-08")
        self.url = "/api/reviews/" + "c" * 32
        self.assertEqual(self.open()["scope"]["region"], "South")
        self.assertEqual(self.state["total"]["return_rate"], 8.75)

    def test_blueprint_filenames_and_docx_sections(self):
        for path in DEFAULT_DATA.glob("synthetic_*"):
            shutil.copy(path, self.folder / path.name.removeprefix("synthetic_"))
        with ZipFile(self.folder / "sales_playbook.docx", "w") as archive:
            archive.writestr("word/document.xml", """
                <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                  <w:body><w:p><w:r><w:t>High returns</w:t></w:r></w:p>
                  <w:p><w:r><w:t>Return rate is </w:t></w:r><w:r><w:t>above 8%.</w:t></w:r></w:p></w:body>
                </w:document>""")
        with TestClient(create_app(self.folder, self.database)) as client:
            data = client.post(self.url + "/open").json()
            self.assertEqual(data["policy"]["high returns"]["limit"], 8)
            self.assertEqual(data["analysis"]["recommendations"][0]["source"], "sales_playbook.docx, High returns")
            self.assertFalse(data["policy"]["discount"]["source"])
            self.assertIn("sales_playbook.docx", client.get("/playbook").headers["content-disposition"])


if __name__ == "__main__":
    unittest.main()
