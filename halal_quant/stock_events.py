"""Opt-in stock event observations using the free EODHD window.
Never qualify price histories, fill missing events, or publish supplier data.
"""
from contextlib import closing
from datetime import datetime, timezone
from decimal import DecimalException
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request

from .calendar_check import check_calendar
from .data import DataError, iso_time, strict_json
from .etf_events import KINDS, READY, CALENDAR_REVIEW, event_dates_for_window
from .etf_history import MAX_BYTES, QUOTA, FAILED, INVALID, STORAGE_ERROR, window
from .etf_history_audit import utc_day
from .etf_probe import MATCH, NO_MATCH, AMBIGUOUS, NOT_ATTEMPTED, ALREADY
from .market_quality import WARMUP
from .prospective import PILOT, ProspectiveStore
from .providers import NoRedirect
from .shariah_probe import secret, ProbeError
from .stock_history_audit import _snapshot

DB = "stock_events_private.sqlite"
MAPPING_LEDGER = "stock_mapping_probe.sqlite"
MAPPING_SCHEMA = "CREATE TABLE IF NOT EXISTS batches(utc_day TEXT PRIMARY KEY);"
# US is EODHD's exchange code, not a proof of the specific Nasdaq MIC.
ISINS = {
    "XNAS:AAPL": "US0378331005", "XNAS:AMD": "US0079031078",
    "XNAS:MSFT": "US5949181045", "XNAS:NVDA": "US67066G1040",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS batches(utc_day TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS stock_events (
    utc_day TEXT NOT NULL REFERENCES batches(utc_day), instrument TEXT NOT NULL,
    isin TEXT NOT NULL, symbol TEXT NOT NULL, kind TEXT NOT NULL,
    requested_from TEXT NOT NULL, requested_to TEXT NOT NULL,
    price_record_sha TEXT NOT NULL, captured_at TEXT NOT NULL,
    body_sha256 TEXT NOT NULL, body BLOB NOT NULL,
    PRIMARY KEY (utc_day, instrument, kind)
);
"""


def windows(path, now):
    """Derive exact intersection with the free year from verified local histories.
    Older sessions remain outside the scope; no new quote calls or fallback.
    """
    stamp = iso_time(now.isoformat())
    free_start, free_end = window(now.date())
    path = Path(path)
    if not path.is_file():
        raise DataError("Historiques absents")
    result = {}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                raise DataError("Intégrité non établie")
            ProspectiveStore.verify(conn)
            for i in PILOT:
                row = conn.execute("""SELECT a.url,a.started_at,c.finished_at,c.status,c.body,c.detail,c.record_sha
                                      FROM attempts a LEFT JOIN captures c ON a.id=c.attempt_id
                                      WHERE a.source='TWELVE' AND a.instrument=? AND a.started_at<=?
                                      ORDER BY a.started_at DESC LIMIT 1""",(i,stamp)).fetchone()
                if row is None:
                    raise DataError("Capture absente")
                _, dates, _ = _snapshot(row,i,stamp)
                if len(dates)<WARMUP or check_calendar(dates,row["finished_at"])["status"]!="SCHEDULE_MATCH":
                    raise DataError("Historique non concordant")
                # Bound from/to even if the historical window has >365 calendar days.
                covered = {d for d in dates if free_start<=utc_day(d)<=free_end}
                if not covered:
                    raise DataError("Période gratuite sans séance commune")
                result[i] = {"start":utc_day(min(covered)), "end":utc_day(max(covered)),
                             "covered":covered, "outside":len(dates)-len(covered),
                             "record_sha":row["record_sha"], "capture_day":row["started_at"][:10]}
        if len({v["capture_day"] for v in result.values()})!=1:
            raise DataError("Jours de capture différents")
        return result
    except (sqlite3.Error, OSError, DataError, TypeError, KeyError, ValueError,
            DecimalException, OverflowError, RecursionError):
        raise DataError("Historiques actions non exploitables pour ce diagnostic") from None


def request_url(i, key, *, kind=None, start=None, end=None, lookup="ISIN"):
    if i not in ISINS or not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9._-]{8,128}",key):
        raise DataError(INVALID)
    params = {"api_token":key,"fmt":"json"}
    if kind is None:
        if lookup not in ("ISIN","SYMBOLE"):
            raise DataError(INVALID)
        params.update(type="stock",exchange="US",limit=50)
        path = "search/"+(ISINS[i] if lookup=="ISIN" else i.split(":")[1])
    else:
        if lookup!="ISIN" or kind not in KINDS or start is None or end is None or start>end or (end-start).days>=365:
            raise DataError(INVALID)
        params.update({"from":start.isoformat(),"to":end.isoformat()})
        path = KINDS[kind]+"/"+i.split(":")[1]+".US"
    return "https://eodhd.com/api/"+path+"?"+urllib.parse.urlencode(params)


def identity_diagnostic(body, i):
    """Return only status, fixed reason codes and eligibility for the separate mapping endpoint.

    Never report row values, response excerpts, dates, prices or missing-field values.
    Only a missing ISIN in an otherwise exact row permits a mapping lookup.
    """
    if i not in ISINS or not isinstance(body,bytes) or len(body)>MAX_BYTES:
        raise DataError(INVALID)
    try:
        rows = strict_json(body)
        if not isinstance(rows,list) or len(rows)>50 or any(not isinstance(r,dict) for r in rows):
            raise DataError(INVALID)
        if not rows:
            return NO_MATCH,("RECHERCHE_VIDE",),False
        if len(rows)==50:
            # Search reached the requested limit: uniqueness is not established.
            return AMBIGUOUS,("LIMITE_RESULTATS_ATTEINTE",),False
        ticker = i.split(":")[1]
        # Even two rows with different ISINs on the same vendor symbol are unsafe.
        candidates = [r for r in rows if r.get("Code")==ticker and r.get("Exchange")=="US"]
        if len(candidates)>1:
            return AMBIGUOUS,("PLUSIEURS_LIGNES_SYMBOLE_US",),False
        if not candidates:
            # The same ISIN in US but another ticker is a conflicting identity,
            # not evidence that the desired symbol is merely missing.
            if any(r.get("Exchange")=="US" and r.get("ISIN")==ISINS[i]
                   and r.get("Code") not in (None,"",ticker) for r in rows):
                return NO_MATCH,("ISIN_US_AVEC_AUTRE_SYMBOLE",),False
            return NO_MATCH,("COTATION_SYMBOLE_US_NON_RETROUVEE",),False
        if any(r.get("ISIN")==ISINS[i] and r.get("Exchange")=="US"
               and r.get("Code") not in (None,"",ticker) for r in rows):
            return AMBIGUOUS,("ISIN_US_AVEC_AUTRE_SYMBOLE",),False
        row = candidates[0]
        expected = {"ISIN":ISINS[i],"Currency":"USD","Type":"Common Stock","isPrimary":True}
        labels = {"ISIN":"ISIN","Currency":"DEVISE","Type":"TYPE","isPrimary":"PRIMAIRE"}
        reasons = []
        contradictory = False
        for field,want in expected.items():
            value = row.get(field)
            label = labels[field]
            if value is None or value=="":
                reasons.append(label+"_NON_RENSEIGNE")
            elif field=="isPrimary" and value is not True:
                reasons.append("PRIMAIRE_NON_DECLARE" if value is False else "PRIMAIRE_FORMAT_NON_RECONNU")
                contradictory = True
            elif field!="isPrimary" and value!=want:
                reasons.append(label+"_NON_CORRESPONDANT")
                contradictory = True
        if reasons:
            return NO_MATCH,tuple(reasons),not contradictory and reasons==["ISIN_NON_RENSEIGNE"]
        return MATCH,("CHAMPS_EXACTS_PRIMAIRE_DECLARE",),False
    except (DataError,ValueError,TypeError,RecursionError):
        raise DataError(INVALID) from None


def parse_identity(body, i):
    return identity_diagnostic(body,i)[0]


def mapping_url(i,key):
    """Dedicated, documented mapping lookup by the exact vendor symbol."""
    request_url(i,key)  # fixed instrument and token format; no request
    return "https://eodhd.com/api/id-mapping?"+urllib.parse.urlencode({
        "filter[symbol]":i.split(":")[1]+".US","page[limit]":100,"page[offset]":0,
        "api_token":key,"fmt":"json",
    })


def mapping_diagnostic(body,i):
    """Strict single, complete mapping result, no raw identifiers in the diagnostic.

    The ISIN must be returned by ID Mapping itself. Optional CUSIP and CIK
    must not contradict known public identifiers if the provider supplies them.
    This endpoint does not attest currency, type, MIC or primary listing.
    """
    if i not in ISINS or not isinstance(body,bytes) or len(body)>MAX_BYTES:
        raise DataError(INVALID)
    try:
        obj=strict_json(body)
        if not isinstance(obj,dict):
            raise DataError(INVALID)
        meta,rows,links=obj["meta"],obj["data"],obj["links"]
        if not isinstance(meta,dict) or not isinstance(links,dict) or not isinstance(rows,list):
            raise DataError(INVALID)
        total,limit,offset=meta["total"],meta["limit"],meta["offset"]
        if (type(total) is not int or type(limit) is not int or type(offset) is not int
            or total<0 or not 1<=limit<=100 or offset!=0 or len(rows)>limit
            or any(not isinstance(r,dict) for r in rows)):
            raise DataError(INVALID)
        nxt=links["next"]
        if nxt is not None and (not isinstance(nxt,str) or not nxt):
            raise DataError(INVALID)
        if total>1 or len(rows)>1 or nxt is not None:
            return AMBIGUOUS,("MAPPING_MULTIPLE_OU_PAGINE",)
        if total!=len(rows):
            raise DataError(INVALID)
        if not rows:
            return NO_MATCH,("MAPPING_VIDE",)
        row=rows[0]
        reasons=[]
        for field,want,label in (("symbol",i.split(":")[1]+".US","SYMBOLE"),
                                 ("isin",ISINS[i],"ISIN")):
            value=row.get(field)
            if value is None or value=="":
                reasons.append("MAPPING_"+label+"_NON_RENSEIGNE")
            elif value!=want:
                reasons.append("MAPPING_"+label+"_NON_CORRESPONDANT")
        if reasons:
            return NO_MATCH,tuple(reasons)
        # CUSIP is the nine-character US national identifier embedded in the
        # expected ISIN. CIK belongs to the issuer, not the share class.
        cusip=row.get("cusip")
        cik=row.get("cik")
        if cusip not in (None,"") and cusip!=ISINS[i][2:-1]:
            reasons.append("MAPPING_CUSIP_NON_CORRESPONDANT")
        if cik not in (None,"") and (
                not isinstance(cik,str) or not re.fullmatch(r"[0-9]{1,10}",cik)
                or cik.zfill(10)!=PILOT[i]):
            reasons.append("MAPPING_CIK_NON_CORRESPONDANT")
        if reasons:
            return NO_MATCH,tuple(reasons)
        return MATCH,("MAPPING_SYMBOLE_ISIN_EXACTS",
                      "CUSIP_CORRESPONDANT" if cusip not in (None,"") else "CUSIP_NON_RENSEIGNE",
                      "CIK_CORRESPONDANT" if cik not in (None,"") else "CIK_NON_RENSEIGNE")
    except (DataError,ValueError,TypeError,KeyError,RecursionError):
        raise DataError(INVALID) from None


def fetch(url, key, opener=None):
    """Only fixed URLs from request_url or mapping_url; private token never in errors or archives."""
    opener = opener or urllib.request.build_opener(NoRedirect())
    try:
        req=urllib.request.Request(url,headers={"Accept":"application/json","Accept-Encoding":"identity",
                                              "User-Agent":"HalalQuantAI/0.7.3 personal research"})
        with opener.open(req,timeout=20) as res:
            if res.status!=200 or res.geturl()!=url:
                raise DataError(FAILED)
            if res.headers.get("Content-Encoding","identity").lower() not in ("","identity"):
                raise DataError(INVALID)
            raw=res.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES or key.encode("ascii") in raw:
            raise DataError(INVALID)
        return raw
    except urllib.error.HTTPError as exc:
        raise DataError(QUOTA if exc.code==429 else FAILED) from None
    except DataError:
        raise
    except (OSError,ValueError,TypeError,urllib.error.URLError):
        raise DataError(FAILED) from None


def already_reserved(path,today):
    """Read-only preflight; reserve() still handles concurrent attempts."""
    path=Path(path)
    if not path.is_file():
        return False
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
        return conn.execute("SELECT 1 FROM batches WHERE utc_day=?",(today.isoformat(),)).fetchone() is not None


def reserve(path,today,*,schema=SCHEMA):
    with closing(sqlite3.connect(path,timeout=10)) as conn,conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(schema)
        conn.execute("BEGIN IMMEDIATE")
        return conn.execute("INSERT OR IGNORE INTO batches VALUES(?)",(today.isoformat(),)).rowcount==1


def archive(path,i,kind,today,w,raw,when):
    with closing(sqlite3.connect(path,timeout=10)) as conn,conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("INSERT INTO stock_events VALUES(?,?,?,?,?,?,?,?,?,?,?)",(
            today.isoformat(),i,ISINS[i],i.split(":")[1]+".US",kind,w["start"].isoformat(),
            w["end"].isoformat(),w["record_sha"],iso_time(when.isoformat()),sha256(raw).hexdigest(),raw,
        ))


def bounded_request(url,key,retrieve,clock,today):
    if clock().date()!=today:
        raise DataError("JOUR_UTC_CHANGE")
    raw=retrieve(url,key)
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES or key.encode("ascii") in raw:
        raise DataError(INVALID)
    if clock().date()!=today:
        raise DataError("JOUR_UTC_CHANGE")
    return raw


def safe_reason(exc):
    code=exc.args[0] if isinstance(exc,DataError) and exc.args else None
    return code if code in (FAILED,QUOTA,INVALID,"JOUR_UTC_CHANGE") else FAILED


def run_mapping_probe(path,key,*,authorized=False,same_account=False,
                      retrieve=fetch,clock=lambda:datetime.now(timezone.utc)):
    """Separate mapping-only diagnostic, no price/event request or stored body."""
    if authorized is not True or same_account is not True:
        raise DataError("Autorisation et même compte requis")
    mapping_url(next(iter(ISINS)),key)
    today=clock().date()
    ids=dict.fromkeys(ISINS,NOT_ATTEMPTED)
    diagnostics={}
    if not reserve(path,today,schema=MAPPING_SCHEMA):
        return dict.fromkeys(ids,ALREADY),diagnostics
    for i in ids:
        try:
            body=bounded_request(mapping_url(i,key),key,retrieve,clock,today)
            ids[i],diagnostics[i]=mapping_diagnostic(body,i)
        except (DataError,OSError,ValueError,TypeError) as exc:
            ids[i]=safe_reason(exc)
            diagnostics[i]=(ids[i],)
            break
        if ids[i]!=MATCH:
            break
    return ids,diagnostics


def run_batch(path, history_path, key, *, authorized=False, same_account=False,
              allow_mapping=False, diagnostics=None, retrieve=fetch,
              clock=lambda:datetime.now(timezone.utc)):
    if authorized is not True or same_account is not True:
        raise DataError("Autorisation et même compte requis")
    request_url(next(iter(ISINS)),key)
    now=clock()
    today=now.date()
    ws=windows(history_path,now)
    ids=dict.fromkeys(ISINS,NOT_ATTEMPTED)
    events={(i,k):NOT_ATTEMPTED for i in ISINS for k in KINDS}
    outside={i:w["outside"] for i,w in ws.items()}
    if not reserve(path,today):
        return dict.fromkeys(ids,ALREADY),dict.fromkeys(events,ALREADY),outside

    def request(url):
        return bounded_request(url,key,retrieve,clock,today)

    # Search by symbol, not the two redundant search forms. If the sole
    # missing field is ISIN, demand exact evidence from the distinct ID Mapping
    # endpoint. No acceptance on symbol alone and no reuse of prior probe data.
    for i in ids:
        lookup="SYMBOLE"
        try:
            ids[i],reasons,may_map=identity_diagnostic(request(request_url(i,key,lookup=lookup)),i)
            if diagnostics is not None:
                diagnostics[i]=[(lookup,reasons)]
            if ids[i]==NO_MATCH and may_map and allow_mapping is True:
                lookup="MAPPING"
                ids[i],reasons=mapping_diagnostic(request(mapping_url(i,key)),i)
                if diagnostics is not None:
                    diagnostics[i].append((lookup,reasons))
        except (DataError,OSError,ValueError,TypeError) as exc:
            ids[i]=safe_reason(exc)
            if diagnostics is not None:
                diagnostics.setdefault(i,[]).append((lookup,(ids[i],)))
            break
        if ids[i]!=MATCH:
            break
    if not all(v==MATCH for v in ids.values()):
        return ids,events,outside

    for i,k in events:
        try:
            w=ws[i]
            raw=request(request_url(i,key,kind=k,start=w["start"],end=w["end"]))
            dates=event_dates_for_window(raw,k,w["start"],w["end"])
            when=clock()
            if when.date()!=today:
                raise DataError("JOUR_UTC_CHANGE")
            archive(path,i,k,today,w,raw,when)
            events[i,k]=READY if dates<=w["covered"] else CALENDAR_REVIEW
        except sqlite3.Error:
            events[i,k]=STORAGE_ERROR
            break
        except (DataError,OSError,ValueError,TypeError) as exc:
            events[i,k]=safe_reason(exc)
            break
    return ids,events,outside


def interactive(store):
    try:
        windows(store.path,datetime.now(timezone.utc))
    except DataError:
        print("Quatre historiques actions de 253 séances au moins, concordants à la capture, requis. Voir option 15.")
        return
    try:
        if already_reserved(store.path.parent/DB,datetime.now(timezone.utc).date()):
            print("Lot actions déjà tenté aujourd'hui UTC. Attendre le prochain jour UTC ; aucune clé ni requête.")
            return
    except (sqlite3.Error,OSError,ValueError):
        print("Registre d'appels non vérifiable ; aucune requête.")
        return
    print("\nEODHD — ÉVÉNEMENTS ACTIONS : OBSERVATION PRIVÉE")
    print("Maximum 16 appels : 4 recherches par symbole, jusqu'à 4 ID Mapping si seul l'ISIN manque, puis 8 événements.")
    print("Un ISIN absent exige une correspondance exacte de l'API ID Mapping ; aucun champ contradictoire ou autre manque accepté.")
    print("Fenêtre limitée aux séances archivées dans les 365 derniers jours UTC, hors aujourd'hui.")
    print("L'historique antérieur reste non couvert. Aucun renouvellement automatique.")
    print("Même compte EODHD gratuit, usage personnel, archivage local autorisé, au moins 16 appels gratuits disponibles.")
    print("Réponses privées dans runtime/stock_events_private.sqlite ; ne pas partager la base.")
    if input("Confirmer ces conditions et autoriser les requêtes HTTPS (aucun paiement) ? [oui/N] : ").strip().lower()!="oui":
        return
    try:
        key=secret("EODHD")
        try:
            diagnostics={}
            ids,events,outside=run_batch(store.path.parent/DB,store.path,key,authorized=True,same_account=True,
                                        allow_mapping=True,diagnostics=diagnostics)
        finally:
            del key
    except (ProbeError,DataError,sqlite3.Error,OSError,ValueError):
        print("Collecte interrompue ; vérifier historique et configuration. Aucun détail sensible affiché.")
        return
    print("\nEODHD — ACTIONS : RÉSUMÉ TECHNIQUE À PARTAGER")
    for i in ISINS:
        print(i,"| identité :",ids[i],"| distributions :",events[i,"DIVIDENDS"],"| fractionnements :",events[i,"SPLITS"])
        for lookup,reasons in diagnostics.get(i,[]):
            print("  Diagnostic",lookup,":"," / ".join(reasons))
        print("  Séances historiques hors fenêtre interrogée :",outside[i])
    print("Identités correspondantes :",sum(v==MATCH for v in ids.values()),"/ 4")
    print("Réponses archivées :",sum(v in (READY,CALENDAR_REVIEW) for v in events.values()),"/ 8")
    print("Une liste vide ne prouve pas l'absence d'événements ; couverture partielle ou non établie.")
    print("Aucun prix, montant, date fournisseur ou ordre ; aucune qualification ni autorisation de marché.")


def interactive_mapping(store):
    path=store.path.parent/MAPPING_LEDGER
    try:
        if already_reserved(path,datetime.now(timezone.utc).date()):
            print("Test ID Mapping déjà tenté aujourd'hui UTC ; aucune clé ni requête.")
            return
    except (sqlite3.Error,OSError,ValueError):
        print("Registre ID Mapping non vérifiable ; aucune requête.")
        return
    print("\nEODHD — TEST ID MAPPING ACTIONS (IDENTIFIANTS UNIQUEMENT)")
    print("Maximum 4 appels à un endpoint distinct ; aucun cours, distribution ou fractionnement.")
    print("Même compte EODHD gratuit, usage personnel, au moins 4 appels gratuits disponibles.")
    print("Aucun corps de réponse conservé ; le verrou du lot option 16 reste inchangé.")
    if input("Confirmer ces conditions et autoriser les requêtes HTTPS (aucun paiement) ? [oui/N] : ").strip().lower()!="oui":
        return
    try:
        key=secret("EODHD")
        try:
            ids,diagnostics=run_mapping_probe(path,key,authorized=True,same_account=True)
        finally:
            del key
    except (ProbeError,DataError,sqlite3.Error,OSError,ValueError):
        print("Test interrompu ; aucun détail sensible affiché.")
        return
    print("\nEODHD — ID MAPPING : RÉSUMÉ TECHNIQUE À PARTAGER")
    for i in ISINS:
        print(i,"|",ids[i])
        if i in diagnostics:
            print("  Diagnostic :"," / ".join(diagnostics[i]))
    print("Correspondances symbole/ISIN :",sum(v==MATCH for v in ids.values()),"/ 4")
    print("Ce test seul ne vérifie ni devise, ni type, ni ligne primaire, ni MIC ; aucune qualification ni collecte d'événements.")
