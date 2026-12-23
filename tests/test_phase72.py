"""Regression tests for the 0.7.2 diagnostic-only release, synthetic inputs."""
import tempfile,unittest,json,sqlite3,ssl,socket,urllib.error,subprocess,sys
from pathlib import Path
from halal_quant.prospective import (ProspectiveStore,parse_ecb_portal,ECB_LEGACY_URL,ECB_URL,
    TransportFailure,network_code,target,digest,canonical,iso_time,DataError,ROOT)
from halal_quant.calendar_check import check_calendar
from tests.test_prospective import T,NEXT,Fake,clock,portal_csv,quote,bar,xml

class Calendar(unittest.TestCase):
    def test_regular_days(self):
        r=check_calendar(["2026-12-17","2026-12-18","2026-12-21"],T)
        self.assertEqual(r["status"],"SCHEDULE_MATCH")
        self.assertFalse(r["is_qualified"])
    def test_missing(self):
        r=check_calendar(["2026-12-17","2026-12-21"],T)
        self.assertEqual(r["missing_dates"],["2026-12-18"])
    def test_holiday_and_early_close(self):
        r=check_calendar(["2026-12-23","2026-12-24","2026-12-28"],"2026-12-29T07:00:00Z")
        self.assertEqual(r["status"],"SCHEDULE_MATCH")
    def test_unexpected_holiday(self):
        r=check_calendar(["2026-12-24","2026-12-25"],"2026-12-26T07:00:00Z")
        self.assertEqual(r["unexpected_dates"],["2026-12-25"])
    def test_before_floor(self):
        r=check_calendar(["2026-12-18"],"2026-12-22T05:30:00Z")
        self.assertEqual(r["expected_last"],"2026-12-18")
    def test_out_of_coverage(self):
        self.assertEqual(check_calendar(["2024-12-31"],T)["status"],"OUTSIDE_PUBLISHED_COVERAGE")
    def test_2025_national_day_of_mourning(self):
        expected=["2025-01-08","2025-01-10"]
        r=check_calendar(expected,"2025-01-11T07:00:00Z")
        self.assertEqual(r["status"],"SCHEDULE_MATCH");self.assertFalse(r["is_qualified"])
        r=check_calendar(expected+["2025-01-09"],"2025-01-11T07:00:00Z")
        self.assertEqual(r["unexpected_dates"],["2025-01-09"])
    def test_2025_early_close_counts_as_session(self):
        for dates,stamp in [(["2025-07-02","2025-07-03","2025-07-07"],"2025-07-08T07:00:00Z"),
                            (["2025-11-26","2025-11-28","2025-12-01"],"2025-12-02T07:00:00Z"),
                            (["2025-12-23","2025-12-24","2025-12-26"],"2025-12-27T07:00:00Z")]:
            r=check_calendar(dates,stamp)
            self.assertEqual(r["status"],"SCHEDULE_MATCH");self.assertFalse(r["is_qualified"])
            self.assertEqual(check_calendar([dates[0],dates[2]],stamp)["missing_dates"],[dates[1]])
    def test_cross_year_coverage(self):
        r=check_calendar(["2025-12-31","2026-01-02"],"2026-01-03T07:00:00Z")
        self.assertEqual(r["status"],"SCHEDULE_MATCH");self.assertEqual(r["coverage"],"2025-2027")
        self.assertEqual(len(r["source_urls"]),3);self.assertFalse(r["is_qualified"])
    def test_stale(self):
        self.assertEqual(check_calendar(["2026-12-18"],NEXT)["missing_count"],2)
    def test_no_data(self):
        self.assertEqual(check_calendar([],T)["status"],"NO_DATA")

class ECB(unittest.TestCase):
    def test_csv(self):
        self.assertEqual(parse_ecb_portal(portal_csv(),T)["usd_per_eur"],"1.0707")
        self.assertIn("NOT_EXECUTION",parse_ecb_portal(portal_csv(),T)["purpose"])
    def test_wrong_series(self):
        with self.assertRaises(DataError):parse_ecb_portal(portal_csv().replace(b"USD",b"GBP"),T)
    def test_future(self):
        with self.assertRaises(DataError):parse_ecb_portal(portal_csv("2026-12-23"),T)
    def test_duplicate(self):
        with self.assertRaises(DataError):parse_ecb_portal(portal_csv()+portal_csv().splitlines()[1],T)
    def test_invalid_rate(self):
        with self.assertRaises(DataError):parse_ecb_portal(portal_csv(rate="0"),T)
    def test_wrong_format(self):
        with self.assertRaises(DataError):parse_ecb_portal(xml(),T)
    def test_network_codes(self):
        self.assertEqual(network_code(urllib.error.HTTPError(ECB_URL,302,"secret",{},None)),"HTTP_REDIRECT_BLOCKED")
        self.assertEqual(network_code(urllib.error.URLError(ssl.SSLError("secret"))),"TLS_ERROR")
        self.assertEqual(network_code(urllib.error.URLError(socket.gaierror("secret"))),"DNS_ERROR")
        self.assertEqual(network_code(TimeoutError("secret")),"TIMEOUT")

class Compatibility(unittest.TestCase):
    def test_old_db_and_retry_gate(self):
        # Create actual v0.7.1 base using old code, including legacy URL and four price captures.
        old=ROOT.parent/"halal_quant_phase7b"
        # Packaged tests can also build a faithful legacy record without external path.
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"prospective.sqlite";s=ProspectiveStore(p)
            t=iso_time(T);rid=digest(["ECB","GLOBAL",t[:10],t,ECB_LEGACY_URL])
            detail={"reason":"UNAVAILABLE_OR_INVALID_RESPONSE","retry_same_day":False}
            with s.connect() as c:
                c.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?)",(rid,"ECB","GLOBAL",t[:10],t,ECB_LEGACY_URL))
                c.execute("INSERT INTO captures VALUES(?,?,?,?,?,?,?)",(rid,t,"FAILED",None,None,canonical(detail),digest([rid,t,"FAILED",None,detail])))
            for i in ("XNAS:AAPL","XNAS:AMD","XNAS:MSFT","XNAS:NVDA"):
                s.capture("TWELVE",i,Fake(),clock=clock())
            a=s.audit(T)
            self.assertEqual(a["fx_failure_reason"],"UNAVAILABLE_OR_INVALID_RESPONSE")
            self.assertEqual(a["assets"][0]["calendar_check"]["status"],"SCHEDULE_MATCH")
            self.assertEqual(s.capture("ECB","GLOBAL",Fake(),clock=clock())["status"],"ALREADY_ATTEMPTED")
            self.assertEqual(s.capture("ECB","GLOBAL",Fake(),clock=clock(NEXT))["status"],"SUCCESS")
            self.assertEqual(s.audit(NEXT)["qualified_daily_market_rows"],0)
            self.assertEqual(s.audit(NEXT)["eligible_count"],0)
    def test_no_sensitive_error(self):
        class Fail:
            def fetch(self,*_):raise TransportFailure("HTTP_ACCESS_DENIED")
        with tempfile.TemporaryDirectory() as td:
            s=ProspectiveStore(Path(td)/"x.sqlite")
            s.capture("ECB","GLOBAL",Fail(),clock=clock())
            a=s.audit(T)
            self.assertEqual(a["fx_failure_reason"],"HTTP_ACCESS_DENIED")
            self.assertNotIn("body",json.dumps(a))
