"""Pricing Shift (Signal 10) and METHODOLOGY/index agreement tests. No network."""

import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "normalizers"))

import composite_index as ci  # noqa: E402
from collectors import pricing_shift as ps  # noqa: E402


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def filing(cik, filed, label, segment="services"):
    return {"cik": cik, "filed": filed, "label": label, "segment": segment, "passages": []}


class TestSearchFailsClosed(unittest.TestCase):
    def test_incomplete_result_set_raises(self):
        pages = iter([{"hits": {"total": {"value": 3}, "hits": [{"_id": "a"}, {"_id": "b"}]}},
                      {"hits": {"total": {"value": 3}, "hits": []}}])
        with self.assertRaises(ps.CollectionError):
            ps.search("x", "2022-01-01", "2022-12-31", get=lambda *a, **k: FakeResponse(next(pages)))

    def test_error_body_raises_instead_of_reading_as_zero(self):
        for body in ({}, {"message": "busy"}, {"hits": {}}, []):
            with self.assertRaises(ps.CollectionError):
                ps.search("x", "2022-01-01", "2022-12-31", get=lambda *a, **k: FakeResponse(body))

    def test_pages_are_followed(self):
        pages = iter([{"hits": {"total": {"value": 2}, "hits": [{"_id": "a"}]}},
                      {"hits": {"total": {"value": 2}, "hits": [{"_id": "b"}]}}])
        got = ps.search("x", "2022-01-01", "2022-12-31", get=lambda *a, **k: FakeResponse(next(pages)))
        self.assertEqual([h["_id"] for h in got], ["a", "b"])

    def test_failed_run_leaves_previous_file_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "pricing_shift.json")
            with open(path, "w") as f:
                f.write("previous")
            with mock.patch.object(ps, "OUTPUT_PATH", path), \
                    mock.patch.object(ps, "collect", side_effect=ps.CollectionError("down")), \
                    mock.patch.object(sys, "argv", ["pricing_shift.py"]), \
                    self.assertRaises(SystemExit) as caught:
                ps.main()
            self.assertEqual(caught.exception.code, 1)
            with open(path) as f:
                self.assertEqual(f.read(), "previous")


class TestPassages(unittest.TestCase):
    def test_passage_found_through_markup_and_dash_variants(self):
        text = ps.to_text("<p>We grew.</p> <p>We offer outcome\u2011<b>based pricing</b> today.</p> <p>Next.</p>")
        self.assertEqual(list(ps.extract_passages("12", text).values()),
                         ["We offer outcome- based pricing today."])

    def test_page_furniture_and_case_do_not_change_the_id(self):
        a = ps.to_text("We offer outcome-based 43 Table of Contents pricing today.")
        b = ps.to_text("We offer Outcome-Based pricing today.")
        self.assertEqual(ps.passage_id("12", a), ps.passage_id("0000000012", b))

    def test_health_codes_excluded_but_services_and_insurers_kept(self):
        for sic in ("2834", "3844", "5122", "8090"):
            self.assertTrue(ps.HEALTH_SIC.match(sic), sic)
        for sic in ("7371", "7389", "8742", "8721", "6411", ""):
            self.assertFalse(ps.HEALTH_SIC.match(sic), sic)


class TestAggregation(unittest.TestCase):
    def test_unreviewed_is_never_adopted(self):
        self.assertEqual(ps.strongest({"unreviewed", "noise"}), "unreviewed")
        row = ps.aggregate([filing("1", "2026-01-05", "unreviewed")], date(2026, 3, 31))[-1]
        self.assertEqual((row["adopted"], row["unreviewed"]), (0, 1))

    def test_filer_counts_once_under_strongest_label(self):
        row = ps.aggregate([filing("1", "2026-01-05", "risk"), filing("1", "2026-02-05", "adopted")],
                           date(2026, 3, 31))[-1]
        self.assertEqual((row["adopted"], row["risk"], row["partial"]), (1, 0, False))

    def test_annual_filer_stays_in_window_for_exactly_a_year(self):
        series = {r["quarter"]: r["adopted"]
                  for r in ps.aggregate([filing("1", "2025-03-31", "adopted")], date(2026, 6, 30))}
        self.assertEqual([series[q] for q in ("2024-Q4", "2025-Q1", "2025-Q4", "2026-Q1")], [0, 1, 1, 0])

    def test_current_quarter_is_marked_partial(self):
        row = ps.aggregate([], date(2026, 5, 2))[-1]
        self.assertEqual((row["quarter"], row["partial"], row["window_end"]), ("2026-Q2", True, "2026-05-02"))


class TestPublishedData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "data", "pricing", "processed", "pricing_shift.json"), encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_every_label_traces_to_the_ledger(self):
        ledger = ps.load_labels(os.path.join(ROOT, "data", "pricing", "labels.json"))
        for f in self.data["filings"]:
            for p in f["passages"]:
                expected = ledger["passages"].get(p["id"], {}).get("label", "unreviewed")
                self.assertEqual(p["label"], expected, p["id"])
            if f["label"] == "adopted":
                self.assertIn("adopted", {p["label"] for p in f["passages"]})

    def test_series_recomputes_from_filings(self):
        as_of = date.fromisoformat(self.data["metadata"]["last_updated"])
        self.assertEqual(ps.aggregate(self.data["filings"], as_of), self.data["quarterly"])

    def test_signal_is_not_scored(self):
        self.assertFalse(self.data["metadata"]["scored"])
        self.assertFalse(self.data["metadata"]["mock"])
        for table in (ci.WEIGHTS, ci.ANCHORS, ci.SIGNAL_FILES):
            self.assertFalse([k for k in table if "pric" in k])


class TestMethodologyMatchesCode(unittest.TestCase):
    """METHODOLOGY listed retired weights for five months. These keep it honest."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "METHODOLOGY.md"), encoding="utf-8") as f:
            cls.section = f.read().split("## Composite Displacement Index\n", 1)[1]

    def test_weights(self):
        rows = re.findall(r"^\| [^|]+ \| `(\w+)` \| ([\d.]+) \|", self.section, re.M)
        self.assertEqual({k: float(v) for k, v in rows}, ci.WEIGHTS)

    def test_anchors(self):
        rows = re.findall(r"^\| `(\w+)` \| [^|]+ \| (-?[\d.]+) \| (-?[\d.]+) \|", self.section, re.M)
        self.assertEqual({k: (float(a), float(b)) for k, a, b in rows},
                         {k: (a["zero"], a["hundred"]) for k, a in ci.ANCHORS.items()})


if __name__ == "__main__":
    unittest.main()
