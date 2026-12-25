"""Read-only issuer announcement / SEC fact diagnostics; no provider-event proxy.

The catalogue is a small, manually sourced extract (CHANTIER_16...md).
The fiscal-period comparison is indicative: an issuer's own SEC filing is not
an independent certification of its announcement or shareholder payment.
"""
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal, DecimalException, localcontext
import json
from pathlib import Path
import re
import sqlite3

from .calendar_check import check_calendar
from .data import DataError, day, iso_time, strict_json
from .providers import MAX_BYTES
from .prospective import PILOT, ProspectiveStore, parse_sec
from .stock_history_audit import _snapshot

CATALOGUE_OBSERVED = "2026-12-25"
# These are bounded documentary comparison windows, NOT certified coverage.
# Full periods must be within them; no extrapolation from the record-date list.
WINDOW_START = "2026-01-01"
WINDOW_END = {"DECLARED": "2026-11-30", "CASH_PAID": "2026-12-24"}
TAGS = {"DECLARED": "CommonStockDividendsPerShareDeclared",
        "CASH_PAID": "CommonStockDividendsPerShareCashPaid"}
# Declaration, record, announced payment, explicit ex-date, USD/common share.
# NVIDIA announcement publication is deliberately NOT a declaration date.
ANNOUNCEMENTS = {
    "XNAS:AAPL": (
        ("2025-10-30","2025-11-10","2025-11-13",None,"0.26"),
        ("2026-01-29","2026-02-09","2026-02-12",None,"0.26"),
        ("2026-04-30","2026-05-11","2026-05-14",None,"0.27"),
        ("2026-07-30","2026-08-10","2026-08-13",None,"0.27"),
        ("2026-11-02","2026-11-12","2026-11-16",None,"0.27"),
    ),
    "XNAS:AMD": (),  # policy statement, not an exhaustive zero-event record
    "XNAS:MSFT": (
        ("2025-09-15","2025-11-20","2025-12-11","2025-11-20","0.91"),
        ("2025-12-02","2026-02-19","2026-03-12","2026-02-19","0.91"),
        ("2026-03-10","2026-05-21","2026-06-11","2026-05-21","0.91"),
        ("2026-06-10","2026-08-20","2026-09-10","2026-08-20","0.91"),
        ("2026-09-15","2026-11-19","2026-12-10","2026-11-19","0.98"),
    ),
    "XNAS:NVDA": (
        (None,"2025-12-04","2025-12-26",None,"0.01"),
        (None,"2026-03-11","2026-04-01",None,"0.01"),
        (None,"2026-06-04","2026-06-26",None,"0.25"),
        (None,"2026-09-10","2026-10-01",None,"0.25"),
        (None,"2026-12-02","2026-12-23",None,"0.25"),
    ),
}


def exact_json(raw):
    """Read decimals directly, never via binary float; reject duplicate keys."""
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_BYTES:
        raise DataError("Corps SEC invalide")
    def pairs(xs):
        result={}
        for k,v in xs:
            if k in result:
                raise DataError("Clé dupliquée")
            result[k]=v
        return result
    def bad(_):
        raise DataError("Constante invalide")
    return json.loads(raw,parse_float=Decimal,object_pairs_hook=pairs,parse_constant=bad)


def _amount(v):
    if type(v) not in (int,Decimal):
        raise DataError("Valeur non numérique")
    d=Decimal(v)
    if (not d.is_finite() or d<0 or len(d.as_tuple().digits)>40
        or not -14<=d.as_tuple().exponent<=14):
        raise DataError("Montant invalide")
    return d


def blank_concept(status):
    return {"status":status,"periods":0,"zero_periods":0,
            "exact":0,"different":0,"conflicting":0,"overlapping":0,
            "no_reference":0,"invalid_rows":0}


