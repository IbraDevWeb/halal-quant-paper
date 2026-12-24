import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from halal_quant.etf_history import DB, TARGETS, archive, window
from halal_quant.etf_history_audit import audit, expected_dates

TODAY = date(2026,12,24)
NOW = datetime(2026,12,24,12,tzinfo=timezone.utc)
ISIN = next(iter(TARGETS))


def fixture(dates):
    return json.dumps([{"date":d,"open":11.1,"high":12.2,"low":9.9,"close":10.2,
                        "adjusted_close":9.9,"volume":100} for d in sorted(dates)]).encode()


def dates(i, day=TODAY):
    return expected_dates(TARGETS[i][1], *window(day))


class ETFCalendarAudit(unittest.TestCase):
    def test_exact_published_counts_and_half_days(self):
        for i,n in zip(TARGETS,(253,253,255)):
            self.assertEqual(len(dates(i)),n)
        for venue in ("LSE","PA"):
            x=expected_dates(venue,date(2025,12,24),date(2025,12,31))
            self.assertIn("2025-12-24",x)
            self.assertIn("2025-12-31",x)
            self.assertNotIn("2025-12-26",x)
        self.assertNotIn("2025-12-24", dates(ISIN))
        self.assertNotIn("2025-12-31", dates(ISIN))
        self.assertIn("2026-05-04",expected_dates("PA",date(2026,5,4),date(2026,5,4)))
        self.assertEqual(expected_dates("LSE",date(2026,5,4),date(2026,5,4)),set())

    def test_holiday_december_2026_differentiation(self):
        start,end=date(2026,12,24),date(2026,12,31)
        self.assertEqual(len(expected_dates("XETRA",start,end)),3)
        self.assertEqual(len(expected_dates("LSE",start,end)),4)
        self.assertEqual(len(expected_dates("PA",start,end)),5)
        self.assertIsNone(expected_dates("XETRA",date(2026,12,31),date(2027,1,1)))

    def test_full_snapshot_match_and_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            for i in TARGETS:archive(p,i,fixture(dates(i)),TODAY,NOW)
            before=p.read_bytes()
            with patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
                reports=audit(p,as_of=NOW)
            self.assertEqual(before,p.read_bytes())
            self.assertEqual(len(reports),3)
            for report,n in zip(reports,(253,253,255)):
                self.assertEqual((report["integrity"],report["calendar"]),("COHERENT","CONCORDANT"))
                self.assertEqual((report["received"],report["expected"],report["missing"],report["unexpected"]),(n,n,0,0))
                self.assertEqual(report["freshness"],"DERNIERE_SEANCE_ATTENDUE_PRESENTE")
                self.assertFalse(report["qualified"])
                self.assertNotIn("adjusted_close",str(report))

    def test_equal_counts_but_wrong_dates(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            wrong=(dates(ISIN)-{"2026-12-23"})|{"2025-12-24"}
            archive(p,ISIN,fixture(wrong),TODAY,NOW)
            r=audit(p,as_of=NOW)[0]
            self.assertEqual((r["row_threshold"],r["calendar"],r["missing"],r["unexpected"]),("ATTEINT","ECART",1,1))
            self.assertEqual(r["freshness"],"DERNIERE_SEANCE_ATTENDUE_ABSENTE")

    def test_missing_first_date_not_hidden(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            real=dates(ISIN)
            archive(p,ISIN,fixture(real-{min(real)}),TODAY,NOW)
            r=audit(p,as_of=NOW)[0]
            self.assertEqual((r["calendar"],r["missing"],r["row_threshold"]),("ECART",1,"INSUFFISANT"))

    def test_future_and_outdated(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            archive(p,ISIN,fixture(dates(ISIN)),TODAY,NOW)
            self.assertEqual(audit(p,as_of=NOW-timedelta(seconds=1))[0]["integrity"],"INVALIDE")
            r=audit(p,as_of=NOW+timedelta(days=5))[0]
            self.assertEqual(r["calendar"],"CONCORDANT")
            self.assertEqual(r["freshness"],"DERNIERE_SEANCE_ATTENDUE_ABSENTE")
            r=audit(p,as_of=NOW+timedelta(days=30))[0]
            self.assertEqual(r["freshness"],"NON_ETABLIE")

    def test_integrity_latest_no_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            old=TODAY-timedelta(days=1)
            archive(p,ISIN,fixture(dates(ISIN,old)),old,NOW-timedelta(days=1))
            archive(p,ISIN,fixture(dates(ISIN)),TODAY,NOW)
            with closing(sqlite3.connect(p)) as c,c:
                c.execute("UPDATE snapshots SET body_sha256='wrong' WHERE utc_day=?",(TODAY.isoformat(),))
            self.assertEqual(audit(p,as_of=NOW)[0]["integrity"],"INVALIDE")

    def test_inconsistent_metadata_rejected(self):
        for col,val in [("symbol","wrong"),("currency","GBP"),("requested_from","2025-12-25"),
                        ("captured_at","2026-12-24T11:00:00"),("utc_day","2026-12-25")]:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/DB
                archive(p,ISIN,fixture(dates(ISIN)),TODAY,NOW)
                with closing(sqlite3.connect(p)) as c,c:
                    c.execute(f"UPDATE snapshots SET {col}=?",(val,))
                self.assertEqual(audit(p,as_of=NOW)[0]["integrity"],"INVALIDE")

    def test_absence_without_creation_and_corrupt_db(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            self.assertEqual({r["integrity"] for r in audit(p,as_of=NOW)},{"ABSENT"})
            self.assertFalse(p.exists())
            with closing(sqlite3.connect(p)) as c,c:
                c.execute("CREATE TABLE batches(utc_day TEXT)")
            self.assertEqual({r["integrity"] for r in audit(p,as_of=NOW)},{"ABSENT"})
            p.write_bytes(b"not sqlite")
            self.assertEqual({r["integrity"] for r in audit(p,as_of=NOW)},{"BASE_ILLISIBLE"})

    def test_outside_coverage_no_guessing(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            day=date(2027,1,2)
            archive(p,ISIN,fixture(["2026-12-31"]),day,NOW+timedelta(days=9))
            r=audit(p,as_of=NOW+timedelta(days=9))[0]
            self.assertEqual(r["integrity"],"COHERENT")
            self.assertEqual(r["calendar"],"HORS_CALENDRIER_DOCUMENTE")
            self.assertFalse(r["qualified"])
