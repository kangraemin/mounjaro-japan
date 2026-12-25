import datetime as dt, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import clinic_prices as cp


class Prices(unittest.TestCase):
    def clinic(self):
        return {"id": "x", "scrape": {"url": "u", "unit": "4pens", "pattern": {"2.5": r"2\.5mg (\d+)"}},
                "pricing": {"2.5": {"yen": 100, "readAt": "2026-12-01"}}}

    def run_with(self, text, **sc):
        c = self.clinic()
        c["scrape"].update(sc)
        cp.get_text = lambda *a: text
        cp.update_clinic(c, "2026-12-25T03:30:00+09:00")
        return c["pricing"]["2.5"]

    def test_read_sets_date(self):
        self.assertEqual(self.run_with("2.5mg 120")["readAt"], "2026-12-25")

    def test_failure_keeps_old_date(self):
        p = self.run_with("nothing")
        self.assertEqual((p["readAt"], p["stale"]), ("2026-12-01", True))

    def test_hold_notice(self):
        self.assertTrue(self.run_with("notice 2.5mg 120", holdIf="notice")["stale"])

    def test_fresh(self):
        today = dt.date(2026, 12, 25)
        self.assertTrue(cp.fresh({"readAt": "2026-12-18"}, today))
        self.assertFalse(cp.fresh({"readAt": "2026-12-17"}, today))
        self.assertFalse(cp.fresh({}, today))


if __name__ == "__main__":
    unittest.main()