def compare_concept(gaap,i,kind,known):
    """Compare only complete 80–105-day periods, exact USD/shares and filings.

    Deduplicate identical reports; refuse conflicting vintages or overlapping
    periods. Never turn missing issuer events into zero. Do not select a latest
    revision over a contrary value. Dates and amounts stay in memory.
    """
    item=gaap.get(TAGS[kind])
    if item is None:
        return blank_concept("CONCEPT_ABSENT")
    if not isinstance(item,dict) or not isinstance(item.get("units"),dict):
        return blank_concept("CONCEPT_INVALIDE")
    rows=item["units"].get("USD/shares")
    if rows is None:
        return blank_concept("UNITE_NON_DISPONIBLE")
    if not isinstance(rows,list):
        return blank_concept("CONCEPT_INVALIDE")
    result=blank_concept("AUCUNE_PERIODE_COMPARABLE")
    groups={}
    for row in rows:
        try:
            if not isinstance(row,dict):
                raise DataError("Fait invalide")
            if row.get("form") not in ("10-K","10-Q","10-K/A","10-Q/A"):
                continue
            start,end,filed=(day(row.get(k)) for k in ("start","end","filed"))
            if not start<=end<=filed:
                raise DataError("Chronologie invalide")
            if filed>known[:10]:
                continue  # never compare a filing not known at capture
            if (start<WINDOW_START or end>WINDOW_END[kind] or
                not 80<=((date.fromisoformat(end)-date.fromisoformat(start)).days+1)<=105):
                continue
            if not isinstance(row.get("accn"),str) or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}",row["accn"]):
                raise DataError("Dépôt invalide")
            value=_amount(row.get("val"))
            groups.setdefault((start,end),set()).add(value)
        except (DataError,TypeError,ValueError,DecimalException,OverflowError):
            result["invalid_rows"]+=1

    # No claim of fiscal-quarter identity for 80–105 day windows: they are
    # diagnostic, independently reported periods. Refuse overlapping windows.
    periods=sorted(groups)
    result["periods"]=len(periods)
    index=0 if kind=="DECLARED" else 2
    for start,end in periods:
        values=groups[start,end]
        if len(values)!=1:
            result["conflicting"]+=1
            continue
        if any((start,end)!=(a,b) and start<=b and a<=end for a,b in periods):
            result["overlapping"]+=1
            continue
        value=next(iter(values))
        result["zero_periods"]+=int(value==0)
        refs=[Decimal(r[4]) for r in ANNOUNCEMENTS[i] if r[index] is not None and start<=r[index]<=end]
        if not refs:
            result["no_reference"]+=1
            continue
        with localcontext() as ctx:
            ctx.prec=80
            ref_total=sum(refs,Decimal(0))
        result["exact" if value==ref_total else "different"]+=1
    if result["invalid_rows"] or result["conflicting"] or result["overlapping"] or result["different"]:
        result["status"]="ECARTS_OU_AMBIGUITES_A_EXAMINER"
    elif result["exact"]:
        result["status"]="CONCORDANCE_INDICATIVE_PARTIELLE"
    elif result["periods"]:
        result["status"]="PERIODES_SANS_REFERENCE_COMPARABLE"
    return result


def _latest(conn,source,i,stamp):
    return conn.execute("""SELECT a.url,a.started_at,c.finished_at,c.status,c.body,c.detail
                           FROM attempts a LEFT JOIN captures c ON a.id=c.attempt_id
                           WHERE a.source=? AND a.instrument=? AND a.started_at<=?
                           ORDER BY a.started_at DESC LIMIT 1""",(source,i,stamp)).fetchone()


def _base(i):
    refs=ANNOUNCEMENTS[i]
    return {"instrument":i,"sec":"CAPTURE_ABSENTE","prices":"CAPTURE_ABSENTE",
            "announcements":len(refs),"declared_dates":sum(r[0] is not None for r in refs),
            "ex_dates":sum(r[3] is not None for r in refs),
            "ex_in_window":None,"ex_present":None,"ex_absent":None,"ex_outside":None,
            "concepts":{k:blank_concept("CAPTURE_ABSENTE") for k in TAGS},
            "qualified":False}


