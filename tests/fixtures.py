"""Synthetic fixtures, not a financial data provider."""
from copy import deepcopy
ASOF = "2026-12-21T15:00:00Z"
REPORT_END = "2026-09-30T23:59:59Z"
REPORT_START = "2026-07-01T00:00:00Z"
REPORT_RELEASE = "2026-10-25T18:00:00Z"
MARKET = "2026-12-18T21:00:00Z"
ISSUER, INSTRUMENT = "FICT-001", "FICT-001:ORD"
REPORT_ID = "FICT-RPT-Q3"

def fact(value, unit="MONEY", subject=ISSUER, observed=REPORT_END, available=REPORT_RELEASE, **extra):
    r = dict(value=value, unit=unit, entity_id=subject, observed_at=observed, available_at=available,
             source="FICTIF: jeu de tests local", reference="TEST-CASE", verified=True, conflict=False)
    if unit == "MONEY":
        r["currency"] = "EUR"
    r.update(extra)
    return r

def stock():
    return dict(dataset="SYNTHETIC", issuer_id=ISSUER, instrument_id=INSTRUMENT, venue="FICT-VENUE",
                currency="EUR", decision_at=ASOF, instrument_type="COMMON_STOCK", facts={
        "ordinary_share_rights": fact(True, unit="BOOLEAN", subject=INSTRUMENT),
        "primary_activity_permissible": fact(True, unit="BOOLEAN"),
        "corporate_objectives_permissible": fact(True, unit="BOOLEAN"),
        "interest_bearing_debt": fact("200", report_id=REPORT_ID),
        "interest_bearing_deposits": fact("100", report_id=REPORT_ID),
        "equity_market_cap": fact("1000", observed=MARKET, available=MARKET),
        "prohibited_income": fact("3", report_id=REPORT_ID, period_start=REPORT_START, period_kind="DISCRETE"),
        "total_income": fact("100", report_id=REPORT_ID, period_start=REPORT_START, period_kind="DISCRETE"),
        "asset_activity_category": fact("TANGIBLES_BENEFITS_RIGHTS", unit="CATEGORY"),
        "tangible_benefit_rights_market_value": fact("400", report_id="FICT-ASSET-VAL", basis="MARKET_VALUE"),
        "all_assets_value": fact("1000", report_id="FICT-ASSET-VAL", basis="MARKET_VALUE"),
        "latest_report_checked": fact(True, unit="BOOLEAN", observed=MARKET, available=MARKET, report_id=REPORT_ID),
    })

def etf():
    s=stock()
    s.update(instrument_id="FICT-ETF", instrument_type="ETF")
    s["facts"]={key: fact(True, unit="BOOLEAN", subject="FICT-ETF")
                for key in ["fund_structure_documented", "physical_replication",
                    "ownership_and_holdings_verified", "holdings_sharia_review_verified",
                    "no_prohibited_derivatives", "no_securities_lending", "cash_handling_compliant",
                    "purification_process_verified", "share_class_terms_verified"]}
    return s

def purge():
    return {"dataset":"SYNTHETIC","issuer_id":ISSUER,"instrument_id":INSTRUMENT,"account_id":"LAB-P",
            "currency":"EUR","period_start":REPORT_START,"period_end":REPORT_END,
            "period_kind":"DISCRETE","as_of":ASOF,"facts":{
        "held_quantity_end":fact("20",unit="SHARES",subject=INSTRUMENT,account_id="LAB-P"),
        "prohibited_income":fact("300000",report_id=REPORT_ID,period_start=REPORT_START,period_kind="DISCRETE"),
        "shares_outstanding_end":fact("1000000",unit="SHARES",report_id=REPORT_ID,share_basis="SAME_ENTITLEMENT_AS_HELD"),
    }}
