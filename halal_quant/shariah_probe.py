"""One-off, local-only evaluation. No trading, no writes to the project DB.
Only daily request reservations (provider/ticker/date) persist in this folder.
Never print credentials, response JSON, names, ratios, URLs from responses, or errors.
"""
from __future__ import annotations
import getpass
import json
import re
import sqlite3
import ssl
import socket
import urllib.request
import urllib.error
import warnings
from datetime import datetime, timezone, date
from pathlib import Path
from dataclasses import dataclass

TICKERS=("AAPL","AMD","MSFT","NVDA")
TARGETS={"AKINDA":"https://b2b-api.akinda.io/api/v1/compliance/",
         "HALAL_TERMINAL":"https://api.halalterminal.com/api/result/"}
MAX_BYTES=2_000_000
# Cached endpoint (one token each according to HT OpenAPI). No POST, no billing/checkouts.
class ProbeError(Exception):
    pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def target(provider,ticker):
    if provider not in TARGETS or ticker not in TICKERS:raise ProbeError("HORS_PERIMETRE")
    return TARGETS[provider]+ticker
def key_ok(key):
    return isinstance(key,str) and 8<=len(key)<=512 and key.isascii() and all(33<=ord(c)<=126 for c in key)
def today():
    return datetime.now(timezone.utc).date().isoformat()
def reserve(path,provider,ticker,day=None):
    target(provider,ticker)
    d=day or today()
    if date.fromisoformat(d).isoformat()!=d:raise ProbeError("DATE_INVALIDE")
    with sqlite3.connect(path,timeout=10) as c:
        c.execute("CREATE TABLE IF NOT EXISTS reservations (provider TEXT NOT NULL,ticker TEXT NOT NULL,utc_day TEXT NOT NULL,PRIMARY KEY(provider,ticker,utc_day))")
        c.execute("BEGIN IMMEDIATE")
        changed=c.execute("INSERT OR IGNORE INTO reservations VALUES(?,?,?)",(provider,ticker,d)).rowcount
    return changed==1
def reserve_batch(path,provider,day=None):
    if provider not in TARGETS:raise ProbeError("HORS_PERIMETRE")
    d=day or today()
    if date.fromisoformat(d).isoformat()!=d:raise ProbeError("DATE_INVALIDE")
    with sqlite3.connect(path,timeout=10) as c:
        c.execute("CREATE TABLE IF NOT EXISTS batches (provider TEXT NOT NULL,utc_day TEXT NOT NULL,PRIMARY KEY(provider,utc_day))")
        c.execute("BEGIN IMMEDIATE")
        changed=c.execute("INSERT OR IGNORE INTO batches VALUES(?,?)",(provider,d)).rowcount
    return changed==1

def strict_load(body):
    def pairs(xs):
        result={}
        for k,v in xs:
            if k in result:raise ProbeError("JSON_AMBIGU")
            result[k]=v
        return result
    def bad(_):raise ProbeError("JSON_INVALIDE")
    if len(body)>MAX_BYTES:raise ProbeError("REPONSE_TROP_GRANDE")
    try:d=json.loads(body.decode("utf-8-sig"),object_pairs_hook=pairs,parse_constant=bad)
    except (ValueError,UnicodeError,RecursionError):raise ProbeError("JSON_INVALIDE") from None
    if not isinstance(d,dict):raise ProbeError("FORMAT_INCONNU")
    return d

def date_info(value,as_of=None):
    """Return date-state and age in UTC calendar days. Never substitute receipt time."""
    if value is None:return "ABSENTE",None
    if not isinstance(value,str):return "INVALIDE",None
    stamp=as_of or datetime.now(timezone.utc)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
            d=date.fromisoformat(value)
        else:
            t=datetime.fromisoformat(value.replace("Z","+00:00"))
            if t.tzinfo is None:return "INVALIDE",None
            t=t.astimezone(timezone.utc)
            if t>stamp:return "FUTURE",None
            d=t.date()
        age=(stamp.date()-d).days
        return ("FUTURE",None) if age<0 else ("PRESENTE",age)
    except (ValueError,OverflowError):return "INVALIDE",None

def date_state(value):
    return date_info(value)[0]

DATE_SHAPES=("ABSENT","NULL","BOOLEEN","NUMERIQUE","NON_TEXTUEL","VIDE","ESPACES_EXTERIEURS",
             "DATE_ISO","DATE_NON_ISO","HORODATAGE_AVEC_FUSEAU","HORODATAGE_SANS_FUSEAU","TEXTE_AUTRE")

