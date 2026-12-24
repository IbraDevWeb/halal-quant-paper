"""Offline cross-check of private ETF event archives, never a market qualification.

References are four public issuer declarations, not proof of actual payment or
exhaustiveness. No vendor rows, dates or amounts are returned or exported.
"""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
import json
import sqlite3

from .data import DataError
from .etf_events import DB, KINDS, event_dates, TARGETS, MAX_BYTES
from .etf_history import DB as HISTORY_DB, window
from .etf_history_audit import audit, expected_dates, utc_day

# Public issuer declarations (ISIN, ex-date, currency, rate per share, announcement,
# record, scheduled payment). Sources and limitations in CHANTIER_10_RAPPROCHEMENT_ETF.md.
DECLARATIONS = {
    "IE00B27YCN58": (
        ("2026-05-21", "USD", "0.3174", "2026-05-07", "2026-05-22", "2026-05-29"),
        ("2026-11-19", "USD", "0.3161", "2026-11-12", "2026-11-20", "2026-11-30"),
    ),
    "IE00B296QM64": (
        ("2026-05-21", "USD", "0.3132", "2026-05-07", "2026-05-22", "2026-05-29"),
        ("2026-11-19", "USD", "0.2709", "2026-11-12", "2026-11-20", "2026-11-30"),
    ),
}
ACCUMULATION = "IE000X9FTI22"


def compare_dividends(isin, rows, start, end):
    """Compare only declarations overlapping the archived window; no FX inference."""
    if isin == ACCUMULATION:
        return ("POLITIQUE_CAPITALISATION_A_REVOIR" if rows else
                "COHERENT_POLITIQUE_CAPITALISATION_NON_EXHAUSTIF")
    refs = [r for r in DECLARATIONS.get(isin, ()) if start <= utc_day(r[0]) <= end]
    if not refs:
        return "REFERENCE_NON_ETABLIE"
    expected = {r[0] for r in refs}
    if any(not any(row["date"] == d for row in rows) for d in expected):
        return "ANNONCE_NON_RETROUVEE"
    if any(sum(row["date"] == d for row in rows) != 1 for d in expected):
        return "RAPPROCHEMENT_AMBIGU"
    partial = False
    for ex, currency, rate, declaration, record, payment in refs:
        row = next(row for row in rows if row["date"] == ex)
        # Listing currency and distribution currency are not necessarily identical.
        # Do not silently convert or compare adjusted dividend with issuer rate.
        if row["currency"] != currency:
            return "DEVISE_DIFFERENTE_A_VERIFIER"
        if Decimal(str(row["unadjustedValue"])) != Decimal(rate):
            return "MONTANT_NON_AJUSTE_DIFFERENT"
        for field, official in (("declarationDate", declaration), ("recordDate", record),
                                ("paymentDate", payment)):
            value = row.get(field)
            if value is None:
                partial = True
            elif value != official:
                return "DATE_COMPLEMENTAIRE_DIFFERENTE"
    if any(row["date"] not in expected for row in rows):
        return "AUTRES_EVENEMENTS_A_VERIFIER"
    return "ANNONCES_CONCORDANTES_DATES_PARTIELLES" if partial else "ANNONCES_CONCORDANTES"


def diagnose_dividends(isin, rows, start, end):
    """Aggregated technical checks; never reveal individual events or raw values.

    A rounded match is a hypothesis, not a tolerance or a qualification.
    The adjusted field is checked independently, never used as a substitute.
    """
    refs = [r for r in DECLARATIONS.get(isin, ()) if start <= utc_day(r[0]) <= end]
    counts = dict.fromkeys((
        "references", "dates_absentes", "dates_ambigues", "devises_differentes",
        "montants_exacts", "arrondis_compatibles", "autres_ecarts_montants",
        "ajuste_seul_exact", "champs_dates_exacts", "champs_dates_absents",
        "champs_dates_differents", "autres_dates_non_referencees",
    ), 0)
    counts["references"] = len(refs)
    expected = {r[0] for r in refs}
    counts["autres_dates_non_referencees"] = len({r["date"] for r in rows} - expected)
    for ex, currency, rate, declaration, record, payment in refs:
        matches = [r for r in rows if r["date"] == ex]
        if len(matches) != 1:
            counts["dates_absentes" if not matches else "dates_ambigues"] += 1
            continue
        row = matches[0]
        if row["currency"] != currency:
            counts["devises_differentes"] += 1
        else:
            amount = Decimal(str(row["unadjustedValue"]))
            official = Decimal(rate)
            if amount == official:
                counts["montants_exacts"] += 1
            else:
                # Compare exact values with the public reference rounded to
                # cents or mills, not a broad difference threshold.
                rounded = {official.quantize(Decimal(step), rounding=ROUND_HALF_UP)
                           for step in ("0.01", "0.001")}
                key = "arrondis_compatibles" if amount in rounded else "autres_ecarts_montants"
                counts[key] += 1
                if Decimal(str(row["value"])) == official:
                    counts["ajuste_seul_exact"] += 1
        for field, official in (("declarationDate", declaration), ("recordDate", record),
                                ("paymentDate", payment)):
            value = row.get(field)
            key = ("champs_dates_absents" if value is None else
                   "champs_dates_exacts" if value == official else "champs_dates_differents")
            counts[key] += 1
    return counts


def status(isin, kind, integrity):
    return {"isin": isin, "kind": kind, "archive": integrity, "comparison": "NON_ETABLI",
            "qualified": False}


