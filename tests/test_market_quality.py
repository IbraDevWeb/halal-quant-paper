import unittest
from halal_quant.market_quality import price_quality,fx_quality,WARMUP

T="2026-12-22T08:00:00Z"
def asset(n=99,last="2026-12-21"):
    return {"raw_price_status":"SUCCESS","raw_price_rows":n,"raw_price_last":last,
            "calendar_check":{"status":"SCHEDULE_MATCH","expected_last":"2026-12-21"}}

class Quality(unittest.TestCase):
    def test_short_history(self):
        for rows,missing in ((99,154),(100,153),(253,0)):
            r=price_quality(asset(rows),T)
            self.assertEqual(r["additional_sessions_minimum"],missing)
            self.assertFalse(r["qualified"])
            self.assertEqual(r["history_length_met"],rows>=WARMUP)
            self.assertTrue(r["published_schedule_match"])
    def test_gap_and_stale(self):
        r=price_quality(asset(last="2026-12-15"),T)
        self.assertFalse(r["recent_observation"])
        self.assertFalse(r["published_schedule_match"])
    def test_missing_and_invalid(self):
        self.assertEqual(price_quality({},T)["raw_history_rows"],0)
        self.assertEqual(price_quality(asset(-1),T)["raw_history_rows"],0)
        self.assertFalse(price_quality(asset(last="2026-12-23"),T)["recent_observation"])
    def test_reference_not_execution(self):
        for d,status in (("2026-12-21","RECENT_REFERENCE"),("2026-12-15","STALE_REFERENCE"),("2026-12-23","INVALID_REFERENCE_DATE")):
            r=fx_quality("SUCCESS",{"date":d},T)
            self.assertEqual(r["status"],status)
            self.assertFalse(r["qualified"])
        self.assertEqual(fx_quality("FAILED",None,T)["status"],"NO_REFERENCE")
