"""Offline diagnostic of private EODHD snapshots against published session dates.

No data export, network access, price qualification or trading. Only 2025–2026
published schedules are embedded; see CHANTIER_8_CALENDRIERS_ETF.md.
"""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import sqlite3

from .data import DataError, strict_json
from .etf_history import DB, TARGETS, MAX_BYTES, parse_history, window
from .market_quality import WARMUP

FIRST = date(2025, 1, 1)
LAST = date(2026, 12, 31)
# Full-day closures only. Early closures count as sessions.
CLOSED = {
    "XETRA": frozenset("""
        2025-01-01 2025-04-18 2025-04-21 2025-05-01
        2025-12-24 2025-12-25 2025-12-26 2025-12-31
        2026-01-01 2026-04-03 2026-04-06 2026-05-01
        2026-12-24 2026-12-25 2026-12-31
    """.split()),
    "LSE": frozenset("""
        2025-01-01 2025-04-18 2025-04-21 2025-05-05
        2025-05-26 2025-08-25 2025-12-25 2025-12-26
        2026-01-01 2026-04-03 2026-04-06 2026-05-04
        2026-05-25 2026-08-31 2026-12-25 2026-12-28
    """.split()),
    "PA": frozenset("""
        2025-01-01 2025-04-18 2025-04-21 2025-05-01
        2025-12-25 2025-12-26
        2026-01-01 2026-04-03 2026-04-06 2026-05-01
        2026-12-25
    """.split()),
}


def expected_dates(venue, start, end):
    if venue not in CLOSED or type(start) is not date or type(end) is not date:
        return None
    if not FIRST <= start <= end <= LAST:
        return None
    dates = set()
    cur = start
    while cur <= end:
        if cur.weekday() < 5 and cur.isoformat() not in CLOSED[venue]:
            dates.add(cur.isoformat())
        cur += timedelta(days=1)
    return dates


def utc_day(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise DataError("Date invalide")
    return day


def metadata(isin, status):
    return {"isin": isin, "integrity": status, "calendar": "NON_ETABLI",
            "freshness": "NON_ETABLIE", "row_threshold": "NON_ETABLI", "received": None,
            "expected": None, "missing": None, "unexpected": None, "snapshot_day": None, "qualified": False}


def audit_snapshot(row, isin, as_of):
    """Check the complete requested interval, then freshness at a separate audit time.
    No fallback to an older snapshot when the newest is bad."""
    result = metadata(isin, "INVALIDE")
    try:
        if row["isin"] != isin or type(row["body"]) is not bytes:
            return result
        ticker, venue, currency = TARGETS[isin]
        if (row["symbol"], row["currency"]) != (f"{ticker}.{venue}", currency):
            return result
        batch_day = utc_day(row["utc_day"])
        start, end = window(batch_day)
        if (row["requested_from"], row["requested_to"]) != (start.isoformat(), end.isoformat()):
            return result
        captured_at = datetime.fromisoformat(row["captured_at"])
        if (captured_at.tzinfo is None or captured_at.utcoffset() != timedelta(0)
            or not batch_day <= captured_at.date() <= batch_day + timedelta(days=1)
            or captured_at > as_of):
            return result
        raw = row["body"]
        if len(raw) > MAX_BYTES or sha256(raw).hexdigest() != row["body_sha256"]:
            return result
        count = parse_history(raw, batch_day)
        if not count:
            return result
        actual = {r["date"] for r in strict_json(raw)}
        result.update(integrity="COHERENT", received=count, snapshot_day=batch_day.isoformat(),
                      row_threshold="ATTEINT" if count >= WARMUP else "INSUFFISANT")
        expected = expected_dates(venue, start, end)
        if expected is None:
            result["calendar"] = "HORS_CALENDRIER_DOCUMENTE"
        else:
            missing, unexpected = expected-actual, actual-expected
            result.update(calendar="CONCORDANT" if expected and not missing and not unexpected else "ECART",
                          expected=len(expected), missing=len(missing), unexpected=len(unexpected))
        # Deliberately only sessions through yesterday UTC, not today's potentially partial bar.
        # This is the project's conservative diagnostic cutoff, not proof of final vendor data.
        audit_end = as_of.date() - timedelta(days=1)
        due = expected_dates(venue, start, audit_end)
        if due:
            result["freshness"] = "DERNIERE_SEANCE_ATTENDUE_PRESENTE" if max(actual) == max(due) else "DERNIERE_SEANCE_ATTENDUE_ABSENTE"
        return result
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError, DataError):
        return metadata(isin, "INVALIDE")


def audit(path, *, as_of=None):
    """Open existing DB read-only; return only technical counters, never provider values."""
    as_of = as_of or datetime.now(timezone.utc)
    if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() != timedelta(0):
        raise DataError("Horodatage UTC requis")
    path = Path(path)
    if not path.is_file():
        return [metadata(i,"ABSENT") for i in TARGETS]
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            # A reservation-only database may exist after a failed collection.
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshots'").fetchone():
                return [metadata(i,"ABSENT") for i in TARGETS]
            if conn.execute("SELECT 1 FROM snapshots WHERE isin IS NULL OR isin NOT IN (?,?,?) LIMIT 1", tuple(TARGETS)).fetchone():
                return [metadata(i,"PERIMETRE_INVALIDE") for i in TARGETS]
            reports = []
            for isin in TARGETS:
                row = conn.execute("""SELECT utc_day,isin,symbol,currency,requested_from,requested_to,
                   captured_at,body_sha256,CASE WHEN length(body)<=? THEN body ELSE NULL END AS body
                   FROM snapshots WHERE isin=? ORDER BY utc_day DESC LIMIT 1""", (MAX_BYTES, isin)).fetchone()
                reports.append(audit_snapshot(row,isin,as_of) if row is not None else metadata(isin,"ABSENT"))
            return reports
    except (sqlite3.Error, OSError, ValueError):
        return [metadata(i,"BASE_ILLISIBLE") for i in TARGETS]


def interactive(store):
    reports = audit(store.path.parent / DB)
    print("\nETF — AUDIT HORS LIGNE : RÉSUMÉ TECHNIQUE À PARTAGER")
    print("Comparaison avec les calendriers publiés 2025–2026 ; aucun cours affiché.")
    for r in reports:
        print(r["isin"], "| intégrité :", r["integrity"], "| calendrier :", r["calendar"],
              "| fraîcheur :", r["freshness"])
        if r["received"] is not None:
            print("  Lignes reçues / attendues :", r["received"], "/", r["expected"] if r["expected"] is not None else "?",
                  "| absentes / inattendues :", r["missing"] if r["missing"] is not None else "?",
                  "/", r["unexpected"] if r["unexpected"] is not None else "?",
                  "| seuil brut 253 :", r["row_threshold"])
    print("Concordances calendaires :", sum(r["calendar"]=="CONCORDANT" for r in reports), "/ 3")
    print("Événements, conformité et prix d'exécution non qualifiés ; aucun actif autorisé.")
