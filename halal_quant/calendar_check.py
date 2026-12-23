"""Published Nasdaq session-date check; NOT proof of complete coverage or tradable prices.
2026–2027 official schedule: consulted 2026-12-22. 2025 official calendar and
exceptional national day of mourning: consulted 2026-12-23. Early closes remain sessions.
"""
from datetime import datetime, date, timedelta
from .data import day, iso_time

FIRST=date(2025,1,1)
LAST=date(2027,12,31)
HOLIDAYS=frozenset("""
2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26
2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25
2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25
2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31
2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24
""".split())
SOURCE="https://www.nasdaq.com/market-activity/stock-market-holiday-schedule"
SOURCE_2025="https://www.nasdaq.com/docs/2025/01/06/2025holidayandtradinghours.pdf"
SOURCE_MOURNING="https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2025-1"
def scheduled(d):
    return d.weekday()<5 and d.isoformat() not in HOLIDAYS

def check_calendar(dates, as_of):
    """No backfill, no interpolation, no price values in result.
    Check from first received date to last safely due planned session.
    The beginning of the returned historical window is not certified.
    The 06:00 UTC next-day floor is a conservative project rule.
    """
    base={"source_url":SOURCE,"source_consulted":"2026-12-23","coverage":"2025-2027",
          "source_urls":[SOURCE,SOURCE_2025,SOURCE_MOURNING],
          "is_qualified":False,"status":"NO_DATA","expected_last":None,
          "missing_count":None,"unexpected_count":None,"missing_dates":[],"unexpected_dates":[]}
    if not dates:return base
    ds=[date.fromisoformat(day(d)) for d in dates]
    cutoff=(datetime.fromisoformat(iso_time(as_of))-timedelta(hours=6)).date()-timedelta(days=1)
    if min(ds)<FIRST or max(ds)>LAST or cutoff>LAST or cutoff<FIRST:
        return {**base,"status":"OUTSIDE_PUBLISHED_COVERAGE"}
    end=cutoff
    while end>=FIRST and not scheduled(end):end-=timedelta(days=1)
    if end<FIRST:return {**base,"status":"OUTSIDE_PUBLISHED_COVERAGE"}
    start=min(ds);expected=set()
    cur=start
    while cur<=end:
        if scheduled(cur):expected.add(cur)
        cur+=timedelta(days=1)
    actual=set(ds)
    missing=sorted(d.isoformat() for d in expected-actual)
    unexpected=sorted(d.isoformat() for d in actual-expected)
    return {**base,"status":"SCHEDULE_MATCH" if not missing and not unexpected and bool(expected) and len(ds)==len(actual) else "SCHEDULE_MISMATCH",
            "expected_last":end.isoformat(),"missing_count":len(missing),"unexpected_count":len(unexpected),
            "missing_dates":missing[:20],"unexpected_dates":unexpected[:20]}
