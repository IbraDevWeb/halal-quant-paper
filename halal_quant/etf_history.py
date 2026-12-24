"""Private, explicitly requested EODHD ETF snapshots; no trading or qualification.

No integration with public audit/export, brokerage, simulation or background tasks.
"""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import math
import sqlite3
import urllib.error
import urllib.parse
import urllib.request

from .data import DataError, strict_json
from .etf_probe import TARGETS, request_url, reserve_batch, ALREADY, NOT_ATTEMPTED
from .market_quality import WARMUP
from .providers import NoRedirect
from .shariah_probe import secret, ProbeError

DB = "etf_history_private.sqlite"
MAX_BYTES = 500_000
RECEIVED = "HISTORIQUE_RECU"
SHORT = "HISTORIQUE_RECU_SEUIL_BRUT_NON_ATTEINT"
EMPTY = "AUCUNE_LIGNE"
INVALID = "FORMAT_OU_COHERENCE_INVALIDE"
FAILED = "ACCES_REFUSE_OU_INDISPONIBLE"
QUOTA = "LIMITE_API"
STORAGE_ERROR = "ARCHIVAGE_LOCAL_ECHOUE"
SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots(
    utc_day TEXT NOT NULL, isin TEXT NOT NULL, symbol TEXT NOT NULL,
    currency TEXT NOT NULL, requested_from TEXT NOT NULL, requested_to TEXT NOT NULL,
    captured_at TEXT NOT NULL, body_sha256 TEXT NOT NULL, body BLOB NOT NULL,
    PRIMARY KEY (utc_day, isin)
);
"""
FIELDS = {"date", "open", "high", "low", "close", "adjusted_close", "volume"}


def window(today):
    # At most 365 calendar days, ending yesterday UTC. No same-day partial bars.
    if type(today) is not date:
        raise DataError(INVALID)
    return today - timedelta(days=365), today - timedelta(days=1)


def history_url(isin, key, today):
    request_url(isin, key)  # fixed scope and token validation; no network
    ticker, venue, _ = TARGETS[isin]
    start, end = window(today)
    return f"https://eodhd.com/api/eod/{ticker}.{venue}?" + urllib.parse.urlencode({
        "api_token": key, "fmt": "json", "period": "d", "order": "a",
        "from": start.isoformat(), "to": end.isoformat(),
    })


def parse_history(body, today):
    """Check only shape, uniqueness, date bounds and numeric coherence, never fill gaps."""
    if not isinstance(body, bytes) or len(body) > MAX_BYTES:
        raise DataError(INVALID)
    try:
        rows = strict_json(body)
        start, end = window(today)
        if not isinstance(rows, list) or len(rows) > 365:
            raise DataError(INVALID)
        previous = None
        for row in rows:
            if not isinstance(row, dict) or set(row) != FIELDS:
                raise DataError(INVALID)
            day = date.fromisoformat(row["date"])
            if day.isoformat() != row["date"] or not start <= day <= end or (previous and day <= previous):
                raise DataError(INVALID)
            previous = day
            for field in ("open", "high", "low", "close", "adjusted_close", "volume"):
                value = row[field]
                if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                    raise DataError(INVALID)
                if field != "volume" and value == 0:
                    raise DataError(INVALID)
            if not row["low"] <= min(row["open"], row["close"]) <= max(row["open"], row["close"]) <= row["high"]:
                raise DataError(INVALID)
        return len(rows)
    except (ValueError, TypeError, OverflowError, RecursionError, DataError):
        raise DataError(INVALID) from None


def fetch_history(isin, key, today, opener=None):
    url = history_url(isin, key, today)
    opener = opener or urllib.request.build_opener(NoRedirect())
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity",
                                                   "User-Agent": "HalalQuantAI/0.7.3 personal research"})
        with opener.open(req, timeout=20) as response:
            if response.status != 200 or response.geturl() != url:
                raise DataError(FAILED)
            if response.headers.get("Content-Encoding", "identity").lower() not in ("", "identity"):
                raise DataError(INVALID)
            body = response.read(MAX_BYTES + 1)
        if key.encode("ascii") in body:
            raise DataError(INVALID)
        return body
    except urllib.error.HTTPError as exc:
        raise DataError(QUOTA if exc.code == 429 else FAILED) from None
    except (OSError, ValueError, TypeError, DataError, urllib.error.URLError):
        raise DataError(FAILED) from None


def archive(path, isin, body, today, captured_at):
    ticker, venue, currency = TARGETS[isin]
    start, end = window(today)
    with closing(sqlite3.connect(path, timeout=10)) as conn, conn:
        conn.executescript(SCHEMA)
        conn.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?,?)", (
            today.isoformat(), isin, f"{ticker}.{venue}", currency, start.isoformat(), end.isoformat(),
            captured_at.isoformat(), sha256(body).hexdigest(), body,
        ))


def run_batch(path, key, *, authorized=False, identity_confirmed=False, retrieve=fetch_history):
    """Reserve one history batch UTC, independent of the three identity searches."""
    if authorized is not True or identity_confirmed is not True:
        raise DataError("Autorisation et contrôle d'identité requis")
    started = datetime.now(timezone.utc)
    today = started.date()
    history_url(next(iter(TARGETS)), key, today)
    path = Path(path)
    states = dict.fromkeys(TARGETS, NOT_ATTEMPTED)
    # Reserve separately from identity. A restart/crash never retries this batch.
    if not reserve_batch(path):
        return dict.fromkeys(TARGETS, ALREADY)
    for isin in TARGETS:
        if datetime.now(timezone.utc).date() != today:
            break
        try:
            body = retrieve(isin, key, today)
            if not isinstance(body, bytes) or key.encode("ascii") in body:
                raise DataError(INVALID)
            length = parse_history(body, today)
            if length == 0:
                states[isin] = EMPTY
                continue
            archive(path, isin, body, today, datetime.now(timezone.utc))
            states[isin] = RECEIVED if length >= WARMUP else SHORT
        except sqlite3.Error:
            states[isin] = STORAGE_ERROR
            break
        except (OSError, ValueError, TypeError, DataError) as exc:
            code = exc.args[0] if isinstance(exc, DataError) and exc.args else None
            states[isin] = code if code in (FAILED, QUOTA, INVALID) else FAILED
            break
    return states


def interactive(store):
    print("\nEODHD — HISTORIQUES ETF BRUTS : 3 appels maximum, aucun ordre.")
    print("Vérifiez Free Starter (0 $), au moins 3 appels gratuits restants et les droits")
    print("de recherche personnelle et stockage local privé. Aucun paiement, aucun cloud.")
    print("Les historiques sont conservés dans runtime/etf_history_private.sqlite ; ne pas partager")
    print("cette base, les cours ou les résultats de calcul. Garder la base sur votre poste.")
    if input("Confirmer ces conditions et autoriser les trois historiques HTTPS ? [oui/N] : ").strip().lower() != "oui":
        return
    if input("Option 8 : avez-vous obtenu 3/3 identités exactes avec ce même compte ? [oui/N] : ").strip().lower() != "oui":
        print("Test arrêté : terminer d'abord la vérification d'identité.")
        return
    try:
        key = secret("EODHD")
        try:
            results = run_batch(store.path.parent / DB, key, authorized=True, identity_confirmed=True)
        finally:
            del key
    except (ProbeError, DataError, sqlite3.Error, OSError, ValueError):
        print("Collecte interrompue ; vérifier la configuration locale. Aucun détail sensible affiché.")
        return
    print("\nEODHD — RÉSUMÉ TECHNIQUE À PARTAGER (aucune valeur de marché)")
    for isin, status in results.items():
        print(isin, "|", status)
    print("Historiques archivés :", sum(s in (RECEIVED, SHORT) for s in results.values()), "/ 3")
    print("Seuil brut atteint :", sum(s == RECEIVED for s in results.values()), "/ 3")
    print("Calendriers, événements, fraîcheur et prix d'exécution non qualifiés ; aucun actif autorisé.")