def date_shape(d,key):
    """Fixed format categories only. No raw date, length, or sample leaves memory."""
    if key not in d:return "ABSENT"
    value=d[key]
    if value is None:return "NULL"
    if isinstance(value,bool):return "BOOLEEN"
    if isinstance(value,(int,float)):return "NUMERIQUE"
    if not isinstance(value,str):return "NON_TEXTUEL"
    if not value.strip():return "VIDE"
    if value!=value.strip():return "ESPACES_EXTERIEURS"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):return "DATE_ISO"
    if re.fullmatch(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|\d{4}[/\.]\d{1,2}[/\.]\d{1,2}",value):return "DATE_NON_ISO"
    if re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}",value):
        try:
            t=datetime.fromisoformat(value.replace("Z","+00:00"))
            return "HORODATAGE_SANS_FUSEAU" if t.tzinfo is None else "HORODATAGE_AVEC_FUSEAU"
        except (ValueError,OverflowError):pass
    return "TEXTE_AUTRE"

@dataclass(frozen=True)
class Result:
    diagnostic:str
    status:str="INCONNU"
    date:str="ABSENTE"
    detailed:bool=False
    basis:str="NON_RENSEIGNEE"
    alternate:bool=False
    purification_present:bool=False
    stale:str="NON_RENSEIGNE"
    # This is only an observation. Neither a matching ticker nor a reported verdict
    # qualifies exchange identity, religious compliance, market execution or purchase.
    eligible:bool=False
    age_days:int|None=None
    updated_date:str="ABSENTE"
    scan_shape:str="ABSENT"
    update_shape:str="ABSENT"

AK_STATUS={"HALAL":"CONFORME_DECLARE","NOT HALAL":"NON_CONFORME_DECLARE",
           "DOUBTFUL":"DOUTEUX_DECLARE","ERROR_DATA":"DONNEES_INSUFFISANTES",
           "INCOMPLETE_DATA":"DONNEES_INSUFFISANTES","NOT_QUALIFIED":"DONNEES_INSUFFISANTES",
           "Not qualified":"DONNEES_INSUFFISANTES"}
DISP={"compliant":"CONFORME_DECLARE","non_compliant":"NON_CONFORME_DECLARE",
      "questionable":"DOUTEUX_DECLARE","insufficient_data":"DONNEES_INSUFFISANTES"}
def parse_akinda(body,ticker):
    d=strict_load(body)
    if d.get("ticker")!=ticker:raise ProbeError("TICKER_NON_CONFIRME")
    v=d.get("halal_status")
    if not isinstance(v,str) or v not in AK_STATUS:raise ProbeError("STATUT_AKINDA_INCONNU")
    # Prefer last_scanned if present; never confuse receipt time with provider scan date.
    scan,age=date_info(d.get("last_scanned"))
    update=date_state(d.get("last_updated"))
    return Result("FORMAT_RECONNU",AK_STATUS[v],scan,age_days=age,updated_date=update,
                  scan_shape=date_shape(d,"last_scanned"),update_shape=date_shape(d,"last_updated"))
def named_aa(mapping):
    if not isinstance(mapping,dict):return False,None
    if "AAOIFI" in mapping and "aaoifi" in mapping:
        raise ProbeError("AAOIFI_AMBIGU")
    for k in ("AAOIFI","aaoifi"):
        if k in mapping:return True,mapping[k]
    return False,None
def checked_flag(value):
    if value is None:return None
    if type(value) is not bool:raise ProbeError("DRAPEAU_AAOIFI_INVALIDE")
    return value
