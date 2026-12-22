import json
import unittest
from copy import deepcopy
from pathlib import Path
from decimal import Decimal as D
from halal_quant.backtest import (annual_diagnostic,return_summary,validate_record,select_evidence,audit_readiness,
                                   protocol,verify_protocol,prefix_invariance,synthetic_metrics)
from halal_quant.data import DataError
ROOT=Path(__file__).resolve().parents[1]
def read(n):return json.loads((ROOT/"examples"/n).read_text())
def record(**kw):
    d={"kind":"CONFORMITY","instrument_id":"XNAS:EXAMPLE","effective_on":"2020-01-01","valid_through":"2020-06-30",
       "released_at":"2020-01-03T08:00:00Z","captured_at":"2026-12-22T10:00:00Z","status":"PASS",
       "methodology":"AAOIFI_REPORTED","availability_basis":"ARCHIVED_PUBLICATION",
       "source_url":"https://example.invalid/report","archive_proof_url":"https://example.invalid/archive",
       "artifact_sha256":"a"*64,"rights_note":"Fictive test only","description":"Fictive test proof"}
    return {**d,**kw}
def choose(rows,session="2020-01-04",at="2020-01-04T08:00:00Z"):
    return select_evidence(rows,"XNAS:EXAMPLE","CONFORMITY",session,at)["status"]
class Annual(unittest.TestCase):
    def setUp(self):
        p=ROOT/"examples"/"phase6_annual_observations.json"
        if not p.is_file():self.skipTest("Séries historiques locales non publiées")
        self.d=json.loads(p.read_text(encoding="utf-8"))
    def test_world_return(self):self.assertAlmostEqual(annual_diagnostic(self.d)["funds"][0]["eur_approx"]["cumulative_pct"],134.7092,4)
    def test_usa_return(self):self.assertAlmostEqual(annual_diagnostic(self.d)["funds"][1]["eur_approx"]["cumulative_pct"],154.1611,4)
    def test_fx_direction(self):
        r=annual_diagnostic(self.d)["funds"][0]["annual_rows"][0]
        self.assertAlmostEqual(r["eur_return_pct_approx"],(1.0742*1.0887/1.0541-1)*100,4)
    def test_no_trades(self):
        r=annual_diagnostic(self.d);self.assertFalse(r["purchase_real"] or r["purchase_simulated"] or r["historical_active_backtest"]);self.assertEqual(r["real_strategy_trade_count"],0)
    def test_missing_year(self):
        self.d["funds"][0]["annual"].pop()
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_duplicate_year(self):
        self.d["funds"][0]["annual"][1]["year"]=2016
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_wrong_fund(self):
        self.d["funds"][0]["isin"]="wrong"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_no_eligibility_assumption(self):
        self.d["funds"][0]["historical_sharia_status"]="PASS"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_wrong_currency(self):
        self.d["funds"][0]["currency"]="EUR"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_nav_not_spot(self):
        self.d["funds"][0]["basis"]="OPEN"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_source_domain(self):
        self.d["funds"][0]["source_url"]="https://scam.invalid"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_incomplete_fx(self):
        self.d["fx"].pop()
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_duplicate_fx(self):
        self.d["fx"][1]=self.d["fx"][0]
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_fx_wrong_unit(self):
        self.d["fx"][0]["unit"]="EUR_PER_USD"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_fx_zero(self):
        self.d["fx"][0]["rate"]="0"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_abnormal_return(self):
        self.d["funds"][0]["annual"][0]["fund_return_pct"]="-100"
        with self.assertRaises(DataError):annual_diagnostic(self.d)
    def test_drawdown_from_peak(self):
        r=return_summary([D(".25"),D("-.2"),D("-.1"),D(".3")]);self.assertEqual(r["max_drawdown_observed_pct"],28)
    def test_compounding(self):self.assertAlmostEqual(return_summary([D(".20"),D("-.20")])["cumulative_pct"],-4)
    def test_zero_return(self):self.assertEqual(return_summary([D(0)]*10)["cagr_pct"],0)
    def test_caps_monotone_on_uniform_gain(self):
        self.assertLess(return_summary([D(".05")]*10)["cumulative_pct"],return_summary([D(".095")]*10)["cumulative_pct"])
    def test_saved_annual(self):self.assertEqual(annual_diagnostic(self.d),read("phase6_annual_diagnostic.json"))
