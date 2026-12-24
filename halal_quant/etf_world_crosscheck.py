"""One-off alternate-listing check, not a new portfolio target.

Exact ISIN; LSE USD line only. Two opt-in requests at most per UTC day.
The raw response is ephemeral; only the separate reservation is durable.
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import json
import sqlite3
import urllib.error
import urllib.parse
import urllib.request

from .data import DataError, strict_json
from .etf_events import DB as EVENT_DB, event_dates
from .etf_history import DB as HISTORY_DB, MAX_BYTES, window, QUOTA, FAILED, INVALID
from .etf_history_audit import utc_day, expected_dates
from .etf_event_audit import audit_events, DECLARATIONS, compare_dividends, diagnose_dividends
from .etf_probe import request_url, reserve_batch, MATCH, NO_MATCH, AMBIGUOUS, ALREADY
from .providers import NoRedirect
from .shariah_probe import secret, ProbeError

ISIN = "IE00B27YCN58"
SYMBOL = "ISDW.LSE"
LEDGER = "etf_world_crosscheck_private.sqlite"
NOT_READY = "DIAGNOSTIC_XETRA_REQUIS"


def target_period(event_path, history_path, now):
    """Reuse the latest coherent Xetra observation; compare the two declared dates only."""
    row = next((r for r in audit_events(event_path, history_path, as_of=now)
                if r["isin"] == ISIN and r["kind"] == "DIVIDENDS"), None)
    if (not row or row["archive"] != "COHERENT" or
        row["comparison"] != "MONTANT_NON_AJUSTE_DIFFERENT"):
        return None
    d = row["diagnostic"]
    if d["references"] != len(DECLARATIONS[ISIN]):
        return None
    day = utc_day(row["snapshot_day"])
    start, end = window(day)
    dates = [utc_day(r[0]) for r in DECLARATIONS[ISIN]]
    first, last = min(dates), max(dates)
    # Restrict to the documented declarations, within the original Xetra
    # window and current free historical depth. No need to recapture Xetra.
    if not start <= first <= last <= end or not now.date()-timedelta(days=365) <= first <= last < now.date():
        return None
    return day, first, last


def urls(key, first, last):
    request_url(ISIN, key)  # validate personal token format without a request
    refs = [utc_day(r[0]) for r in DECLARATIONS[ISIN]]
    if (first, last) != (min(refs), max(refs)):
        raise DataError(INVALID)
    identity = f"https://eodhd.com/api/search/{ISIN}?" + urllib.parse.urlencode({
        "api_token":key, "fmt":"json", "type":"etf", "exchange":"LSE", "limit":50})
    dividends = f"https://eodhd.com/api/div/{SYMBOL}?" + urllib.parse.urlencode({
        "api_token":key, "fmt":"json", "from":first.isoformat(), "to":last.isoformat()})
    return identity, dividends


def _fetch(url, key, opener=None):
    opener = opener or urllib.request.build_opener(NoRedirect())
    try:
        req = urllib.request.Request(url, headers={"Accept":"application/json","Accept-Encoding":"identity",
                                                   "User-Agent":"HalalQuantAI/0.7.3 personal research"})
        with opener.open(req, timeout=20) as res:
            if res.status != 200 or res.geturl() != url:
                raise DataError(FAILED)
            if res.headers.get("Content-Encoding","identity").lower() not in ("","identity"):
                raise DataError(INVALID)
            raw = res.read(MAX_BYTES+1)
        if not isinstance(raw,bytes) or len(raw)>MAX_BYTES or key.encode("ascii") in raw:
            raise DataError(INVALID)
        return raw
    except urllib.error.HTTPError as exc:
        raise DataError(QUOTA if exc.code==429 else FAILED) from None
    except (OSError,ValueError,TypeError,DataError,urllib.error.URLError):
        raise DataError(FAILED) from None


def identity_status(body):
    if not isinstance(body,bytes) or len(body)>MAX_BYTES:
        raise DataError(INVALID)
    rows = strict_json(body)
    if not isinstance(rows,list) or len(rows)>50 or any(not isinstance(r,dict) for r in rows):
        raise DataError(INVALID)
    matches = [r for r in rows if (r.get("ISIN"),r.get("Code"),r.get("Exchange"),
                                  r.get("Currency"),r.get("Type")) == (ISIN,"ISDW","LSE","USD","ETF")]
    return MATCH if len(matches)==1 else AMBIGUOUS if len(matches)>1 else NO_MATCH


def compare(body, source_day, first, last):
    dates = event_dates(body, "DIVIDENDS", source_day)
    calendar = expected_dates("LSE",first,last)
    if calendar is None or not dates <= calendar:
        raise DataError(INVALID)
    rows = json.loads(body, parse_float=Decimal)
    result = compare_dividends(ISIN,rows,first,last)
    counts = diagnose_dividends(ISIN,rows,first,last)
    return {"comparison":result,"references":counts["references"],
            "exact":counts["montants_exacts"],"rounded":counts["arrondis_compatibles"],
            "other_difference":counts["autres_ecarts_montants"],
            "other_currency":counts["devises_differentes"],
            "missing":counts["dates_absentes"],"ambiguous":counts["dates_ambigues"]}


def run(ledger, event_path, history_path, key, *, authorized=False, same_account=False,
        retrieve=_fetch):
    if authorized is not True or same_account is not True:
        raise DataError("Autorisation et même compte requis")
    now = datetime.now(timezone.utc)
    period = target_period(event_path, history_path, now)
    if period is None:
        raise DataError(NOT_READY)
    source_day,first,last = period
    identity_url, dividend_url = urls(key,first,last)
    result = {"identity":"NON_SOLLICITE","comparison":"NON_SOLLICITE","qualified":False}
    if not reserve_batch(ledger):
        return {**result,"identity":ALREADY}
    try:
        response = retrieve(identity_url,key)
        if not isinstance(response,bytes) or key.encode("ascii") in response:
            raise DataError(INVALID)
        result["identity"] = identity_status(response)
        del response
        if result["identity"] != MATCH or datetime.now(timezone.utc).date() != now.date():
            return result
        # The second request is permitted only after unique exact identity.
        response = retrieve(dividend_url,key)
        if not isinstance(response,bytes) or key.encode("ascii") in response:
            raise DataError(INVALID)
        result.update(compare(response,source_day,first,last))
        del response
        return result
    except (OSError,ValueError,TypeError,RecursionError,DataError) as exc:
        code = exc.args[0] if isinstance(exc,DataError) and exc.args else None
        result["comparison" if result["identity"]==MATCH else "identity"] = code if code in (FAILED,QUOTA,INVALID) else FAILED
        return result


def interactive(store):
    path=store.path.parent
    if target_period(path/EVENT_DB,path/HISTORY_DB,datetime.now(timezone.utc)) is None:
        print("Contrôle Xetra divergent et deux références 2026 dans la fenêtre gratuite requis ; voir option 12.")
        return
    print("\nWORLD ETF — CONTRE-TEST DE LA COTATION USD À LONDRES")
    print("Maximum 2 appels HTTPS EODHD : identité exacte ISIN puis distributions 2026 pertinentes.")
    print("Même compte gratuit, droits d'évaluation personnelle et au moins 2 appels gratuits restants.")
    print("Aucun paiement, aucun cours historique, aucun ordre, aucune réponse brute archivée.")
    if input("Confirmer ces conditions et autoriser ces appels ? [oui/N] : ").strip().lower()!="oui":
        return
    try:
        key=secret("EODHD")
        try:
            r=run(path/LEDGER,path/EVENT_DB,path/HISTORY_DB,key,authorized=True,same_account=True)
        finally:
            del key
    except (ProbeError,DataError,sqlite3.Error,OSError,ValueError):
        print("Contrôle interrompu ; vérifier les données et le compte. Aucun détail sensible affiché.")
        return
    print("\nWORLD ETF — RÉSUMÉ TECHNIQUE À PARTAGER")
    print("Identité cotation londonienne USD :",r["identity"])
    print("Comparaison aux annonces :",r["comparison"])
    if "references" in r:
        print("Références :",r["references"],"| montants exacts :",r["exact"],
              "| arrondis compatibles (hypothèse) :",r["rounded"],
              "| autres écarts :",r["other_difference"],"| devises différentes :",r["other_currency"],
              "| détachements absents / ambigus :",r["missing"],"/",r["ambiguous"])
        if r["comparison"] in ("ANNONCES_CONCORDANTES","ANNONCES_CONCORDANTES_DATES_PARTIELLES"):
            print("Londres concorde avec les annonces ; écart Xetra restant à expliquer.")
        else:
            print("Concordance des annonces non établie sur Londres ; aucune substitution.")
    print("Même ISIN, autre ligne de cotation, même fournisseur : pas une source indépendante.")
    print("Aucun changement des actifs suivis, aucune qualification ni autorisation de marché.")