def parse_ht(body,ticker):
    d=strict_load(body)
    if d.get("symbol")!=ticker:raise ProbeError("TICKER_NON_CONFIRME")
    # Never substitute the global verdict or other rulebooks for the AAOIFI verdict.
    flags=[]
    if "aaoifi_compliant" in d:flags.append(checked_flag(d["aaoifi_compliant"]))
    found,flag=named_aa(d.get("methodology_summary"))
    if found:flags.append(checked_flag(flag))
    detailed,entry=named_aa(d.get("by_methodology"))
    status=None;basis="NON_RENSEIGNEE";alternate=False
    if detailed:
        if not isinstance(entry,dict):raise ProbeError("AAOIFI_DETAIL_INVALIDE")
        if "is_compliant" in entry:flags.append(checked_flag(entry["is_compliant"]))
        disposition=entry.get("disposition")
        if disposition is not None:
            if not isinstance(disposition,str) or disposition not in DISP:raise ProbeError("DISPOSITION_AAOIFI_INCONNUE")
            status=DISP[disposition]
        b=entry.get("basis")
        if b=="market_cap":basis="CAPITALISATION"
        elif b=="total_assets":basis="TOTAL_ACTIFS"
        elif b is not None:basis="AUTRE_OU_INCONNUE"
        alternate=entry.get("bases_disagree") is True or entry.get("mc_trailing_disagrees") is True
    if not flags and status is None:raise ProbeError("AAOIFI_ABSENT")
    if len(set(flags))>1:raise ProbeError("AAOIFI_CONTRADICTOIRE")
    if flags:
        f=flags[0]
        if status is not None:
            expect={"CONFORME_DECLARE":True,"DOUTEUX_DECLARE":True,"NON_CONFORME_DECLARE":False,
                    "DONNEES_INSUFFISANTES":None}[status]
            if f is not expect:raise ProbeError("AAOIFI_CONTRADICTOIRE")
        else:status={True:"CONFORME_DECLARE",False:"NON_CONFORME_DECLARE",None:"DONNEES_INSUFFISANTES"}[f]
    # Do not expose a rate; we only note whether an explicit numerical field exists.
    pur=d.get("purification_rate")
    pur_present=type(pur) in (float,int) and 0<=pur<=100
    stale="OUI" if d.get("is_stale") is True else "NON_SIGNALE" if d.get("is_stale") is False else "NON_RENSEIGNE"
    dt,age=date_info(d.get("last_checked_at"))
    return Result("FORMAT_RECONNU",status,dt,detailed,basis,alternate,pur_present,stale,age_days=age)

def classify_http(code):
    if code in (401,403):return "ACCES_REFUSE"
    if code==404:return "NON_TROUVE"
    if code==429:return "QUOTA_OU_LIMITE"
    if 300<=code<400:return "REDIRECTION_REFUSEE"
    if 500<=code<600:return "ERREUR_SERVEUR"
    return "ERREUR_HTTP"
def classify_network(e):
    r=e.reason if isinstance(e,urllib.error.URLError) else e
    if isinstance(r,ssl.SSLError):return "TLS_ECHEC"
    if isinstance(r,socket.gaierror):return "DNS_ECHEC"
    if isinstance(r,TimeoutError):return "DELAI_DEPASSE"
    return "RESEAU_ECHEC"
def ht_plan(headers):
    plan=headers.get("X-Plan","").strip().lower()
    if plan!="free":raise ProbeError("PLAN_FREE_NON_CONFIRME")
    if headers.get("X-Tokens-Overage","").strip().lower() not in ("","false","0"):raise ProbeError("DEPASSEMENT_SIGNALE")
    remain=headers.get("X-RateLimit-Remaining","")
    return int(remain) if re.fullmatch(r"[0-9]{1,10}",remain) else None

def fetch(provider,ticker,key,opener=None):
    if not key_ok(key):raise ProbeError("CLE_FORMAT_INVALIDE")
    url=target(provider,ticker)
    # No redirect, no query-string key, no HTTP, no paid or write endpoints.
    if opener is None:opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    req=urllib.request.Request(url,method="GET",headers={"X-API-Key":key,"Accept":"application/json",
        "Accept-Encoding":"identity","User-Agent":"HalalQuantAI/ComplianceProbe-0.7.3"})
    try:
        with opener.open(req,timeout=25) as r:
            if r.geturl()!=url:raise ProbeError("REDIRECTION_REFUSEE")
            if r.status!=200:raise ProbeError(classify_http(r.status))
            remaining=ht_plan(r.headers) if provider=="HALAL_TERMINAL" else None
            if r.headers.get("Content-Encoding","identity").lower() not in ("","identity"):raise ProbeError("ENCODAGE_INATTENDU")
            body=r.read(MAX_BYTES+1)
            if key.encode("ascii") in body:raise ProbeError("REPONSE_SENSIBLE_REJETEE")
            return (parse_akinda(body,ticker) if provider=="AKINDA" else parse_ht(body,ticker)),remaining
    except urllib.error.HTTPError as e:raise ProbeError(classify_http(e.code)) from None
    except (urllib.error.URLError,TimeoutError,OSError) as e:raise ProbeError(classify_network(e)) from None

def confirm(prompt):
    return input(prompt+" [oui/N] : ").strip().lower()=="oui"
def secret(provider):
    with warnings.catch_warnings():
        warnings.simplefilter("error",getpass.GetPassWarning)
        try:v=getpass.getpass(provider+" : coller la cle API (saisie masquee), puis Entree : ").strip()
        except getpass.GetPassWarning:raise ProbeError("SAISIE_MASQUEE_INDISPONIBLE") from None
    if not key_ok(v):raise ProbeError("CLE_FORMAT_INVALIDE")
    return v
