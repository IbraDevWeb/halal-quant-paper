"""Private event observations for the three exact ETF listings; no execution,
dividend accounting, purification calculation, or market qualification."""
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import math
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request

from .data import DataError, strict_json
from .etf_history import DB as HISTORY_DB, TARGETS, MAX_BYTES, window, QUOTA, FAILED, INVALID, STORAGE_ERROR
from .etf_history_audit import audit, utc_day, expected_dates
from .etf_probe import request_url, reserve_batch, ALREADY, NOT_ATTEMPTED
from .providers import NoRedirect
from .shariah_probe import secret, ProbeError

DB = "etf_events_private.sqlite"
KINDS = {"DIVIDENDS": "div", "SPLITS": "splits"}
READY = "REPONSE_ARCHIVEE_FORMAT_OK"
CALENDAR_REVIEW = "REPONSE_ARCHIVEE_DATES_A_REVOIR"
SCHEMA = """
CREATE TABLE IF NOT EXISTS event_snapshots (
    utc_day TEXT NOT NULL, isin TEXT NOT NULL, symbol TEXT NOT NULL,
    kind TEXT NOT NULL, requested_from TEXT NOT NULL, requested_to TEXT NOT NULL,
    captured_at TEXT NOT NULL, body_sha256 TEXT NOT NULL, body BLOB NOT NULL,
    PRIMARY KEY (utc_day, isin, kind)
);
"""
DIV_REQUIRED = {"date", "value", "unadjustedValue", "currency"}
DIV_OPTIONAL = {"recordDate", "declarationDate", "paymentDate", "period"}
RATIO = re.compile(r"[0-9]{1,18}(?:\.[0-9]{1,12})?/[0-9]{1,18}(?:\.[0-9]{1,12})?")


def event_url(isin, kind, key, today):
    request_url(isin, key)  # fixed scope and safe token format; no network
    if kind not in KINDS:
        raise DataError(INVALID)
    ticker, venue, _ = TARGETS[isin]
    start, end = window(today)
    return f"https://eodhd.com/api/{KINDS[kind]}/{ticker}.{venue}?" + urllib.parse.urlencode({
        "api_token": key, "fmt": "json", "from": start.isoformat(), "to": end.isoformat(),
    })


def event_dates(body, kind, today):
    """Validate shape, dates, numeric representation; [] is valid but not proof of no events."""
    start, end = window(today)
    return event_dates_for_window(body, kind, start, end)


def event_dates_for_window(body, kind, start, end):
    """Same strict event schema, for an explicitly bounded date interval."""
    if kind not in KINDS or not isinstance(body, bytes) or len(body) > MAX_BYTES or start > end:
        raise DataError(INVALID)
    try:
        rows = strict_json(body)
        if not isinstance(rows, list) or len(rows) > 500:
            raise DataError(INVALID)
        dates = set()
        for row in rows:
            if not isinstance(row, dict):
                raise DataError(INVALID)
            event_day = utc_day(row["date"])
            if not start <= event_day <= end:
                raise DataError(INVALID)
            dates.add(row["date"])
            if kind == "DIVIDENDS":
                fields = set(row)
                if not DIV_REQUIRED <= fields <= DIV_REQUIRED | DIV_OPTIONAL:
                    raise DataError(INVALID)
                for k in ("value", "unadjustedValue"):
                    v = row[k]
                    if type(v) not in (int,float) or not math.isfinite(v) or v < 0:
                        raise DataError(INVALID)
                currency = row["currency"]
                if not isinstance(currency,str) or not re.fullmatch(r"[A-Za-z]{3}",currency):
                    raise DataError(INVALID)
                for k in ("recordDate", "declarationDate", "paymentDate"):
                    if row.get(k) is not None:
                        utc_day(row[k])
                period = row.get("period")
                if period is not None and (not isinstance(period,str) or len(period)>80):
                    raise DataError(INVALID)
            else:
                if set(row) != {"date","split"}:
                    raise DataError(INVALID)
                ratio = row["split"]
                if not isinstance(ratio,str) or not RATIO.fullmatch(ratio):
                    raise DataError(INVALID)
                if any(Decimal(part)<=0 for part in ratio.split("/")):
                    raise DataError(INVALID)
        # Multiple distributions on the same day are possible; no netting or deduplication
        # of raw rows. The date set is used solely for session-date screening.
        return dates
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,DataError):
        raise DataError(INVALID) from None


def fetch_event(isin, kind, key, today, opener=None):
    url = event_url(isin,kind,key,today)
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
        if key.encode("ascii") in raw:
            raise DataError(INVALID)
        return raw
    except urllib.error.HTTPError as exc:
        raise DataError(QUOTA if exc.code==429 else FAILED) from None
    except (OSError,ValueError,TypeError,DataError,urllib.error.URLError):
        raise DataError(FAILED) from None


