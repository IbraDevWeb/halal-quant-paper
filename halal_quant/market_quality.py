"""Conservative diagnostic of observed metadata; cannot qualify a market price."""
from datetime import date
from .data import day, iso_time

WARMUP = 253  # Frozen Phase 6 protocol, long-horizon momentum.
FX_MAX_AGE = 5  # Project policy for an indicative reference, NOT execution.

def fx_quality(status, reference, as_of):
    base={"status":"NO_REFERENCE","age_days":None,"purpose":"REFERENCE_ONLY_NOT_EXECUTION","qualified":False}
    if status!="SUCCESS" or not isinstance(reference,dict):return base
    try:
        age=(date.fromisoformat(iso_time(as_of)[:10])-date.fromisoformat(day(reference["date"]))).days
    except (ValueError,TypeError,KeyError):return {**base,"status":"INVALID_REFERENCE_DATE"}
    return {**base,"age_days":age,"status":"INVALID_REFERENCE_DATE" if age<0 else "STALE_REFERENCE" if age>FX_MAX_AGE else "RECENT_REFERENCE"}

def price_quality(asset, as_of):
    """Only supplied metadata; no guessing or interpolation, no provider data export."""
    raw=asset.get("raw_price_status")=="SUCCESS"
    rows=asset.get("raw_price_rows",0)
    if type(rows) is not int or rows<0 or not raw:rows=0
    last=asset.get("raw_price_last")
    cal=asset.get("calendar_check") or {}
    age=None
    if raw and last:
        try:age=(date.fromisoformat(iso_time(as_of)[:10])-date.fromisoformat(day(last))).days
        except (ValueError,TypeError,KeyError):pass
    fresh=age is not None and 0<=age<=4
    calendar_match=cal.get("status")=="SCHEDULE_MATCH" and last==cal.get("expected_last") and bool(last)
    return {
        "status":"BLOCKED_NOT_QUALIFIED",
        "raw_history_rows":rows,"minimum_sessions":WARMUP,
        "additional_sessions_minimum":max(0,WARMUP-rows),
        "history_length_met":raw and rows>=WARMUP,
        "last_observation_age_days":age,
        "recent_observation":fresh,
        "published_schedule_match":calendar_match,
        "corporate_actions":"UNQUALIFIED",
        "execution_price":"UNQUALIFIED",
        "provider_rights_for_cloud":"NOT_VERIFIED",
        "qualified":False,
    }