def run_provider(provider,key,db,*,retrieve=fetch,progress=print):
    """Stop the provider on any error or unverified HT quota; reserve before request."""
    results={};states={}
    if not reserve_batch(db,provider):return results,dict.fromkeys(TICKERS,"LOT_DEJA_TENTE_UTC")
    for t in TICKERS:
        if not reserve(db,provider,t):
            states[t]="DEJA_TENTE_UTC";continue
        progress(provider+" | "+t+" | requete en cours...",flush=True)
        try:
            r,remaining=retrieve(provider,t,key)
        except ProbeError as e:
            # Only errors generated by our own parser/transport are used; never print exception text.
            code=e.args[0] if e.args and e.args[0] in DIAGNOSTICS else "ECHEC_NON_DETAILLE"
            states[t]=code;break
        except Exception:
            states[t]="ECHEC_NON_DETAILLE";break
        results[t]=r;states[t]="FORMAT_RECONNU"
        if provider=="HALAL_TERMINAL" and (remaining is None or remaining<1):
            # One token per cached read. Stop on missing remaining quota as well.
            states[t]="FORMAT_RECONNU_QUOTA_NON_CONFIRME_OU_EPUISE";break
    for t in TICKERS:states.setdefault(t,"NON_TESTE")
    return results,states
DIAGNOSTICS=frozenset("""HORS_PERIMETRE DATE_INVALIDE JSON_AMBIGU REPONSE_TROP_GRANDE JSON_INVALIDE FORMAT_INCONNU TICKER_NON_CONFIRME STATUT_AKINDA_INCONNU AAOIFI_AMBIGU DRAPEAU_AAOIFI_INVALIDE AAOIFI_DETAIL_INVALIDE DISPOSITION_AAOIFI_INCONNUE AAOIFI_ABSENT AAOIFI_CONTRADICTOIRE ACCES_REFUSE NON_TROUVE QUOTA_OU_LIMITE REDIRECTION_REFUSEE ERREUR_SERVEUR ERREUR_HTTP TLS_ECHEC DNS_ECHEC DELAI_DEPASSE RESEAU_ECHEC PLAN_FREE_NON_CONFIRME DEPASSEMENT_SIGNALE CLE_FORMAT_INVALIDE ENCODAGE_INATTENDU REPONSE_SENSIBLE_REJETEE SAISIE_MASQUEE_INDISPONIBLE""".split())
def show_summary(all_results,all_states):
    print("\n"+("="*66))
    print("DIAGNOSTIC TECHNIQUE - RESUME A PARTAGER")
    print("Aucun statut individuel ni valeur fournisseur ci-dessous.")
    for p in TARGETS:
        states=all_states.get(p)
        if states is None:print(p+" : NON ACTIVE");continue
        rs=all_results[p]
        print(p+" : "+str(len(rs))+"/4 reponses au format reconnu")
        for t in TICKERS:print("  "+t+" : "+states[t])
        print("  Dates de screening lisibles :",sum(r.date=="PRESENTE" for r in rs.values()),"/",len(rs))
        print("  Dates absentes / invalides / futures :",*[sum(r.date==v for r in rs.values()) for v in ("ABSENTE","INVALIDE","FUTURE")])
        print("  Dates de screening anciennes (> 7 jours) :",sum(r.age_days is not None and r.age_days>7 for r in rs.values()))
        if p=="AKINDA":
            print("  Dates de mise a jour lisibles (distinctes du screening) :",sum(r.updated_date=="PRESENTE" for r in rs.values()),"/",len(rs))
            for label,field in (("screening","scan_shape"),("mise a jour","update_shape")):
                counts={shape:sum(getattr(r,field)==shape for r in rs.values()) for shape in DATE_SHAPES}
                print("  Formats de date ("+label+") :",", ".join(f"{shape}={n}" for shape,n in counts.items() if n) or "AUCUNE_REPONSE")
        if p=="HALAL_TERMINAL":
            print("  Bloc AAOIFI detaille present :",sum(r.detailed for r in rs.values()),"/",len(rs))
            print("  Champ de purification numerique present :",sum(r.purification_present for r in rs.values()),"/",len(rs))
    a=all_results.get("AKINDA",{});h=all_results.get("HALAL_TERMINAL",{})
    compared=[(a[t].status,h[t].status) for t in TICKERS if t in a and t in h and a[t].status in ("CONFORME_DECLARE","NON_CONFORME_DECLARE","DOUTEUX_DECLARE") and h[t].status in ("CONFORME_DECLARE","NON_CONFORME_DECLARE","DOUTEUX_DECLARE")]
    print("Comparaisons indicatives possibles :",len(compared),"/4")
    print("Divergences de statut :",sum(x!=y for x,y in compared))
    print("Aucune autorisation de marche. Aucun rapport ni cle conserve.")
    print("="*66)

