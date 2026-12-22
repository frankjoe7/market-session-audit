import csv
import tempfile
import unittest
from pathlib import Path
from market_session_audit.cli import audit, main, BAR_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
CAL = ROOT / "examples/calendar.csv"
BARS = ROOT / "examples/bars.csv"
DEC = ROOT / "examples/decisions.csv"

class AuditTests(unittest.TestCase):
    def codes(self, report):
        return {i["code"] for i in report["issues"]}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "bars.csv"
        with BARS.open() as f:
            self.data = list(csv.DictReader(f))

    def write(self):
        with self.path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=BAR_COLUMNS)
            w.writeheader()
            w.writerows(self.data)
        return self.path

    def test_clean(self):
        self.assertEqual(audit(BARS,CAL)["errors"], 0)

    def test_lookahead(self):
        r = audit(BARS,CAL,DEC)
        self.assertEqual(r["errors"], 1)
        self.assertIn("LOOKAHEAD", self.codes(r))

    def test_missing_duplicate(self):
        self.data.pop(1)
        self.data.append(self.data[0].copy())
        self.assertTrue({"MISSING_BAR","DUPLICATE_BAR"} <= self.codes(audit(self.write(),CAL)))

    def test_invalid_values(self):
        self.data[0]["close"] = "NaN"
        self.data[1]["high"] = "1"
        self.data[2]["volume"] = "-1"
        self.assertTrue({"INVALID_NUMERIC","OHLC_INCONSISTENT","INVALID_RANGE"} <= self.codes(audit(self.write(),CAL)))

    def test_units(self):
        self.data[0]["volume_unit"]="lots"
        self.assertTrue({"MIXED_VOLUME_UNITS","VOLUME_UNIT_MISMATCH"} <= self.codes(audit(self.write(),CAL,expected_units={"XSHG":"shares"})))

    def test_closed_and_calendar_unknown(self):
        self.data[2]["date"]="2026-12-25"
        self.data[0]["date"]="2026-12-23"
        self.assertTrue({"BAR_ON_CLOSED_SESSION","CALENDAR_UNKNOWN"} <= self.codes(audit(self.write(),CAL)))

    def test_preclose_and_invalid_clock(self):
        self.data[0]["available_at"]="2026-12-24T11:30:00+08:00"
        self.data[1]["available_at"]="2026-12-25T15:00:00"
        self.assertTrue({"PRE_CLOSE_DAILY_BAR","INVALID_AVAILABLE_AT"} <= self.codes(audit(self.write(),CAL)))

    def test_explicit_missing_symbol(self):
        self.assertIn("MISSING_BAR", self.codes(audit(BARS,CAL,universe={("XHKG","ABSENT")})))

    def test_output_input_guard(self):
        self.assertEqual(main([str(BARS),"--calendar",str(CAL),"--output",str(BARS)]),2)

    def test_bad_calendar(self):
        with open(CAL) as f:
            contents=f.read()
        p=Path(self.temp.name)/"cal.csv"
        p.write_text(contents+contents.splitlines()[1]+"\n")
        with self.assertRaises(ValueError):
            audit(BARS,p)