def history_ready(history_path, now):
    """Exact same UTC-day window and full published-calendar match, not market approval."""
    reports = audit(history_path,as_of=now)
    return len(reports)==len(TARGETS) and all(
        r["integrity"]=="COHERENT" and r["calendar"]=="CONCORDANT"
        and r["freshness"]=="DERNIERE_SEANCE_ATTENDUE_PRESENTE"
        and r["row_threshold"]=="ATTEINT" and r["snapshot_day"]==now.date().isoformat()
        for r in reports
    )


def archive(path, isin, kind, today, body, captured):
    ticker, venue, _ = TARGETS[isin]
    start,end=window(today)
    with closing(sqlite3.connect(path,timeout=10)) as conn,conn:
        conn.executescript(SCHEMA)
        conn.execute("INSERT INTO event_snapshots VALUES(?,?,?,?,?,?,?,?,?)",(
            today.isoformat(),isin,f"{ticker}.{venue}",kind,start.isoformat(),end.isoformat(),
            captured.isoformat(),sha256(body).hexdigest(),body,
        ))


def run_batch(path, history_path, key, *, authorized=False, same_account=False, retrieve=fetch_event):
    if authorized is not True or same_account is not True:
        raise DataError("Autorisation et même compte requis")
    now = datetime.now(timezone.utc)
    today=now.date()
    event_url(next(iter(TARGETS)),next(iter(KINDS)),key,today)
    if not history_ready(history_path,now):
        raise DataError("Historique du jour non concordant")
    states = {(i,k):NOT_ATTEMPTED for i in TARGETS for k in KINDS}
    if not reserve_batch(path):
        return dict.fromkeys(states,ALREADY)
    start,end=window(today)
    for isin,kind in states:
        if datetime.now(timezone.utc).date()!=today:
            break
        try:
            body=retrieve(isin,kind,key,today)
            if not isinstance(body,bytes) or key.encode("ascii") in body:
                raise DataError(INVALID)
            ds=event_dates(body,kind,today)
            expected=expected_dates(TARGETS[isin][1],start,end)
            archive(path,isin,kind,today,body,datetime.now(timezone.utc))
            states[isin,kind]=READY if expected is not None and ds<=expected else CALENDAR_REVIEW
        except sqlite3.Error:
            states[isin,kind]=STORAGE_ERROR
            break
        except (OSError,ValueError,TypeError,DataError) as exc:
            code=exc.args[0] if isinstance(exc,DataError) and exc.args else None
            states[isin,kind]=code if code in (FAILED,QUOTA,INVALID) else FAILED
            break
    return states


def interactive(store):
    hp=store.path.parent/HISTORY_DB
    if not history_ready(hp,datetime.now(timezone.utc)):
        print("Historiques ETF du jour UTC et concordances requis : options 9 et 10.")
        return
    print("\nEODHD — ÉVÉNEMENTS ETF, fenêtre exacte des historiques du jour.")
    print("Maximum 6 appels : 3 distributions + 3 fractionnements.")
    print("Vérifiez votre compte gratuit, 6 appels restants et droits de stockage privé.")
    print("Même compte EODHD que les options 8 et 9 ; aucun paiement ni ordre.")
    print("Les réponses seront conservées dans runtime/etf_events_private.sqlite ; ne pas partager la base.")
    if input("Confirmer ces conditions et autoriser les six requêtes HTTPS ? [oui/N] : ").strip().lower()!="oui":
        return
    try:
        key=secret("EODHD")
        try:
            states=run_batch(store.path.parent/DB,hp,key,authorized=True,same_account=True)
        finally:
            del key
    except (ProbeError,DataError,sqlite3.Error,OSError,ValueError):
        print("Collecte interrompue ; vérifier historique et configuration. Aucun détail sensible affiché.")
        return
    print("\nEODHD — ÉVÉNEMENTS ETF : RÉSUMÉ TECHNIQUE À PARTAGER")
    for isin in TARGETS:
        # Only receipt/technical verification statuses; no event dates, counts, values or currency.
        print(isin,"| distributions :",states[isin,"DIVIDENDS"],"| fractionnements :",states[isin,"SPLITS"])
    print("Réponses archivées :",sum(v in (READY,CALENDAR_REVIEW) for v in states.values()),"/ 6")
    print("Une liste vide ne prouve pas l'absence d'événements.")
    print("Couverture, devises, montants, traitement et purification non qualifiés ; aucun actif autorisé.")
