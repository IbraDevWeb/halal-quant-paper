"""Offline diagnostic of the two latest archived stock-price requests.

No prices, provider dates or individual corrections are exported. No new
requests, repaired series, inferred corporate actions or market qualification.
"""
from contextlib import closing
from datetime import datetime, timezone
from decimal import DecimalException
from pathlib import Path
import sqlite3

from .calendar_check import check_calendar
from .data import DataError, dec, iso_time, strict_json
from .market_quality import WARMUP
from .prospective import PILOT, ProspectiveStore, parse_prices, price_window_for_url

FIELDS = ("open", "high", "low", "close", "volume")


def base(instrument, status):
    return {"instrument": instrument, "status": status, "qualified": False,
            "comparison": "NON_ETABLIE"}


def _snapshot(row, instrument, stamp):
    """Reuse the original validation and exclude unfinished bars as of capture."""
    if row["status"] != "SUCCESS" or not row["finished_at"] or row["finished_at"] > stamp:
        raise DataError("Capture non disponible")
    body = row["body"]
    if type(body) is not bytes:
        raise DataError("Corps absent")
    finished = row["finished_at"]
    window = price_window_for_url(instrument, row["url"])
    detail, dates = parse_prices(body, instrument, finished, include_dates=True,
                                 price_window=window)
    # Check that the ingestion report is consistent with the body; never rely
    # on a count or calendar from the previous audit alone.
    if detail != strict_json(row["detail"]):
        raise DataError("Métadonnées d'archive discordantes")
    usable = set(dates)
    records = {b["datetime"]: tuple(dec(b[k]) for k in FIELDS)
               for b in strict_json(body)["values"] if b["datetime"] in usable}
    if set(records) != usable:
        raise DataError("Séances discordantes")
    return detail, dates, records


def compare_records(previous, latest):
    """Exact numerical equality, not textual equality or a rounded threshold."""
    common = previous.keys() & latest.keys()
    result = {"common": len(common), "identical": 0, "ohlc_changed": 0,
              "close_changed": 0, "volume_changed": 0, "any_changed": 0,
              "prior_only": len(previous.keys()-latest.keys()),
              "latest_only": len(latest.keys()-previous.keys())}
    for d in common:
        old, new = previous[d], latest[d]
        ohlc = old[:4] != new[:4]
        vol = old[4] != new[4]
        result["ohlc_changed"] += int(ohlc)
        result["close_changed"] += int(old[3] != new[3])
        result["volume_changed"] += int(vol)
        result["any_changed"] += int(ohlc or vol)
        result["identical"] += int(not (ohlc or vol))
    return result


