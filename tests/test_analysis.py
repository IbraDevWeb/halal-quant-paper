import copy,json,tempfile,unittest,sqlite3
from pathlib import Path
from math import sqrt
from statistics import stdev
from examples.phase4_seed import bundle,ASOF,market
from halal_quant.analysis import (ANCHORS,STOCK_WEIGHTS,ETF_WEIGHTS,annual_metrics,market_metrics,etf_metrics,
    analyze_fixture,analyze_bundle,factor_score,max_dd,horizon_scores,read_only_db,real_audit,safe_ratio)
from halal_quant.data import DataError
class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.b=bundle();self.a=self.b["instruments"][0];self.f=self.b["instruments"][4]
    def score(self,d=None,a=ASOF):
        return analyze_fixture(d or self.a,a)
    def test_long_weights(self):
        for p in (STOCK_WEIGHTS,ETF_WEIGHTS):
            for w in p.values():self.assertEqual(sum(w.values()),100)
    def test_anchors_exact(self):
        for k,(bad,good) in ANCHORS.items():
            with self.subTest(k=k):
                self.assertEqual(factor_score(k,bad),0)
                self.assertEqual(factor_score(k,good),100)
                self.assertAlmostEqual(factor_score(k,(bad+good)/2),50)
    def test_clip(self):
        self.assertEqual(factor_score("earnings_yield",-.5),0)
        self.assertEqual(factor_score("expense_ratio",0),100)
    def test_absence_not_zero(self):
        self.assertIsNone(factor_score("earnings_yield",None))
        self.assertEqual(factor_score("earnings_yield",0),0)
    def test_ratio_missing_denominator(self):
        for den in (None,0,-1):self.assertIsNone(safe_ratio(10,den))
    def test_numeric_margin(self):
        self.assertAlmostEqual(self.score()["metrics"]["operating_margin"]["value"],.25)
    def test_numeric_growth(self):
        self.assertAlmostEqual(self.score()["metrics"]["revenue_growth"]["value"],.2)
    def test_numeric_earnings_yield(self):
        self.assertAlmostEqual(self.score()["metrics"]["earnings_yield"]["value"],.088)
    def test_numeric_pe(self):
        self.assertAlmostEqual(self.score()["metrics"]["pe"]["value"],250/22)
    def test_book_to_market(self):
        self.assertAlmostEqual(self.score()["metrics"]["book_to_market"]["value"],.44)
    def test_roa(self):
        self.assertAlmostEqual(self.score()["metrics"]["return_on_assets"]["value"],22/150)
    def test_liabilities(self):
        self.assertAlmostEqual(self.score()["metrics"]["liabilities_to_assets"]["value"],40/150)
    def test_loss_pe_undefined(self):
        self.a["annual"]["net_income_common"]="-1000"
        r=self.score();self.assertIsNone(r["metrics"]["pe"]["value"])
        self.assertLess(r["metrics"]["earnings_yield"]["value"],0)
        self.assertEqual(r["metrics"]["earnings_yield"]["factor_score"],0)
    def test_zero_prior_revenue(self):
        self.a["annual"]["prior_revenue"]="0";r=self.score()
        self.assertIsNone(r["metrics"]["revenue_growth"]["value"])
        self.assertIsNone(r["horizons"]["long"]["score"])
    def test_missing_growth_no_renormalization(self):
        self.a["annual"]["prior_revenue"]=None;r=self.score()
        self.assertEqual(r["horizons"]["long"]["coverage_pct"],85)
        self.assertIn("growth",r["horizons"]["long"]["missing_groups"])
    def test_future_annual(self):
        self.a["annual"]["known_at"]="2026-12-22T00:00:00Z";r=self.score()
        self.assertIn("annual_not_known",r["issues"])
        self.assertIsNone(r["metrics"]["operating_margin"]["value"])
    def test_future_filing(self):
        self.a["annual"]["filed_on"]="2026-12-22"
        with self.assertRaises(DataError):self.score()
    def test_misaligned_cap(self):
        self.a["annual"]["market_cap"]["session"]="2026-12-17";r=self.score()
        self.assertIn("market_cap_not_aligned",r["issues"]);self.assertIsNone(r["metrics"]["earnings_yield"]["value"])
    def test_future_cap(self):
        self.a["annual"]["market_cap"]["known_at"]="2026-12-22T06:00:00Z"
        self.assertIsNone(self.score()["metrics"]["earnings_yield"]["value"])
    def test_bad_annual_duration(self):
        self.a["annual"]["period_start"]="2026-01-01"
        with self.assertRaises(DataError):self.score()
    def test_nonconsecutive_annuals(self):
        self.a["annual"]["prior_start"]="2023-07-01";self.a["annual"]["prior_end"]="2024-06-30"
        with self.assertRaises(DataError):self.score()
    def test_stale_annual(self):
        self.a["annual"].update(period_start="2023-07-01",period_end="2024-06-30",prior_start="2022-07-01",prior_end="2023-06-30",filed_on="2024-08-03",known_at="2024-08-04T06:00:00Z")
        self.assertIn("annual_stale",self.score()["issues"])
    def test_zero_assets_rejected(self):
        self.a["annual"]["assets"]="0"
        with self.assertRaises(DataError):self.score()
    def test_wrong_accounts_currency(self):
        self.a["annual"]["currency"]="EUR"
        with self.assertRaises(DataError):self.score()
    def test_wrong_market_currency(self):
        self.a["market"]["currency"]="EUR"
        with self.assertRaises(DataError):self.score()
    def test_wrong_cap_currency(self):
        self.a["annual"]["market_cap"]["currency"]="EUR"
        with self.assertRaises(DataError):self.score()
    def test_wrong_basis(self):
        self.a["market"]["return_basis"]="RAW_CLOSE";r=self.score()
        self.assertIn("unqualified_price_basis",r["issues"]);self.assertIsNone(r["horizons"]["short"]["score"])
    def test_momentum_formula(self):
        z=[float(x["total_return_index"]) for x in self.a["market"]["bars"]]
        r=self.score()["metrics"]
        for k,n in (("momentum_short",21),("momentum_medium",63)):
            self.assertAlmostEqual(r[k]["value"],z[-1]/z[-1-n]-1,places=9)
        self.assertAlmostEqual(r["momentum_long"]["value"],z[-22]/z[-253]-1,places=9)
    def test_volatility_formula(self):
        z=[float(x["total_return_index"]) for x in self.a["market"]["bars"]]
        r=[z[i]/z[i-1]-1 for i in range(len(z)-63,len(z))]
        self.assertAlmostEqual(self.score()["metrics"]["volatility_63"]["value"],sqrt(252)*stdev(r),places=9)
    def test_drawdown(self):
        self.assertAlmostEqual(max_dd([100,120,90,110,80,150]),1-80/120)
        self.assertEqual(max_dd([1,2,3]),0)
    def test_dollar_volume(self):
        expected=sum(float(x["close"])*float(x["volume"]) for x in self.a["market"]["bars"][-20:])/20
        self.assertAlmostEqual(self.score()["metrics"]["average_dollar_volume_20"]["value"],expected,places=6)
    def test_split_adjusted_signal(self):
        # A hypothetical 2-for-1 split in raw price must not halve total-return momentum.
        before=self.score()["metrics"]["momentum_short"]["value"]
        x=self.a["market"]["bars"][-1];x["close"]=str(float(x["close"])/2)
        self.assertEqual(self.score()["metrics"]["momentum_short"]["value"],before)
    def test_short_history(self):
        self.a["market"]=market(.001,.01,0,100,63);r=self.score()
        self.assertIn("short_history",r["issues"])
        self.assertIsNone(r["metrics"]["momentum_medium"]["value"])
        self.assertIsNone(r["metrics"]["momentum_long"]["value"])
    def test_duplicate_bar(self):
        self.a["market"]["bars"].append(copy.deepcopy(self.a["market"]["bars"][-1]))
        with self.assertRaises(DataError):self.score()
    def test_duplicate_session(self):
        self.a["market"]["sessions"].append(self.a["market"]["sessions"][-1])
        with self.assertRaises(DataError):self.score()
    def test_missing_session(self):
        self.a["market"]["bars"].pop(100);r=self.score()
        self.assertIn("missing_expected_sessions",r["issues"]);self.assertIsNone(r["metrics"]["momentum_short"]["value"])
    def test_unlisted_session(self):
        self.a["market"]["bars"][0]["session"]="1900-01-01"
        with self.assertRaises(DataError):self.score()
    def test_same_day_price(self):
        b=self.a["market"]["bars"][-1];b["known_at"]=b["session"]+"T22:00:00Z"
        with self.assertRaises(DataError):self.score()
    def test_future_observation_not_used(self):
        r=self.score()
        self.a["market"]["sessions"].append("2026-12-22")
        self.a["market"]["bars"].append({"session":"2026-12-22","known_at":"2026-12-23T06:00:00Z","close":"10000","total_return_index":"90000","volume":"10000000"})
        x=self.score();self.assertEqual(r["metrics"],x["metrics"]);self.assertEqual(r["horizons"],x["horizons"])
    def test_late_capture_not_known(self):
        self.a["market"]["bars"][-1]["known_at"]="2026-12-22T00:00:00Z"
        self.assertIn("missing_expected_sessions",self.score()["issues"])
    def test_stale_market(self):
        self.assertIn("stale_market",self.score(a="2027-01-02T00:00:00Z")["issues"])
    def test_negative_volume(self):
        self.a["market"]["bars"][-1]["volume"]="-1"
        with self.assertRaises(DataError):self.score()
    def test_invalid_decimal(self):
        self.a["market"]["bars"][-1]["close"]="NaN"
        with self.assertRaises(DataError):self.score()
    def test_fund_formula(self):
        m=self.score(self.f)["metrics"];self.assertAlmostEqual(m["tracking_difference"]["value"],-.003);self.assertAlmostEqual(m["abs_tracking_difference"]["value"],.003)
    def test_fund_no_company_ratios(self):
        self.assertNotIn("pe",self.score(self.f)["metrics"])
    def test_missing_tracking(self):
        self.f["fund"]["tracking_basis"]="PRICE_ONLY";r=self.score(self.f)
        self.assertIn("tracking_basis_unverified",r["issues"]);self.assertIsNone(r["horizons"]["long"]["score"])
    def test_out_of_range_concentration(self):
        self.f["fund"]["top10_weight"]="1.01"
        with self.assertRaises(DataError):self.score(self.f)
    def test_fund_stale(self):
        self.f["fund"]["period_end"]="2026-01-01";r=self.score(self.f)
        self.assertIn("fund_stale",r["issues"])
    def test_fund_future(self):
        self.f["fund"]["known_at"]="2026-12-22T06:00:00Z"
        self.assertIn("fund_not_known",self.score(self.f)["issues"])
    def test_etf_company_mixing(self):
        self.f["annual"]=self.a["annual"]
        with self.assertRaises(DataError):self.score(self.f)
    def test_score_bounds(self):
        for r in analyze_bundle(self.b,ASOF)["instruments"]:
            for h in r["horizons"].values():
                if h["score"] is not None:self.assertTrue(0<=h["score"]<=100)
    def test_manual_weighted_result(self):
        r=self.score();expected=sum(r["group_scores"][k]*w for k,w in STOCK_WEIGHTS["long"].items())/100
        self.assertLess(abs(r["horizons"]["long"]["score"]-expected),.011)
    def test_ranking_diff_horizons(self):
        a=analyze_bundle(self.b,ASOF)["fixture_rankings"]
        self.assertEqual(a["STOCK:long"][0]["instrument_id"],"FICT:ACTION_A")
        self.assertEqual(a["STOCK:short"][0]["instrument_id"],"FICT:ACTION_B")
    def test_blocked_high_score_excluded(self):
        a=analyze_bundle(self.b,ASOF)
        blocked=next(r for r in a["instruments"] if r["instrument_id"]=="FICT:ACTION_C_BLOCK")
        self.assertGreater(blocked["horizons"]["short"]["score"],95)
        self.assertNotIn("FICT:ACTION_C_BLOCK",[i["instrument_id"] for v in a["fixture_rankings"].values() for i in v])
    def test_no_unknown_ranked(self):
        self.a["fixture_compliance"]="SYNTHETIC_UNKNOWN"
        self.assertNotIn(self.a["instrument_id"],[i["instrument_id"] for v in analyze_bundle(self.b,ASOF)["fixture_rankings"].values() for i in v])
    def test_separate_ranks(self):
        r=analyze_bundle(self.b,ASOF)["fixture_rankings"]
        self.assertTrue(all(x["instrument_id"].startswith("FICT:ETF") for x in r["ETF:short"]))
    def test_no_purchases_everywhere(self):
        r=analyze_bundle(self.b,ASOF)
        for i in r["instruments"]+[r]:
            self.assertIs(i["purchase_real"],False);self.assertIs(i["purchase_simulated"],False)
    def test_reject_real_as_fixture(self):
        self.a["instrument_id"]="XNAS:AAPL"
        with self.assertRaises(DataError):self.score()
    def test_reject_research_mode(self):
        self.a["mode"]="RESEARCH"
        with self.assertRaises(DataError):self.score()
    def test_duplicate_instruments(self):
        self.b["instruments"].append(self.a)
        with self.assertRaises(DataError):analyze_bundle(self.b,ASOF)
    def test_reproducibility(self):
        self.assertEqual(analyze_bundle(self.b,ASOF),analyze_bundle(bundle(),ASOF))
    @unittest.skipUnless(Path("examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_real_inventory(self):
        c=read_only_db("examples/phase3_pilot.sqlite")
        try:
            r=real_audit(c,"2026-12-21T15:51:52.998632+00:00")
            self.assertEqual(len(r["instruments"]),7)
            for x in r["instruments"]:
                self.assertEqual(x["raw_price_sessions"],0);self.assertEqual(x["raw_sec_fact_rows"],0)
                self.assertTrue(all(y["score"] is None for y in x["horizons"].values()))
                self.assertFalse(x["purchase_real"]);self.assertFalse(x["purchase_simulated"])
        finally:c.close()
    @unittest.skipUnless(Path("examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_real_lookahead(self):
        c=read_only_db("examples/phase3_pilot.sqlite")
        try:self.assertEqual(real_audit(c,"2026-12-20T23:59:59Z")["instruments"],[])
        finally:c.close()
    @unittest.skipUnless(Path("examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_real_read_only(self):
        c=read_only_db("examples/phase3_pilot.sqlite")
        try:
            with self.assertRaises(sqlite3.OperationalError):c.execute("CREATE TABLE should_not_write (x)")
        finally:c.close()
    @unittest.skipUnless(Path("examples/phase3_pilot.sqlite").is_file(),"Registre documentaire local non publié")
    def test_real_filing_excerpt_not_ratio(self):
        c=read_only_db("examples/phase3_pilot.sqlite")
        try:
            r=real_audit(c,"2026-12-21T15:51:52.998632+00:00")
            ms=next(i for i in r["instruments"] if i["instrument_id"]=="XNAS:MSFT")
            self.assertEqual(len(ms["filing_excerpts"]),1);self.assertEqual(ms["raw_sec_fact_rows"],0)
            self.assertIsNone(ms["horizons"]["long"]["score"])
        finally:c.close()

class RawAnnualTests(unittest.TestCase):
    def setUp(self):
        from halal_quant.analysis import sec_annual_diagnostics
        self.fn=sec_annual_diagnostics
        self.end="2026-06-30"; self.start="2025-07-01"
        self.rows=[]
        self.put("Revenues","100")
        self.put("Revenues","80","2024-07-01","2025-06-30")
        self.put("OperatingIncomeLoss","20")
        self.put("Assets","200",None)
        self.put("Liabilities","60",None)
    def put(self,tag,val,start="2025-07-01",end="2026-06-30",acc="fixture-annual",filed="2026-08-03",known="2026-08-04T06:00:00.000000+00:00",form="10-K"):
        self.rows.append(dict(id=str(len(self.rows)),taxonomy="us-gaap",unit="USD",tag=tag,value_text=val,start_on=start,end_on=end,accession=acc,filed_on=filed,available_by=known,form=form))
    def test_three_ratios(self):
        r=self.fn(self.rows,ASOF)
        self.assertEqual(r["metrics"],{"operating_margin":.2,"liabilities_to_assets":.3,"revenue_growth":.25})
        self.assertEqual(r["accession"],"fixture-annual")
    def test_alias_conflict(self):
        self.put("SalesRevenueNet","101")
        self.assertEqual(self.fn(self.rows,ASOF)["reason"],"annual_revenue_conflict_or_invalid")
    def test_same_alias_value(self):
        self.put("SalesRevenueNet","100")
        self.assertEqual(self.fn(self.rows,ASOF)["metrics"]["operating_margin"],.2)
    def test_not_mix_accessions(self):
        self.rows[2]["accession"]="other"
        self.assertIsNone(self.fn(self.rows,ASOF)["metrics"]["operating_margin"])
    def test_amendment_blocks(self):
        self.put("Assets","201",None,acc="amended",filed="2026-09-01",form="10-K/A")
        self.assertEqual(self.fn(self.rows,ASOF)["reason"],"amendment_requires_review")
    def test_future_amendment_ignored(self):
        self.put("Assets","201",None,acc="amended",filed="2026-12-22",known="2026-12-23T00:00:00.000000+00:00",form="10-K/A")
        self.assertEqual(self.fn(self.rows,ASOF)["metrics"]["liabilities_to_assets"],.3)
    def test_unavailable_filing(self):
        self.assertEqual(self.fn(self.rows,"2026-08-03T00:00:00Z")["metrics"],{})
    def test_negative_liabilities_not_scored(self):
        self.rows[-1]["value_text"]="-1"
        self.assertIsNone(self.fn(self.rows,ASOF)["metrics"]["liabilities_to_assets"])

if __name__=="__main__":unittest.main()