def _audit_one(conn,i,stamp):
    result=_base(i)
    row=_latest(conn,"SEC",i,stamp)
    if row is not None:
        try:
            if row["status"]!="SUCCESS" or not row["finished_at"] or row["finished_at"]>stamp:
                raise DataError("Capture non disponible")
            if parse_sec(row["body"],i,row["finished_at"])!=strict_json(row["detail"]):
                raise DataError("Métadonnées discordantes")
            data=exact_json(row["body"])
            gaap=data["facts"]["us-gaap"]
            result["concepts"]={k:compare_concept(gaap,i,k,row["finished_at"]) for k in TAGS}
            result["sec"]="CAPTURE_REVALIDEE"
        except (DataError,TypeError,KeyError,ValueError,DecimalException,OverflowError,RecursionError):
            result["sec"]="DERNIERE_CAPTURE_NON_RAPPROCHABLE"
            result["concepts"]={k:blank_concept(result["sec"]) for k in TAGS}
    row=_latest(conn,"TWELVE",i,stamp)
    if row is not None:
        try:
            _,dates,_=_snapshot(row,i,stamp)
            if check_calendar(dates,row["finished_at"])["status"]!="SCHEDULE_MATCH":
                raise DataError("Calendrier non concordant")
            result["prices"]="CALENDRIER_A_LA_CAPTURE_CONCORDANT"
            if result["ex_dates"]:
                known={r[3] for r in ANNOUNCEMENTS[i] if r[3] is not None}
                inside={d for d in known if min(dates)<=d<=max(dates)}
                result.update(ex_in_window=len(inside),ex_present=len(inside&set(dates)),
                              ex_absent=len(inside-set(dates)),ex_outside=len(known-inside))
        except (DataError,TypeError,KeyError,ValueError,DecimalException,OverflowError,RecursionError):
            result["prices"]="DERNIERE_CAPTURE_NON_RAPPROCHABLE"
    return result


def audit_stock_documents(path,*,as_of=None):
    """No writes, no external calls; latest attempts only, no raw data returned."""
    stamp=iso_time(as_of or datetime.now(timezone.utc).isoformat())
    def error(code):
        return [{**_base(i),"sec":code,"prices":code,
                 "concepts":{k:blank_concept(code) for k in TAGS}} for i in PILOT]
    if stamp[:10]<CATALOGUE_OBSERVED:
        reports=error("CATALOGUE_NON_ENCORE_OBSERVE")
        for r in reports:
            r.update(announcements=None,declared_dates=None,ex_dates=None)
        return reports
    path=Path(path)
    if not path.is_file():
        return error("BASE_ABSENTE")
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                return error("INTEGRITE_NON_ETABLIE")
            ProspectiveStore.verify(conn)
            return [_audit_one(conn,i,stamp) for i in PILOT]
    except (sqlite3.Error,OSError,DataError,ValueError,TypeError,KeyError,IndexError,
            DecimalException,OverflowError,RecursionError):
        return error("INTEGRITE_NON_ETABLIE")


def interactive(store):
    reports=audit_stock_documents(store.path)
    print("\nACTIONS — ANNONCES ÉMETTEURS / FAITS SEC : AUDIT HORS LIGNE")
    print("Références publiques datées ; aucun appel, aucune valeur ou date de capture affichée.")
    print("Périodes de 80 à 105 jours entièrement dans la fenêtre documentaire 2026 ; pas d'agrégat annuel.")
    for r in reports:
        print(r["instrument"],"| SEC :",r["sec"],"| prix :",r["prices"])
        print("  Annonces répertoriées / dates de déclaration / détachements explicites :",
              r["announcements"],"/",r["declared_dates"],"/",r["ex_dates"])
        for k,n in (("DECLARED","Déclarations"),("CASH_PAID","Versements annoncés vs SEC payé")):
            c=r["concepts"][k]
            print("  "+n+" :",c["status"])
            print("    Périodes / zéros explicites / correspondances / écarts / sans référence :",
                  c["periods"],"/",c["zero_periods"],"/",c["exact"],"/",c["different"],"/",c["no_reference"])
            print("    Périodes contradictoires / chevauchantes / lignes invalides :",
                  c["conflicting"],"/",c["overlapping"],"/",c["invalid_rows"])
        if r["ex_in_window"] is not None:
            print("  Détachements explicitement datés dans fenêtre prix / présents / absents / hors fenêtre :",
                 r["ex_in_window"],"/",r["ex_present"],"/",r["ex_absent"],"/",r["ex_outside"])
        else:
            print("  Détachements : comparaison non établie (date explicite ou historique manquant).")
    print("Captures SEC revalidées :",sum(r["sec"]=="CAPTURE_REVALIDEE" for r in reports),"/ 4")
    print("Les annonces et les dépôts SEC proviennent des mêmes émetteurs ; concordance non indépendante.")
    print("Montants annoncés ≠ versements effectifs ; dates d'enregistrement ≠ détachements.")
    print("Ni absence d'événements ni traitement des prix prouvés ; aucune qualification ni autorisation de marché.")
