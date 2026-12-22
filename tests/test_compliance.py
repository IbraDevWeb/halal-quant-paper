import json
from pathlib import Path
import tempfile
import unittest
from .fixtures import ASOF, REPORT_END, stock, etf, purge
from halal_quant.compliance import (screen, purchase_guard, purification, load_json,
                                    ELIGIBLE, INDETERMINATE, REJECT, Invalid)

class ScreenTests(unittest.TestCase):
    def assertStatus(self, snapshot, expected, **kwargs):
        r=screen(snapshot, **kwargs)
        self.assertEqual(r["status"], expected, r)
        self.assertIs(r["purchase_gate_simulated"], expected==ELIGIBLE)
        self.assertIs(r["purchase_gate_real"], False)
        return r
    def mutate(self, field, key, value, expected):
        s=stock(); s["facts"][field][key]=value
        return self.assertStatus(s, expected)
    def test_passing_fixture(self):
        r=self.assertStatus(stock(),ELIGIBLE)
        self.assertTrue(all(c["result"]=="PASS" for c in r["checks"]))
    def test_exact_boundaries_all(self):
        s=stock()
        for k,v in {"interest_bearing_debt":"300","interest_bearing_deposits":"300","prohibited_income":"5",
                    "tangible_benefit_rights_market_value":"300"}.items():
            s["facts"][k]["value"]=v
        self.assertStatus(s,ELIGIBLE)
    def test_debt_over(self):
        self.mutate("interest_bearing_debt","value","300.000000000001",REJECT)
    def test_deposits_over(self):
        self.mutate("interest_bearing_deposits","value","301",REJECT)
    def test_income_over(self):
        self.mutate("prohibited_income","value","5.000000000001",REJECT)
    def test_assets_below(self):
        self.mutate("tangible_benefit_rights_market_value","value","299.999999999999",REJECT)
    def test_non_permissible_activity(self):
        self.mutate("primary_activity_permissible","value",False,REJECT)
    def test_corporate_object_false(self):
        self.mutate("corporate_objectives_permissible","value",False,REJECT)
    def test_nonordinary_share_rights(self):
        self.mutate("ordinary_share_rights","value",False,REJECT)
    def test_documented_zero_debt(self):
        self.mutate("interest_bearing_debt","value","0",ELIGIBLE)
    def test_missing_debt(self):
        s=stock();del s["facts"]["interest_bearing_debt"]
        self.assertStatus(s,INDETERMINATE)
    def test_missing_income(self):
        s=stock();del s["facts"]["prohibited_income"]
        self.assertStatus(s,INDETERMINATE)
    def test_negative_amount(self):
        self.mutate("interest_bearing_debt","value","-1",INDETERMINATE)
    def test_nan(self):
        self.mutate("interest_bearing_debt","value","NaN",INDETERMINATE)
    def test_float(self):
        self.mutate("interest_bearing_debt","value",200.0,INDETERMINATE)
    def test_boolean_as_string(self):
        self.mutate("primary_activity_permissible","value","true",INDETERMINATE)
    def test_failed_rule_and_unknown(self):
        s=stock(); s["facts"]["primary_activity_permissible"]["value"]=False;del s["facts"]["interest_bearing_debt"]
        self.assertStatus(s,REJECT)
    def test_unverified(self):
        self.mutate("interest_bearing_debt","verified",False,INDETERMINATE)
    def test_conflict(self):
        self.mutate("interest_bearing_debt","conflict",True,INDETERMINATE)
    def test_wrong_issuer(self):
        self.mutate("equity_market_cap","entity_id","FICT-OTHER",INDETERMINATE)
    def test_wrong_instrument_share_class(self):
        self.mutate("ordinary_share_rights","entity_id","OTHER:ORD",INDETERMINATE)
    def test_wrong_currency(self):
        self.mutate("interest_bearing_debt","currency","USD",INDETERMINATE)
    def test_wrong_unit(self):
        self.mutate("interest_bearing_debt","unit","SHARES",INDETERMINATE)
    def test_no_source(self):
        self.mutate("interest_bearing_debt","source","",INDETERMINATE)
    def test_future_publication(self):
        self.mutate("interest_bearing_debt","available_at","2026-12-22T00:00:00Z",INDETERMINATE)
    def test_inconsistent_publication(self):
        self.mutate("interest_bearing_debt","available_at","2026-01-01T00:00:00Z",INDETERMINATE)
    def test_naive_date(self):
        self.mutate("equity_market_cap","available_at","2026-12-18T21:00:00",INDETERMINATE)
    def test_stale_financial(self):
        s=stock()
        s["facts"]["interest_bearing_debt"].update(observed_at="2025-12-31T23:59:59Z",
                                                    available_at="2026-02-01T00:00:00Z")
        self.assertStatus(s,INDETERMINATE)
    def test_stale_market(self):
        self.assertStatus(stock(),INDETERMINATE,decision_at="2027-01-03T15:00:00Z")
    def test_zero_capitalization(self):
        self.mutate("equity_market_cap","value","0",INDETERMINATE)
    def test_zero_total_income(self):
        self.mutate("total_income","value","0",INDETERMINATE)
    def test_zero_total_assets(self):
        self.mutate("all_assets_value","value","0",INDETERMINATE)
    def test_income_mismatched_period(self):
        self.mutate("prohibited_income","period_start","2026-01-01T00:00:00Z",INDETERMINATE)
    def test_income_mismatched_report(self):
        self.mutate("prohibited_income","report_id","OTHER",INDETERMINATE)
    def test_income_mismatched_basis(self):
        self.mutate("prohibited_income","period_kind","CUMULATIVE",INDETERMINATE)
    def test_financial_period_mismatch(self):
        self.mutate("interest_bearing_deposits","observed_at","2026-09-29T23:59:59Z",INDETERMINATE)
    def test_incoherent_total_income(self):
        self.mutate("prohibited_income","value","101",INDETERMINATE)
    def test_incoherent_total_assets(self):
        self.mutate("tangible_benefit_rights_market_value","value","1001",INDETERMINATE)
    def test_book_value_not_substituted(self):
        self.mutate("tangible_benefit_rights_market_value","basis","BOOK_VALUE",INDETERMINATE)
    def test_special_asset_category(self):
        for v in ("CASH_ONLY","DEBT_ONLY","CURRENCY_GOLD_SILVER","OTHER"):
            with self.subTest(v=v):
                self.mutate("asset_activity_category","value",v,INDETERMINATE)
    def test_no_latest_report_confirmation(self):
        self.mutate("latest_report_checked","value",False,INDETERMINATE)
    def test_new_latest_report(self):
        self.mutate("latest_report_checked","report_id","NEW_REPORT",INDETERMINATE)
    def test_excluded_instrument(self):
        s=stock();s["instrument_type"]="CFD"
        self.assertStatus(s,REJECT)
    def test_invalid_identity(self):
        s=stock();s["instrument_id"]=""
        self.assertStatus(s,INDETERMINATE)
    def test_invalid_snapshot(self):
        self.assertStatus(None,INDETERMINATE)
    def test_non_synthetic_prohibited(self):
        s=stock();s["dataset"]="REAL"
        self.assertStatus(s,INDETERMINATE)
    def test_complete_etf_still_blocked(self):
        self.assertStatus(etf(),INDETERMINATE)
    def test_etf_fund_proof_missing(self):
        s=etf(); del s["facts"]["fund_structure_documented"]
        self.assertStatus(s,INDETERMINATE)
    def test_etf_synthetic_rejected_by_policy(self):
        s=etf();s["facts"]["physical_replication"]["value"]=False
        self.assertStatus(s,REJECT)
    def test_etf_lending_rejected_by_policy(self):
        s=etf();s["facts"]["no_securities_lending"]["value"]=False
        self.assertStatus(s,REJECT)
    def test_etf_label_alone(self):
        s=etf();s["facts"]={};s["marketing_label"]="Islamic"
        self.assertStatus(s,INDETERMINATE)
    def test_invalid_share_class_and_cash(self):
        s=etf();s["facts"]["cash_handling_compliant"]["value"]=False
        self.assertStatus(s,REJECT)
    def test_recheck_downgrade(self):
        s=stock()
        self.assertStatus(s,ELIGIBLE)
        s["facts"]["interest_bearing_debt"]["value"]="301"
        r=self.assertStatus(s,REJECT)
        self.assertIn("EXAMINER_SORTIE", r["existing_position_action"])
    def test_purchase_guard_real_blocked(self):
        s=stock();r=purchase_guard(s,instrument_id=s["instrument_id"],decision_at=ASOF,mode="REAL")
        self.assertFalse(r["screening_gate"]);self.assertFalse(r["broker_order_sent"])
    def test_purchase_guard_identity_blocked(self):
        s=stock();r=purchase_guard(s,instrument_id="OTHER",decision_at=ASOF,mode="SIMULATION")
        self.assertFalse(r["screening_gate"])
    def test_purchase_guard_recomputes(self):
        s=stock()
        r=purchase_guard(s,instrument_id=s["instrument_id"],decision_at="2027-01-03T15:00:00Z",mode="SIMULATION")
        self.assertFalse(r["screening_gate"])
    def test_purchase_guard_missing_timestamp(self):
        s=stock();r=purchase_guard(s,instrument_id=s["instrument_id"],decision_at=None,mode="SIMULATION")
        self.assertFalse(r["screening_gate"])
    def test_future_snapshot(self):
        s=stock();self.assertStatus(s,INDETERMINATE,decision_at="2026-12-20T15:00:00Z")
    def test_purchase_guard_success_is_not_order(self):
        s=stock();r=purchase_guard(s,instrument_id=s["instrument_id"],decision_at=ASOF,mode="SIMULATION")
        self.assertTrue(r["screening_gate"]);self.assertFalse(r["broker_order_sent"])
    def test_score_is_irrelevant(self):
        s=stock();s["score"]=100;s["facts"]["interest_bearing_debt"]["value"]="350"
        r=purchase_guard(s,instrument_id=s["instrument_id"],decision_at=ASOF,mode="SIMULATION")
        self.assertFalse(r["screening_gate"])
    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"d.json";p.write_text('{"a":1,"a":2}')
            with self.assertRaises(Invalid): load_json(p)
    def test_json_nan_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"d.json";p.write_text('{"a":NaN}')
            with self.assertRaises(Invalid): load_json(p)