class PIT(unittest.TestCase):
    def test_archived(self):self.assertEqual(choose([record()]),"PASS")
    def test_future_publication(self):self.assertEqual(choose([record(released_at="2020-01-05T05:00:00Z")]),"MISSING")
    def test_later_intraday(self):self.assertEqual(choose([record(released_at="2020-01-04T08:01:00Z")]),"MISSING")
    def test_naive_capture_cannot_backdate(self):
        self.assertEqual(choose([record(availability_basis="CAPTURE_ONLY",archive_proof_url=None)]),"MISSING")
    def test_expired(self):self.assertEqual(choose([record(valid_through="2020-01-03")]),"STALE")
    def test_future_cutoff_not_allowed(self):
        with self.assertRaises(DataError):choose([record()],at="2020-01-06T08:00:00Z")
    def test_later_session_not_allowed(self):
        with self.assertRaises(DataError):choose([record()],session="2020-01-06")
    def test_future_effective(self):self.assertEqual(choose([record(effective_on="2020-01-06")]),"MISSING")
    def test_later_revision_no_resurrection(self):
        self.assertEqual(choose([record(),record(effective_on="2020-01-02",valid_through="2020-01-03")]),"STALE")
    def test_block_overrides(self):
        self.assertEqual(choose([record(),record(effective_on="2020-01-02",status="BLOCK")]),"BLOCK")
    def test_conflict(self):self.assertEqual(choose([record(),record(status="BLOCK")]),"CONFLICT")
    def test_duplicate_identical(self):self.assertEqual(choose([record(),record()]),"PASS")
    def test_unknown(self):self.assertEqual(choose([record(status="UNKNOWN")]),"UNKNOWN")
    def test_wrong_method(self):
        with self.assertRaises(DataError):validate_record(record(methodology="OTHER"))
    def test_hash_missing(self):
        with self.assertRaises(DataError):validate_record(record(artifact_sha256="fake"))
    def test_archive_missing(self):
        with self.assertRaises(DataError):validate_record(record(archive_proof_url=None))
    def test_rights_missing(self):
        with self.assertRaises(DataError):validate_record(record(rights_note=""))
    def test_time_naive(self):
        with self.assertRaises(DataError):validate_record(record(released_at="2020-01-03T08:00:00"))
    def test_release_after_capture(self):
        with self.assertRaises(DataError):validate_record(record(released_at="2027-01-01T12:00:00Z"))
    def test_inverted_validity(self):
        with self.assertRaises(DataError):validate_record(record(valid_through="2019-12-31"))
    def test_global_required(self):
        with self.assertRaises(DataError):validate_record(record(kind="DAILY_FX"))
    def test_no_present_for_conformity(self):
        with self.assertRaises(DataError):validate_record(record(status="PRESENT"))
class Protocol(unittest.TestCase):
    def test_frozen_hash(self):self.assertTrue(verify_protocol(read("phase6_protocol.json"),ROOT))
    def test_tampering(self):
        p=protocol(ROOT);p["planned_monthly_deposit_eur"]=500
        with self.assertRaises(DataError):verify_protocol(p,ROOT)
    def test_no_holdout_claim(self):self.assertFalse(protocol(ROOT)["historical_test_independent_holdout"])
    @unittest.skipUnless((ROOT/"examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_real_gate(self):
        a=audit_readiness(ROOT/"examples"/"phase3_pilot.sqlite","2026-12-22T12:56:00Z")
        self.assertEqual(a["real_backtest_status"],"BLOCKED_NOT_QUALIFIED");self.assertFalse(a["purchase_real"])
        self.assertEqual(len(a["instruments"]),7);self.assertEqual(a["qualified_daily_market_rows"],0)
        self.assertTrue(all(not i["real_backtest_authorized"] for i in a["instruments"]))
    @unittest.skipUnless((ROOT/"examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_claimed_record_cannot_unlock(self):
        a=audit_readiness(ROOT/"examples"/"phase3_pilot.sqlite","2026-12-22T12:56:00Z",[record(instrument_id="XNAS:AAPL",valid_through="2026-12-31")])
        self.assertEqual(a["real_backtest_status"],"BLOCKED_NOT_QUALIFIED")
    @unittest.skipUnless((ROOT/"examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_invalid_empty_mapping(self):
        with self.assertRaises(DataError):audit_readiness(ROOT/"examples"/"phase3_pilot.sqlite","2026-12-22T12:56:00Z",{})
    def test_synthetic_audit(self):
        r=read("phase6_synthetic_audit.json");self.assertFalse(r["market_test"])
        self.assertTrue(all(x["passed"] for x in r["prefix_checks"].values()))
        self.assertEqual(synthetic_metrics(read("phase5_base_results.json")),r["metrics"]["base"])
    def test_prefix_reject_nonfixture(self):
        s=read("phase5_base_scenario.json");s["mode"]="RESEARCH"
        with self.assertRaises(DataError):prefix_invariance(s,read("phase5_base_results.json"),40)
    def test_prefix_reject_changed_input(self):
        s=read("phase5_base_scenario.json");s["label"]="tamper"
        with self.assertRaises(DataError):prefix_invariance(s,read("phase5_base_results.json"),40)
    def test_synthetic_metrics_no_research(self):
        with self.assertRaises(DataError):synthetic_metrics({"mode":"RESEARCH"})