def _audit_one(conn, instrument, stamp):
    # Latest two attempts; a failed/pending one is never skipped to make the
    # indicator appear better. Neither the 100 nor 270 row window is preferred.
    rows = conn.execute("""SELECT a.url,a.started_at,c.finished_at,c.status,c.body,c.detail
                           FROM attempts a LEFT JOIN captures c ON a.id=c.attempt_id
                           WHERE a.source='TWELVE' AND a.instrument=? AND a.started_at<=?
                           ORDER BY a.started_at DESC LIMIT 2""", (instrument,stamp)).fetchall()
    if not rows:
        return base(instrument, "AUCUNE_CAPTURE")
    try:
        detail, dates, latest = _snapshot(rows[0], instrument, stamp)
    except (DataError, TypeError, KeyError, ValueError, DecimalException, OverflowError, RecursionError):
        return base(instrument, "DERNIERE_CAPTURE_NON_RAPPROCHABLE")
    calendar = check_calendar(dates, rows[0]["finished_at"])
    current_calendar = check_calendar(dates, stamp)
    result = {**base(instrument,"HISTORIQUE_AUDITE"), "received": len(dates),
              "threshold": len(dates)>=WARMUP, "calendar_at_capture": calendar["status"],
              "calendar_today": current_calendar["status"],
              "missing": calendar["missing_count"], "unexpected": calendar["unexpected_count"],
              "zero_volume": sum(values[4]==0 for values in latest.values()),
              "comparison": "CAPTURE_PRECEDENTE_ABSENTE"}
    if len(rows) == 1:
        return result
    try:
        old_detail, old_dates, previous = _snapshot(rows[1], instrument, stamp)
    except (DataError, TypeError, KeyError, ValueError, DecimalException, OverflowError, RecursionError):
        return {**result, "comparison": "CAPTURE_PRECEDENTE_NON_RAPPROCHABLE"}
    old_calendar = check_calendar(old_dates, rows[1]["finished_at"])
    result["previous_calendar"] = old_calendar["status"]
    if (calendar["status"] != "SCHEDULE_MATCH" or old_calendar["status"] != "SCHEDULE_MATCH"):
        return {**result, "comparison": "CALENDRIER_A_REVOIR"}
    if detail["mic_code"] != old_detail["mic_code"]:
        return {**result, "comparison": "MIC_DIFFERENT"}
    counts = compare_records(previous,latest)
    result["counts"] = counts
    result["comparison"] = ("AUCUNE_SEANCE_COMMUNE" if not counts["common"] else
                            "DIFFERENCES_A_EXAMINER" if counts["any_changed"] else
                            "STABLE_SUR_SEANCES_COMMUNES")
    return result


def audit_stock_histories(path, *, as_of=None):
    """Read-only transaction on the prospective database; no constructor/write."""
    stamp = iso_time(as_of or datetime.now(timezone.utc).isoformat())
    def all_status(status):
        return [base(i,status) for i in PILOT]
    path = Path(path)
    if not path.is_file():
        return all_status("BASE_ABSENTE")
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                return all_status("INTEGRITE_NON_ETABLIE")
            ProspectiveStore.verify(conn)
            return [_audit_one(conn,i,stamp) for i in PILOT]
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, IndexError,
            DecimalException, OverflowError, RecursionError):
        return all_status("INTEGRITE_NON_ETABLIE")


def interactive(store):
    reports = audit_stock_histories(store.path)
    print("\nACTIONS — AUDIT DES HISTORIQUES ET DE LEUR STABILITÉ HORS LIGNE")
    print("Dernières tentatives Twelve Data ; aucun prix, date ou montant fournisseur affiché.")
    for r in reports:
        print(r["instrument"],"|",r["status"])
        if r["status"] != "HISTORIQUE_AUDITE":
            continue
        print("  Séances reçues :",r["received"],"| seuil brut 253 :", "ATTEINT" if r["threshold"] else "NON_ATTEINT")
        print("  Calendrier lors de la capture / lors de cet audit :",r["calendar_at_capture"],"/",r["calendar_today"])
        print("  Séances absentes / inattendues à la capture :",r["missing"],"/",r["unexpected"],"| volumes nuls :",r["zero_volume"])
        print("  Comparaison avec tentative précédente :",r["comparison"])
        c = r.get("counts")
        if c is not None:
            print("  Séances communes / identiques / modifiées :",c["common"],"/",c["identical"],"/",c["any_changed"])
            print("  OHLC / clôtures / volumes différents :",c["ohlc_changed"],"/",c["close_changed"],"/",c["volume_changed"])
            print("  Séances propres à l'ancienne / nouvelle capture :",c["prior_only"],"/",c["latest_only"])
    print("Historiques audités :",sum(r["status"]=="HISTORIQUE_AUDITE" for r in reports),"/ 4")
    print("Comparaisons stables :",sum(r["comparison"]=="STABLE_SUR_SEANCES_COMMUNES" for r in reports),"/ 4")
    print("Stabilité indicative du même fournisseur ; aucune preuve de couverture des événements ou d'exécution.")
    print("Aucune qualification de prix, de conformité ou autorisation de marché.")