class PurificationTests(unittest.TestCase):
    def test_basic_calculation(self):
        r=purification(purge());self.assertEqual(r["amount_exact"],"6/1")
        self.assertEqual(r["amount_display"],"6");self.assertFalse(r["payment_sent"])
    def test_no_dividend_needed(self):
        s=purge();s["dividends_received"]="0"
        self.assertEqual(purification(s)["amount_exact"],"6/1")
    def test_sold_before_period_end(self):
        s=purge();s["facts"]["held_quantity_end"]["value"]="0"
        del s["facts"]["prohibited_income"]
        self.assertEqual(purification(s)["amount_exact"],"0/1")
    def test_missing_holdings(self):
        s=purge();del s["facts"]["held_quantity_end"]
        r=purification(s);self.assertEqual(r["status"],"NON_CHIFFRABLE");self.assertIsNone(r["amount_exact"])
    def test_missing_income(self):
        s=purge();del s["facts"]["prohibited_income"]
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_zero_shares(self):
        s=purge();s["facts"]["shares_outstanding_end"]["value"]="0"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_share_basis_uncertain(self):
        s=purge();s["facts"]["shares_outstanding_end"]["share_basis"]="UNVERIFIED"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_mismatched_holdings_account(self):
        s=purge();s["facts"]["held_quantity_end"]["account_id"]="OTHER"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_wrong_period_holdings(self):
        s=purge();s["facts"]["held_quantity_end"]["observed_at"]="2026-09-29T00:00:00Z"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_future_report(self):
        s=purge();s["as_of"]="2026-10-01T00:00:00Z"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_non_discrete_period(self):
        s=purge();s["period_kind"]="CUMULATIVE"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_amount_exact_nonterminating(self):
        s=purge();s["facts"]["prohibited_income"]["value"]="1"
        s["facts"]["shares_outstanding_end"]["value"]="3";s["facts"]["held_quantity_end"]["value"]="1"
        r=purification(s);self.assertEqual(r["amount_exact"],"1/3")
        self.assertEqual(r["amount_display"],"0.33333333")
    def test_stable_obligation_key(self):
        s=purge();a=purification(s);s["as_of"]="2026-12-22T15:00:00Z"
        self.assertEqual(a["obligation_key"],purification(s)["obligation_key"])
    def test_ownership_quantity_exceeds_total(self):
        s=purge();s["facts"]["shares_outstanding_end"]["value"]="19"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")
    def test_real_dossier_blocked(self):
        s=purge();s["dataset"]="REAL"
        self.assertEqual(purification(s)["status"],"NON_CHIFFRABLE")

if __name__ == "__main__":
    unittest.main()
