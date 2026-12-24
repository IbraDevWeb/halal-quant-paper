"""One-off EODHD identity check only; no prices, signals, eligibility or response storage."""
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3
import urllib.request
import urllib.error
import urllib.parse
from .data import strict_json, DataError
from .providers import NoRedirect
from .shariah_probe import secret, ProbeError

# Candidates derived from documented issuer listings and EODHD exchange codes.
# These are hypotheses until the exact ISIN, ticker, exchange, currency and type match.
TARGETS = {
    "IE00B27YCN58": ("IUSD", "XETRA", "EUR"),
    "IE00B296QM64": ("ISDU", "LSE", "USD"),
    "IE000X9FTI22": ("HIWS", "PA", "EUR"),
}
MAX_BYTES = 500_000
LEDGER = "etf_identity_probe.sqlite"
MATCH = "IDENTITE_CORRESPONDANTE"
NO_MATCH = "CORRESPONDANCE_NON_ETABLIE"
AMBIGUOUS = "CORRESPONDANCE_AMBIGUE"
FAILED = "REPONSE_REFUSEE_OU_INDISPONIBLE"
NOT_ATTEMPTED = "NON_SOLLICITE"
ALREADY = "LOT_DEJA_TENTE_UTC"


def request_url(isin, key):
    if isin not in TARGETS or not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._-]{8,128}", key):
        raise DataError("Paramètres hors périmètre")
    return "https://eodhd.com/api/search/" + isin + "?" + urllib.parse.urlencode(
        {"api_token": key, "fmt": "json", "type": "etf", "exchange": TARGETS[isin][1], "limit": 50}
    )


def parse_identity(body, isin):
    if isin not in TARGETS or not isinstance(body, bytes) or len(body) > MAX_BYTES:
        raise DataError("Réponse hors périmètre")
    rows = strict_json(body)
    if not isinstance(rows, list) or len(rows) > 50 or any(not isinstance(r, dict) for r in rows):
        raise DataError("Réponse non reconnue")
    ticker, venue, currency = TARGETS[isin]
    matches = [
        r for r in rows if r.get("ISIN") == isin and r.get("Code") == ticker
        and r.get("Exchange") == venue and r.get("Currency") == currency and r.get("Type") == "ETF"
    ]
    return MATCH if len(matches) == 1 else AMBIGUOUS if len(matches) > 1 else NO_MATCH


def fetch_identity(isin, key, opener=None):
    """Fixed HTTPS host; vendor documents query token; never print URLs/errors/values."""
    url = request_url(isin, key)
    opener = opener or urllib.request.build_opener(NoRedirect())
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity",
                                                   "User-Agent": "HalalQuantAI/0.7.3 personal research"})
        with opener.open(req, timeout=15) as response:
            if response.status != 200 or response.geturl() != url:
                raise DataError("Réponse refusée")
            body = response.read(MAX_BYTES + 1)
        if key.encode() in body:
            raise DataError("Réponse refusée")
        return parse_identity(body, isin)
    except (OSError, ValueError, TypeError, RecursionError, urllib.error.URLError, DataError):
        # Original errors can contain the keyed URL. No traceback or exception chaining.
        raise DataError(FAILED) from None


def reserve_batch(path):
    stamp = datetime.now(timezone.utc).date().isoformat()
    # Reserve the entire three-request batch before networking; a crash consumes the batch.
    with sqlite3.connect(Path(path), timeout=10) as c:
        c.execute("CREATE TABLE IF NOT EXISTS batches(utc_day TEXT PRIMARY KEY)")
        c.execute("BEGIN IMMEDIATE")
        changed = c.execute("INSERT OR IGNORE INTO batches VALUES(?)", (stamp,)).rowcount
    return changed == 1


def run_batch(path, key, *, authorized=False, retrieve=fetch_identity):
    if authorized is not True:
        raise DataError("Autorisation explicite requise")
    request_url(next(iter(TARGETS)), key)  # validate before reservation
    states = dict.fromkeys(TARGETS, NOT_ATTEMPTED)
    if not reserve_batch(path):
        return dict.fromkeys(TARGETS, ALREADY)
    for isin in TARGETS:
        try:
            status = retrieve(isin, key)
            if status not in (MATCH, NO_MATCH, AMBIGUOUS):
                raise DataError(FAILED)
            states[isin] = status
        except (DataError, OSError, ValueError, TypeError):
            states[isin] = FAILED
            break
    return states


def interactive(store):
    print("\nTEST EODHD — identités ETF uniquement, 3 recherches maximum par jour UTC.")
    print("Aucun cours téléchargé via l'API historique, aucun ordre, aucun résultat fournisseur archivé.")
    print("Plan Free Starter 0 $, usage propre et non professionnel, aucun paiement ni partage.")
    print("Vérifiez votre offre, les droits et au moins 3 appels gratuits disponibles.")
    if input("Confirmer ces conditions et autoriser les trois recherches HTTPS ? [oui/N] : ").strip().lower() != "oui":
        return
    try:
        key = secret("EODHD")
        try:
            results = run_batch(store.path.parent / LEDGER, key, authorized=True)
        finally:
            del key
    except (ProbeError, DataError, sqlite3.Error, OSError, ValueError):
        print("Test interrompu ; configuration ou registre à vérifier. Aucun détail sensible affiché.")
        return
    print("\nEODHD — RÉSUMÉ TECHNIQUE À PARTAGER (sans valeur ni réponse fournisseur)")
    for isin, status in results.items():
        print(isin, "|", status)
    print("Correspondances exactes :", sum(x == MATCH for x in results.values()), "/ 3")
    print("Aucune qualification de prix ni autorisation de marché.")