def inspect(row, isin, kind, history, as_of):
    result = status(isin, kind, "INVALIDE")
    try:
        if row["isin"] != isin or row["kind"] != kind:
            return result
        ticker, venue, _ = TARGETS[isin]
        if row["symbol"] != f"{ticker}.{venue}":
            return result
        day = utc_day(row["utc_day"])
        start, end = window(day)
        if (row["requested_from"], row["requested_to"]) != (start.isoformat(), end.isoformat()):
            return result
        captured = datetime.fromisoformat(row["captured_at"])
        if (captured.tzinfo is None or captured.utcoffset() != timedelta(0)
            or captured.date() not in (day, day + timedelta(days=1)) or captured > as_of):
            return result
        body = row["body"]
        if type(body) is not bytes or len(body) > MAX_BYTES or sha256(body).hexdigest() != row["body_sha256"]:
            return result
        ds = event_dates(body, kind, day)
        if (history["integrity"] != "COHERENT" or history["calendar"] != "CONCORDANT"
            or history["row_threshold"] != "ATTEINT" or history["snapshot_day"] != day.isoformat()):
            return status(isin, kind, "HISTORIQUE_NON_RAPPROCHABLE")
        calendar = expected_dates(venue, start, end)
        if calendar is None or not ds <= calendar:
            return status(isin, kind, "DATES_A_REVOIR")
        # event_dates validates strict JSON first; parse numbers exactly for money.
        rows = json.loads(body, parse_float=Decimal)
        result["archive"] = "COHERENT"
        result["snapshot_day"] = day.isoformat()
        if kind == "DIVIDENDS":
            result["comparison"] = compare_dividends(isin, rows, start, end)
            if isin in DECLARATIONS:
                result["diagnostic"] = diagnose_dividends(isin, rows, start, end)
        else:
            result["comparison"] = "EVENEMENTS_A_VERIFIER" if rows else "ABSENCE_NON_PROUVEE"
        return result
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError, DataError):
        return result


def audit_events(path, history_path, *, as_of=None):
    """Read-only check of latest archives; never fallback to older matching ones."""
    as_of = as_of or datetime.now(timezone.utc)
    if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() != timedelta(0):
        raise DataError("Horodatage UTC requis")
    path = Path(path)
    def all_status(value):
        return [status(i,k,value) for i in TARGETS for k in KINDS]
    if not path.is_file():
        return all_status("ABSENT")
    histories = {r["isin"]: r for r in audit(history_path, as_of=as_of)}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_snapshots'").fetchone():
                return all_status("ABSENT")
            if conn.execute("""SELECT 1 FROM event_snapshots WHERE isin IS NULL OR kind IS NULL
                    OR isin NOT IN (?,?,?) OR kind NOT IN (?,?) LIMIT 1""", (*TARGETS,*KINDS)).fetchone():
                return all_status("PERIMETRE_INVALIDE")
            reports = []
            for isin in TARGETS:
                for kind in KINDS:
                    rows = conn.execute("""SELECT utc_day,isin,symbol,kind,requested_from,requested_to,
                       captured_at,body_sha256,CASE WHEN length(body)<=? THEN body ELSE NULL END AS body
                       FROM event_snapshots WHERE isin=? AND kind=? ORDER BY utc_day DESC LIMIT 2""",
                       (MAX_BYTES, isin, kind)).fetchall()
                    if not rows:
                        reports.append(status(isin,kind,"ABSENT"))
                    elif len(rows)==2 and rows[0]["utc_day"]==rows[1]["utc_day"]:
                        reports.append(status(isin,kind,"INVALIDE"))
                    else:
                        reports.append(inspect(rows[0],isin,kind,histories[isin],as_of))
            return reports
    except (sqlite3.Error, OSError, ValueError):
        return all_status("BASE_ILLISIBLE")


def interactive(store):
    reports = audit_events(store.path.parent / DB, store.path.parent / HISTORY_DB)
    print("\nETF — RAPPROCHEMENT DOCUMENTAIRE HORS LIGNE")
    print("Références : annonces iShares 2026 et politique de capitalisation HSBC ; aucune donnée brute affichée.")
    for r in reports:
        label = "distributions" if r["kind"] == "DIVIDENDS" else "fractionnements"
        print(r["isin"], "|", label, "| archive :", r["archive"], "| contrôle :", r["comparison"])
        d = r.get("diagnostic")
        if d is not None:
            print("  Annonces de référence :", d["references"],
                  "| détachements absents / ambigus :", d["dates_absentes"], "/", d["dates_ambigues"],
                  "| autres dates :", d["autres_dates_non_referencees"])
            print("  Montants exacts :", d["montants_exacts"],
                  "| compatibles avec arrondi (hypothèse) :", d["arrondis_compatibles"],
                  "| autres écarts :", d["autres_ecarts_montants"],
                  "| devises différentes :", d["devises_differentes"])
            print("  Champ ajusté seul exact (sans substitution) :", d["ajuste_seul_exact"],
                  "| dates complémentaires exactes / absentes / différentes :",
                  d["champs_dates_exacts"], "/", d["champs_dates_absents"], "/", d["champs_dates_differents"])
    print("Archives cohérentes avec historiques :", sum(r["archive"] == "COHERENT" for r in reports), "/ 6")
    print("Un arrondi compatible reste une hypothèse non validée ; aucun écart n'est neutralisé.")
    print("Les annonces ne prouvent ni le versement effectif ni l'exhaustivité ; aucune absence certifiée.")
    print("Couverture, ajustements, purification et exécution non qualifiés ; aucun actif autorisé.")
