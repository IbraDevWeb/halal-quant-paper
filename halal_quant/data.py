"""V0.3 evidence store. No trade authorisation, no brokerage, no certification."""
from __future__ import annotations
from datetime import datetime, date, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib, json, sqlite3, re
from urllib.parse import urlsplit

VERSION="0.3.0"
class DataError(ValueError): pass
# Registry is policy and provenance, not proof that all facts are accurate.
SOURCES={
 "SEC":{"hosts":["www.sec.gov","data.sec.gov"],"method":"SEC_EDGAR","access":"Official public reporting APIs; fair access","automation":"SEC_PUBLIC_API"},
 "ZOYA":{"hosts":["zoya.finance","help.zoya.finance","developer.zoya.finance"],"method":"AAOIFI_REPORTED","access":"Free consultation; live API paid; sandbox not market data","automation":"MANUAL_ONLY"},
 "MUSAFFA":{"hosts":["musaffa.com"],"method":"AAOIFI_REPORTED","access":"Limited free consultation; automated rights not established","automation":"MANUAL_ONLY"},
 "ISHARES":{"hosts":["www.ishares.com","www.blackrock.com"],"method":"FUND_PANEL_MSCI","access":"Official product documents; limited private documentary notes","automation":"MANUAL_ONLY"},
 "HSBC_AM":{"hosts":["www.assetmanagement.hsbc.co.uk"],"method":"FUND_MSCI","access":"Official product documents; limited private documentary notes","automation":"MANUAL_ONLY"},
 "MSCI":{"hosts":["www.msci.com"],"method":"MSCI_ISLAMIC","access":"Official methodology; constituent data licence not established","automation":"MANUAL_ONLY"},
 "ALPHA_VANTAGE":{"hosts":["www.alphavantage.co"],"method":"MARKET_DATA","access":"Key and plan required; free quota/endpoint limits","automation":"LOCAL_IMPORT_ONLY"},
 "FIXTURE":{"hosts":["fixture.invalid"],"method":"SYNTHETIC","access":"Synthetic software tests","automation":"FIXTURE_ONLY"},
}
SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS instruments(
 id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('STOCK','ETF','FIXTURE')),
 name TEXT NOT NULL, code TEXT NOT NULL, venue TEXT, currency TEXT NOT NULL,
 cik TEXT, identity_source TEXT NOT NULL REFERENCES sources(id), identity_url TEXT NOT NULL,
 CHECK(kind!='STOCK' OR (venue IS NOT NULL AND cik IS NOT NULL)));
CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY, policy_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS observations(
 id TEXT PRIMARY KEY, instrument_id TEXT NOT NULL REFERENCES instruments(id),
 source_id TEXT NOT NULL REFERENCES sources(id), kind TEXT NOT NULL,
 source_url TEXT NOT NULL, reported_on TEXT, known_at TEXT NOT NULL,
 payload_json TEXT NOT NULL, mode TEXT NOT NULL CHECK(mode IN ('RESEARCH','FIXTURE')),
 content_sha256 TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS obs_lookup ON observations(instrument_id,kind,source_id,known_at);
CREATE TABLE IF NOT EXISTS blobs(
 sha256 TEXT PRIMARY KEY, content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS fetches(
 id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id), instrument_id TEXT NOT NULL REFERENCES instruments(id),
 url TEXT NOT NULL, retrieved_at TEXT NOT NULL, mode TEXT NOT NULL,
 status TEXT NOT NULL, blob_sha256 TEXT REFERENCES blobs(sha256), detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS fetch_lookup ON fetches(instrument_id,url,mode,retrieved_at);
CREATE TABLE IF NOT EXISTS facts(
 id TEXT PRIMARY KEY, fetch_id TEXT NOT NULL REFERENCES fetches(id),
 instrument_id TEXT NOT NULL REFERENCES instruments(id),
 taxonomy TEXT NOT NULL, tag TEXT NOT NULL, unit TEXT NOT NULL,
 value_text TEXT NOT NULL, start_on TEXT, end_on TEXT NOT NULL, filed_on TEXT NOT NULL,
 accession TEXT NOT NULL, form TEXT NOT NULL, available_by TEXT NOT NULL,
 UNIQUE(fetch_id,taxonomy,tag,unit,start_on,end_on,filed_on,accession,value_text));
CREATE INDEX IF NOT EXISTS fact_lookup ON facts(instrument_id,tag,end_on,filed_on,available_by);
CREATE TABLE IF NOT EXISTS prices(
 id TEXT PRIMARY KEY, instrument_id TEXT NOT NULL REFERENCES instruments(id),
 source_id TEXT NOT NULL REFERENCES sources(id), mode TEXT NOT NULL, session_on TEXT NOT NULL,
 open_text TEXT NOT NULL, high_text TEXT NOT NULL, low_text TEXT NOT NULL, close_text TEXT NOT NULL,
 volume_text TEXT NOT NULL, currency TEXT, known_at TEXT NOT NULL,
 source_url TEXT NOT NULL, blob_sha256 TEXT NOT NULL REFERENCES blobs(sha256),
 UNIQUE(instrument_id,source_id,session_on,blob_sha256,mode));
CREATE INDEX IF NOT EXISTS price_lookup ON prices(instrument_id,session_on,known_at);
"""
# DDL append-only enforcement applies to these audit tables inside the app's DB.
AUDIT_TABLES=("instruments","observations","blobs","fetches","facts","prices")

def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):
    return hashlib.sha256(x if isinstance(x,bytes) else canonical(x).encode()).hexdigest()
def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")
def iso_time(x):
    if not isinstance(x,str): raise DataError("horodatage obligatoire")
    try:
        dt=datetime.fromisoformat(x.replace("Z","+00:00"))
        if dt.tzinfo is None: raise ValueError()
        return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError,OverflowError) as e: raise DataError("horodatage invalide") from e
def day(x):
    if not isinstance(x,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",x): raise DataError("date ISO requise")
    try: return date.fromisoformat(x).isoformat()
    except ValueError as e: raise DataError("date invalide") from e
def text(x,n=4000):
    if not isinstance(x,str) or not x.strip() or len(x)>n: raise DataError("texte absent/invalide")
    return x
def dec(x):
    if not isinstance(x,str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,39})(?:\.[0-9]{1,14})?",x):
        raise DataError("décimal textuel requis")
    try: return Decimal(x)
    except InvalidOperation as e: raise DataError("nombre invalide") from e
def source_url(source,url):
    if source not in SOURCES: raise DataError("source non qualifiée")
    p=urlsplit(text(url,2000))
    if p.scheme!="https" or p.hostname not in SOURCES[source]["hosts"] or p.port not in (None,443) or p.username or p.password:
        raise DataError("origine URL hors registre")
    return url
def mode_check(source,mode):
    if mode not in ("RESEARCH","FIXTURE") or ((source=="FIXTURE") != (mode=="FIXTURE")):
        raise DataError("modes réel documentaire et fictif séparés")
def date_known(d,k):
    if d and day(d)>k[:10]: raise DataError("date future relativement à la capture")
def strict_json(data):
    def pairs(xs):
        out={}
        for k,v in xs:
            if k in out: raise DataError("clés JSON dupliquées")
            out[k]=v
        return out
    def bad(v): raise DataError("constante JSON non valide")
    try: return json.loads(data,object_pairs_hook=pairs,parse_constant=bad)
    except (ValueError,UnicodeDecodeError) as e:
        if isinstance(e,DataError): raise
        raise DataError("JSON non valide") from e
def connect(path):
    c=sqlite3.connect(path)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript(SCHEMA)
    for t in AUDIT_TABLES:
        for verb in ("UPDATE","DELETE"):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS prevent_{verb.lower()}_{t} BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT,'audit append-only'); END")
    existing=c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if existing and existing[0]!=VERSION: raise DataError("version de schéma incompatible")
    c.execute("INSERT OR IGNORE INTO meta VALUES('schema_version',?)",(VERSION,))
    for k,v in SOURCES.items():
        c.execute("INSERT OR IGNORE INTO sources VALUES(?,?)",(k,canonical(v)))
    c.commit()
    return c
def isin_valid(s):
    if not isinstance(s,str) or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",s): return False
    d="".join(str(ord(x)-55) if x.isalpha() else x for x in s)
    total=sum((int(x)*2-9 if int(x)*2>9 else int(x)*2) if i%2 else int(x) for i,x in enumerate(reversed(d)))
    return total%10==0
def add_instrument(c,i):
    source=i["identity_source"]; kind=i["kind"]
    mode_check(source,"FIXTURE" if kind=="FIXTURE" else "RESEARCH")
    url=source_url(source,i["identity_url"])
    if kind=="STOCK":
        if source!="SEC" or not re.fullmatch(r"[A-Z0-9.\-]{1,10}",i["code"]) or i.get("venue")!="XNAS" or not re.fullmatch(r"\d{10}",i.get("cik","")) or i["id"]!="XNAS:"+i["code"] or i["currency"]!="USD":
            raise DataError("identité action ordinaire Nasdaq non établie dans le pilote")
    elif kind=="ETF":
        if source not in ("ISHARES","HSBC_AM") or not isin_valid(i["code"]) or i["id"]!="ISIN:"+i["code"]:
            raise DataError("ISIN/identité du fonds invalide")
    elif kind!="FIXTURE" or source!="FIXTURE": raise DataError("type hors pilote")
    if not re.fullmatch(r"[A-Z]{3}",i["currency"]): raise DataError("devise invalide")
    row=(text(i["id"],100),kind,text(i["name"],200),text(i["code"],50),i.get("venue"),i["currency"],i.get("cik"),source,url)
    old=c.execute("SELECT * FROM instruments WHERE id=?",(row[0],)).fetchone()
    if old and tuple(old)!=row: raise DataError("identité différente : révision contrôlée nécessaire")
    c.execute("INSERT OR IGNORE INTO instruments VALUES(?,?,?,?,?,?,?,?,?)",row)
def instrument(c,i):
    r=c.execute("SELECT * FROM instruments WHERE id=?",(i,)).fetchone()
    if not r: raise DataError("instrument inconnu")
    return r
def add_observation(c,o,*,captured_at):
    ins=instrument(c,o["instrument_id"]); source=o["source_id"]; kind=o["kind"];mode=o["mode"]
    mode_check(source,mode)
    if (ins["kind"]=="FIXTURE") != (mode=="FIXTURE"): raise DataError("instrument et mode divergents")
    url=source_url(source,o["source_url"])
    known=iso_time(captured_at)
    date_known(o.get("reported_on"),known)
    p=o["payload"]
    if not isinstance(p,dict): raise DataError("preuve structurée nécessaire")
    if kind=="SCREEN_STATUS":
        if source not in ("ZOYA","MUSAFFA","FIXTURE") or ins["kind"] not in ("STOCK","FIXTURE"): raise DataError("statut incompatible")
        if p.get("status") not in ("COMPLIANT","DOUBTFUL","NON_COMPLIANT","NOT_COVERED","CONFLICT") or p.get("methodology")!="AAOIFI_REPORTED":
            raise DataError("statut ou méthode non identifié")
        # No same ticker on a different instrument can be silently matched.
        if p.get("ticker")!=ins["code"]: raise DataError("ticker incongru")
        text(p.get("note"),1000)
    elif kind=="FUND_DOCUMENT":
        if source not in ("ISHARES","HSBC_AM") or ins["kind"]!="ETF" or p.get("isin")!=ins["code"]: raise DataError("dossier fonds incompatible")
        if p.get("document_type") not in ("KID","FACTSHEET","PROSPECTUS","PANEL_CERTIFICATE","PANEL_REPORT"): raise DataError("type document inconnu")
        if type(p.get("certificate_copy")) is not bool: raise DataError("certificat distinct du prospectus requis")
        if p["certificate_copy"] and p["document_type"]!="PANEL_CERTIFICATE": raise DataError("document non assimilable à un certificat")
        if p.get("certificate_copy"):
            text(p.get("signatory"),200); day(p.get("valid_through"))
            if not o.get("reported_on") or p["valid_through"]<o["reported_on"]: raise DataError("validité incohérente")
        if p.get("document_type")=="PANEL_REPORT":
            if p.get("signed_panel_report") is not True: raise DataError("rapport signé non établi")
            text(p.get("signatory"),400)
            start,end=day(p.get("covered_period_start")),day(p.get("covered_period_end"))
            if start>end or not o.get("reported_on") or end>o["reported_on"]: raise DataError("période d'avis incohérente")
        text(p.get("methodology"),100)
        text(p.get("note"),1000)
    elif kind=="FILING_EXCERPT":
        if source!="SEC" or ins["kind"]!="STOCK": raise DataError("rapport financier incompatible")
        if p.get("cik")!=ins["cik"]: raise DataError("CIK discordant")
        dec(p.get("value")); day(p.get("period_start")); day(p.get("period_end"))
        if p["period_start"]>p["period_end"] or p["period_end"]>known[:10] or not o.get("reported_on") or p["period_end"]>o["reported_on"]: raise DataError("période incohérente")
        for k in ("concept","unit","accession","note"): text(p.get(k),1000)
    else: raise DataError("nature de preuve inconnue")
    material={k:o.get(k) for k in ("instrument_id","source_id","kind","source_url","reported_on","payload","mode")}
    h=digest(material)
    old=c.execute("SELECT known_at FROM observations WHERE id=?",(h,)).fetchone()
    if old:
        # Keep the first known-at timestamp; a recent retrieval never renews reported date.
        return h,False
    c.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)",(h,ins["id"],source,kind,url,o.get("reported_on"),known,canonical(p),mode,h))
    return h,True
def import_bundle(c,bundle,*,captured_at=None):
    if not isinstance(bundle,dict) or not isinstance(bundle.get("instruments"),list) or not isinstance(bundle.get("observations"),list): raise DataError("bundle invalide")
    captured_at=iso_time(captured_at or now())
    with c:
        for i in bundle["instruments"]: add_instrument(c,i)
        count=sum(add_observation(c,o,captured_at=captured_at)[1] for o in bundle["observations"])
    return {"new_observations":count,"captured_at":captured_at}
def rows(c,i,kind,as_of):
    return c.execute("SELECT * FROM observations WHERE instrument_id=? AND kind=? AND known_at<=? AND mode='RESEARCH' ORDER BY known_at DESC,id",(i,kind,as_of)).fetchall()
def review(c,i,as_of=None):
    as_of=iso_time(as_of or now()); ins=instrument(c,i)
    result={"instrument_id":i,"name":ins["name"],"as_of":as_of,"version":VERSION,
            "purchase_simulated":False,"purchase_real":False,"observations":[]}
    if ins["kind"]=="STOCK":
        allrows=rows(c,i,"SCREEN_STATUS",as_of)
        active=[]
        for source in ("ZOYA","MUSAFFA"):
            sr=[r for r in allrows if r["source_id"]==source]
            if not sr: continue
            r=sr[0]; p=json.loads(r["payload_json"])
            # Same newest captured time but disagreeing status, or latest date gone backwards,
            # are integrity anomalies, not a basis for a positive assessment.
            same=[x for x in sr if x["known_at"]==r["known_at"]]
            conflict=len({json.loads(x["payload_json"])["status"] for x in same})>1
            if r["reported_on"] and any(x["reported_on"] and x["reported_on"]>r["reported_on"] for x in sr): conflict=True
            report_age=(date.fromisoformat(as_of[:10])-date.fromisoformat(r["reported_on"])).days if r["reported_on"] else None
            capture_age=(datetime.fromisoformat(as_of)-datetime.fromisoformat(r["known_at"])).total_seconds()/86400
            fresh=report_age is not None and 0<=report_age<=90 and 0<=capture_age<=7
            active.append({"source":source,"status":"CONFLICT" if conflict else p["status"],"reported_on":r["reported_on"],
                           "captured_at":r["known_at"],"fresh":fresh,"url":r["source_url"],"age_days":report_age,"evidence_id":r["id"]})
        result["observations"]=active
        statuses={x["status"] for x in active}
        if "CONFLICT" in statuses or ("COMPLIANT" in statuses and ("DOUBTFUL" in statuses or "NON_COMPLIANT" in statuses)):
            state="REVIEW_CONFLICT"
        elif "NON_COMPLIANT" in statuses: state="EXTERNAL_NEGATIVE_REVIEW"
        elif "DOUBTFUL" in statuses: state="EXTERNAL_DOUBTFUL_REVIEW"
        elif len(active)>=2 and all(x["fresh"] and x["status"]=="COMPLIANT" for x in active):
            state="CANDIDATE_CROSSCHECKED"
        else: state="INSUFFICIENT_EVIDENCE"
        result.update(status=state,reason="Présélection documentaire uniquement : aucun ordre autorisé, même avec deux avis concordants.")
    elif ins["kind"]=="ETF":
        docs=rows(c,i,"FUND_DOCUMENT",as_of)
        for r in docs:
            p=json.loads(r["payload_json"])
            result["observations"].append({"source":r["source_id"],"reported_on":r["reported_on"],"url":r["source_url"],
                                           "document_type":p["document_type"],"certificate_copy":p["certificate_copy"],
                                           "methodology":p["methodology"],"signed_panel_report":p.get("signed_panel_report",False),
                                           "covered_period_end":p.get("covered_period_end"),"evidence_id":r["id"]})
        certs=[x for x in result["observations"] if x["certificate_copy"]]
        lending=any(json.loads(r["payload_json"]).get("lending_max_pct") not in (None,"0") for r in docs)
        panelreports=[x for x in result["observations"] if x.get("signed_panel_report")]
        state="ETF_RESTRICTION_REVIEW" if lending else ("ETF_PANEL_REPORT_REVIEW" if panelreports else ("ETF_DOCUMENTED_REVIEW" if docs else "INSUFFICIENT_EVIDENCE"))
        result.update(status=state,certificate_copy_count=len(certs),signed_panel_report_count=len(panelreports),
                      reason=("Plafond de prêt de titres documenté : vérifier distinction autorisation/pratique et avis du comité. " if lending else "")+"Méthode de l'indice, certificat périodique, purification et détention à valider.")
    else: result.update(status="FIXTURE_ONLY",reason="Données fictives, aucune présélection réelle.")
    return result
def summary(c,as_of=None):
    as_of=iso_time(as_of or now())
    out=[review(c,i["id"],as_of) for i in c.execute("SELECT id FROM instruments ORDER BY id")]
    counts={}
    for i in out: counts[i["status"]]=counts.get(i["status"],0)+1
    return {"version":VERSION,"as_of":as_of,"counts":counts,"instruments":out,
            "observations":c.execute("SELECT count(*) FROM observations WHERE known_at<=?",(as_of,)).fetchone()[0],
            "purchase_real":False,"purchase_simulated":False}
