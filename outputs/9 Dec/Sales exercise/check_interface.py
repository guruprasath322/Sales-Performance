"""Run 'python check_interface.py' to exercise the form without starting a browser."""
import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest


class InterfaceChecks(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(Path(__file__).with_name("streamlit_app.py")), default_timeout=15).run()
        self.assertFalse(self.app.exception)

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertFalse(self.app.exception)

    def test_blank_and_invalid_inputs(self):
        self.click("Get advice")
        self.assertTrue(any("provide the region" in w.value for w in self.app.warning))
        self.assertFalse(self.app.metric)
        self.click("Load South / Tab-X example")
        self.app.text_input(key="comparison").set_value("2026-09")
        self.click("Get advice")
        self.assertTrue(any("earlier" in w.value for w in self.app.warning))
        self.assertFalse(self.app.metric)

    def test_example_discount_and_previous(self):
        self.click("Load South / Tab-X example")
        self.app.text_input(key="discount").set_value("40")
        self.click("Get advice")
        self.assertEqual([m.value for m in self.app.metric], ["87.27%", "-20.00%", "20.00%", "8.75%"])
        self.assertEqual(len(self.app.subheader), 6)
        self.assertIn("Declined", self.app.info[0].value)
        self.click("Load previous month")
        self.assertEqual(self.app.text_input(key="month").value, "2026-08")
        self.assertEqual(self.app.text_input(key="comparison").value, "2026-07")
        self.assertFalse(self.app.metric)

    def test_no_recommendation_and_no_stale_figures(self):
        self.click("Load South / Tab-X example")
        self.click("Get advice")
        self.app.selectbox(key="product").select("Tovin-D3").run()
        self.assertFalse(self.app.metric)
        self.app.selectbox(key="region").select("West")
        self.click("Get advice")
        self.assertEqual(self.app.metric[2].value, "Unavailable")
        self.assertTrue(any("not enough evidence" in w.value for w in self.app.warning))
        self.assertFalse(self.app.session_state.result["advice"])

    def test_group_and_campaign(self):
        self.click("Load South / Tab-X example")
        self.app.selectbox(key="region").select("all")
        self.app.selectbox(key="channel").select("Online store")
        self.click("Get advice")
        self.assertEqual(len(self.app.table), 2)
        self.assertTrue(self.app.session_state.result["campaigns"])


if __name__ == "__main__":
    unittest.main()
