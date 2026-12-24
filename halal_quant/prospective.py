"""Phase 7B: prospective observation ONLY. No order, signal, or trading connector.
Licensed market data remain local; public extracts are separate from API observations."""
from __future__ import annotations
import sqlite3, re, json, csv, io, ssl, socket, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path
from contextlib import contextmanager
from xml.etree import ElementTree as ET
from .data import DataError, canonical, digest, strict_json, iso_time, day, dec
from .providers import parse_companyfacts, SECTransport, NoRedirect, MAX_BYTES
from .supervision import ROOT,EX,now
from .calendar_check import check_calendar
from .market_quality import price_quality, fx_quality

VERSION="0.7.3"
PILOT={"XNAS:AAPL":"0000320193","XNAS:AMD":"0000002488","XNAS:MSFT":"0000789019","XNAS:NVDA":"0001045810"}
ETFS=("ISIN:IE00B27YCN58","ISIN:IE00B296QM64","ISIN:IE000X9FTI22")
IDS=tuple(PILOT)+ETFS
ECB_LEGACY_URL="https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ECB_URL="https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=csvdata"
TWELVE_URL="https://api.twelvedata.com/time_series"
PRICE_WINDOWS=(100,270)  # 270 raw rows: explicit opt-in; not a qualified trading history.
SOURCES={"ECB":"PUBLIC_API_RAW_REFERENCE","SEC":"PUBLIC_API_RAW_FACTS","TWELVE":"PRIVATE_API_RAW_PRICES"}
STATUSES={"COMPLIANT","DOUBTFUL","NON_COMPLIANT","UNKNOWN"}
SCHEMA="""
CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, source TEXT NOT NULL, instrument TEXT NOT NULL, utc_day TEXT NOT NULL, started_at TEXT NOT NULL,url TEXT NOT NULL,UNIQUE(source,instrument,utc_day));
CREATE TABLE IF NOT EXISTS captures(attempt_id TEXT PRIMARY KEY REFERENCES attempts(id), finished_at TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('SUCCESS','FAILED')),body_sha TEXT,body BLOB,detail TEXT NOT NULL,record_sha TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, instrument TEXT NOT NULL, captured_at TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assessments(id TEXT PRIMARY KEY,captured_at TEXT NOT NULL,snapshot TEXT NOT NULL);
"""
def parse_ecb(body,captured_at):
    if not isinstance(body,bytes) or not 1<=len(body)<=1_000_000 or re.search(br"<!\s*(DOCTYPE|ENTITY)",body,re.I):
        raise DataError("XML BCE invalide")
    try:r=ET.fromstring(body)
    except ET.ParseError:raise DataError("XML BCE non lisible") from None
    ns="{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}"
    t=[e for e in r.iter(ns+"Cube") if "time" in e.attrib]
    if len(t)!=1:raise DataError("Une date BCE attendue")
    d=day(t[0].attrib["time"]);stamp=iso_time(captured_at)
    if d>stamp[:10]:raise DataError("Date BCE future")
    rows=[e for e in t[0].findall(ns+"Cube") if e.get("currency")=="USD"]
    if len(rows)!=1:raise DataError("USD BCE absent ou dupliqué")
    rate=rows[0].get("rate");v=dec(rate)
    if not 0<v<100:raise DataError("Taux BCE invalide")
    return {"date":d,"usd_per_eur":rate,"source":"ECB statistics","purpose":"REFERENCE_ONLY_NOT_EXECUTION","mode":SOURCES["ECB"]}
def parse_ecb_portal(body,captured_at):
    # SDMX CSV, exact series dimensions and one observation (no implicit currency inversion).
    if not isinstance(body,bytes) or not 1<=len(body)<=1_000_000:raise DataError("CSV BCE invalide")
    try:
        reader=csv.DictReader(io.StringIO(body.decode("utf-8-sig"),newline=""),strict=True)
        headers=reader.fieldnames or []
        required={"KEY","FREQ","CURRENCY","CURRENCY_DENOM","EXR_TYPE","EXR_SUFFIX","TIME_PERIOD","OBS_VALUE"}
        if not required<=set(headers) or len(headers)!=len(set(headers)):raise DataError("Colonnes BCE inattendues")
        rows=list(reader)
    except (UnicodeError,csv.Error):raise DataError("CSV BCE non lisible") from None
    if len(rows)!=1 or None in rows[0] or any(v is None for v in rows[0].values()):raise DataError("Une observation BCE attendue")
    r=rows[0]
    for k,v in {"KEY":"EXR.D.USD.EUR.SP00.A","FREQ":"D","CURRENCY":"USD","CURRENCY_DENOM":"EUR","EXR_TYPE":"SP00","EXR_SUFFIX":"A"}.items():
        if r[k]!=v:raise DataError("Série BCE discordante")
    d=day(r["TIME_PERIOD"]);rate=r["OBS_VALUE"];val=dec(rate)
    if d>iso_time(captured_at)[:10] or not 0<val<100:raise DataError("Observation BCE invalide")
    return {"date":d,"usd_per_eur":rate,"source":"ECB Data Portal","purpose":"REFERENCE_ONLY_NOT_EXECUTION","mode":SOURCES["ECB"]}

def price_window_for_url(i,url):
    for window in PRICE_WINDOWS:
        if url==price_url(i,price_window=window):return window
    raise DataError("URL historique hors périmètre")

def accepted_target(source,i,url):
    # Old requests keep their original, hashed URL. Both exact historical windows are valid.
    if source=="TWELVE" and i in PILOT:
        return any(url==price_url(i,price_window=w) for w in PRICE_WINDOWS)
    return url==target(source,i) or (source=="ECB" and i=="GLOBAL" and url==ECB_LEGACY_URL)

def price_url(i,*,price_window=100):
    if i not in PILOT:raise DataError("Instrument non autorisé")
    if type(price_window) is not int or price_window not in PRICE_WINDOWS:raise DataError("Fenêtre historique non autorisée")
    return TWELVE_URL+"?"+urllib.parse.urlencode({"symbol":i.split(":")[1],"interval":"1day","exchange":"NASDAQ","outputsize":str(price_window),"adjust":"none"})
def target(source,i,*,ecb_format="csv",price_window=100):
    if source=="ECB" and i=="GLOBAL":
        if ecb_format not in ("csv","xml"):raise DataError("Format BCE non autorisé")
        return ECB_LEGACY_URL if ecb_format=="xml" else ECB_URL
    if source=="SEC" and i in PILOT:return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{PILOT[i]}.json"
    if source=="TWELVE" and i in PILOT:return price_url(i,price_window=price_window)
    raise DataError("Source/instrument hors périmètre")
def parse_prices(body,i,captured_at,*,include_dates=False,price_window=100):
    if type(price_window) is not int or price_window not in PRICE_WINDOWS:raise DataError("Fenêtre historique non autorisée")
    if i not in PILOT or len(body)>MAX_BYTES:raise DataError("Série hors périmètre")
    x=strict_json(body);stamp=iso_time(captured_at)
    if not isinstance(x,dict) or x.get("status")!="ok":raise DataError("Réponse prix refusée (erreur, quota ou plan)")
    m=x.get("meta")
    if not isinstance(m,dict) or m.get("symbol")!=i.split(":")[1] or m.get("interval")!="1day" or m.get("currency")!="USD" or m.get("exchange")!="NASDAQ" or m.get("mic_code") not in ("XNAS","XNGS") or m.get("exchange_timezone")!="America/New_York" or m.get("type")!="Common Stock":
        raise DataError("Métadonnées marché/devise/identité discordantes")
    values=x.get("values")
    if not isinstance(values,list) or not 1<=len(values)<=price_window:raise DataError("Série quotidienne absente ou trop longue")
    seen=set();usable=[];today_skipped=0;cutoff_skipped=0
    for b in values:
        if not isinstance(b,dict):raise DataError("Barre invalide")
        d=day(b.get("datetime"))
        if d in seen or d>stamp[:10]:raise DataError("Date dupliquée ou future")
        seen.add(d)
        if d==stamp[:10]:today_skipped+=1;continue # never consume a possibly unfinished daily candle
        # Provider says consolidated EOD is published after midnight ET.
        # Conservative 06:00 UTC floor on following day; not proof of completeness.
        due=datetime.fromisoformat(d+"T06:00:00+00:00")+timedelta(days=1)
        if datetime.fromisoformat(stamp)<due:cutoff_skipped+=1;continue
        if datetime.fromisoformat(d).weekday()>=5:raise DataError("Barre de week-end inattendue")
        o,h,l,c,v=[dec(b.get(k)) for k in ("open","high","low","close","volume")]
        if min(o,h,l,c)<=0 or v<0 or v!=v.to_integral_value() or h<max(o,l,c) or l>min(o,h,c):
            raise DataError("OHLCV incohérent")
        usable.append(d)
    if not usable:raise DataError("Aucune clôture antérieure disponible")
    detail={"rows":len(usable),"first":min(usable),"last":max(usable),"skipped_same_day":today_skipped,"skipped_before_eod_floor":cutoff_skipped,"mic_code":m["mic_code"],"currency":"USD","requested_adjustment":"none","mode":SOURCES["TWELVE"],"qualified":False}
    return (detail,sorted(usable)) if include_dates else detail
def parse_sec(body,i,captured_at):
    if i not in PILOT:raise DataError("CIK inconnu")
    rows,skipped=parse_companyfacts(body,PILOT[i],captured_at)
    if not rows:raise DataError("Aucun fait SEC exploitable")
    return {"rows":len(rows),"skipped":skipped,"latest_filing_date":max(r[6] for r in rows),"mode":SOURCES["SEC"],"normalized":False}
def validate_key(key):
    if not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}",key) or key.lower()=="demo":raise DataError("Clé personnelle requise ; pas de clé demo")
    return key
FAILURE_CODES={"HTTP_REDIRECT_BLOCKED","HTTP_ACCESS_DENIED","HTTP_NOT_FOUND","HTTP_FORMAT_NOT_ACCEPTED","HTTP_RATE_LIMIT","HTTP_SERVER_ERROR","HTTP_OTHER","TLS_ERROR","TLS_CERTIFICATE_VERIFY_FAILED","DNS_ERROR","TIMEOUT","NETWORK_ERROR","RESPONSE_REJECTED","INVALID_RESPONSE","UNAVAILABLE_OR_INVALID_RESPONSE"}
class TransportFailure(DataError):
    def __init__(self,code):
        self.code=code if code in FAILURE_CODES else "UNAVAILABLE_OR_INVALID_RESPONSE"
        super().__init__(self.code)

def network_code(exc):
    if isinstance(exc,urllib.error.HTTPError):
        c=exc.code
        return ("HTTP_REDIRECT_BLOCKED" if 300<=c<400 else "HTTP_ACCESS_DENIED" if c in (401,403) else "HTTP_NOT_FOUND" if c==404 else "HTTP_FORMAT_NOT_ACCEPTED" if c in (406,415) else "HTTP_RATE_LIMIT" if c==429 else "HTTP_SERVER_ERROR" if 500<=c<600 else "HTTP_OTHER")
    reason=exc.reason if isinstance(exc,urllib.error.URLError) else exc
    if isinstance(reason,ssl.SSLCertVerificationError):return "TLS_CERTIFICATE_VERIFY_FAILED"
    if isinstance(reason,ssl.SSLError):return "TLS_ERROR"
    if isinstance(reason,socket.gaierror):return "DNS_ERROR"
    if isinstance(reason,TimeoutError):return "TIMEOUT"
    return "NETWORK_ERROR"

def native_ecb_context():
    """Optional native certificate-chain validation, isolated to the ECB opener."""
    try:
        import truststore
        context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.verify_mode=ssl.CERT_REQUIRED
        context.check_hostname=True
    except (ImportError,OSError,ValueError,RuntimeError) as exc:
        raise DataError("Validation TLS native indisponible : voir CHANTIER_2_BCE.md") from None
    if context.verify_mode!=ssl.CERT_REQUIRED or not context.check_hostname:
        raise DataError("Validation TLS native non sûre")
    return context

class Transport:
    """Fixed HTTPS endpoints only, explicit opt-in, no redirects and no retries."""
    def __init__(self,*,key=None,rights=False,sec_contact=None,ecb_format="csv",ecb_native_tls=False,price_window=100):
        if type(price_window) is not int or price_window not in PRICE_WINDOWS:raise DataError("Fenêtre historique non autorisée")
        self.price_window=price_window
        if ecb_format not in ("csv","xml"):raise DataError("Format BCE non autorisé")
        self.ecb_format=ecb_format
        self.key=validate_key(key) if key else None
        if self.key and rights is not True:raise DataError("Droits d'usage local et non-display à confirmer")
        self.sec=SECTransport(sec_contact) if sec_contact else None
        self.http=urllib.request.build_opener(NoRedirect())
        # Never monkey-patch global SSL or change the transport carrying API keys.
        self.ecb_http=(urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=native_ecb_context()))
                       if ecb_native_tls else None)
    def fetch(self,source,i):
        url=target(source,i,ecb_format=self.ecb_format,price_window=self.price_window)
        if source=="SEC":
            if self.sec is None:raise DataError("Contact SEC absent")
            return self.sec(url)
        headers={"User-Agent":"HalalQuantAI/0.7.3 personal research","Accept-Encoding":"identity"}
        if source=="TWELVE":
            if not self.key:raise DataError("Clé locale absente")
            headers["Authorization"]="apikey "+self.key
            headers["Accept"]="application/json"
        else:headers["Accept"]="application/xml" if self.ecb_format=="xml" else "application/vnd.ecb.data+csv;version=1.0.0"
        try:
            opener=self.ecb_http if source=="ECB" and self.ecb_http is not None else self.http
            with opener.open(urllib.request.Request(url,headers=headers),timeout=15) as r:
                body=r.read(MAX_BYTES+1)
                if r.geturl()!=url or len(body)>MAX_BYTES:raise TransportFailure("RESPONSE_REJECTED")
                if self.key and self.key.encode() in body:raise TransportFailure("RESPONSE_REJECTED")
                return body
        except (urllib.error.URLError,TimeoutError,OSError) as exc:raise TransportFailure(network_code(exc)) from None
def public_extract():
    x=strict_json((EX/"phase7b_public_observations.json").read_bytes())
    stamp=iso_time(x["captured_at"])
    if x["mode"]!="PUBLICATION_EXTRACT_NOT_API" or x["fx"]["date"]>stamp[:10] or x["fx"]["unit"]!="USD_PER_EUR":raise DataError("Extrait public invalide")
    dec(x["fx"]["value"])
    if {r["instrument_id"] for r in x["filings"]}!=set(PILOT) or len(x["filings"])!=4:raise DataError("Périmètre des extraits invalide")
    for r in x["filings"]:
        if r["cik"]!=PILOT[r["instrument_id"]] or not day(r["period_end"])<=day(r["filed_on"])<=stamp[:10] or r["unit"]!="USD_MILLIONS" or not r["document_url"].startswith("https://www.sec.gov/Archives/edgar/data/") or not r["index_url"].startswith("https://www.sec.gov/Archives/edgar/data/"):raise DataError("Provenance extrait invalide")
        if not 0<=dec(r["cash_and_cash_equivalents"])<=dec(r["total_assets"]):raise DataError("Montant extrait incohérent")
    return x
class ProspectiveStore:
    def __init__(self,path):
        self.path=Path(path).resolve();self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            for table in ("attempts","captures","reviews","assessments"):
                for action in ("UPDATE","DELETE"):
                    c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'immutable'); END")
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=30);c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA synchronous=FULL")
        try:
            with c:yield c
        finally:c.close()
    @staticmethod
    def verify(c):
        for r in c.execute("SELECT a.*,c.finished_at,c.status,c.body_sha,c.body,c.detail,c.record_sha FROM attempts a LEFT JOIN captures c ON a.id=c.attempt_id"):
            if not accepted_target(r["source"],r["instrument"],r["url"]) or r["utc_day"]!=iso_time(r["started_at"])[:10] or r["id"]!=digest([r["source"],r["instrument"],r["utc_day"],r["started_at"],r["url"]]):raise DataError("Intégrité tentative invalide")
            if r["status"] is not None:
                if iso_time(r["finished_at"])<r["started_at"]:raise DataError("Chronologie invalide")
                h=digest(r["body"]) if r["body"] is not None else None
                if h!=r["body_sha"] or r["record_sha"]!=digest([r["id"],r["finished_at"],r["status"],h,strict_json(r["detail"])]):raise DataError("Capture altérée")
                if (r["status"]=="SUCCESS")!=(r["body"] is not None):raise DataError("État capture incohérent")
        for r in c.execute("SELECT * FROM reviews"):
            if r["id"]!=digest([r["instrument"],r["captured_at"],strict_json(r["payload"])]):raise DataError("Revue altérée")
        for r in c.execute("SELECT * FROM assessments"):
            if r["id"]!=digest([r["captured_at"],strict_json(r["snapshot"])]):raise DataError("Audit altéré")
        return True
    def capture(self,source,i,transport,*,clock=now):
        # Reserve a daily attempt BEFORE the request. Crash/timeout consumes it; no hidden retry.
        url=target(source,i,ecb_format=getattr(transport,"ecb_format","csv"),price_window=getattr(transport,"price_window",100));started=iso_time(clock());d=started[:10];rid=digest([source,i,d,started,url])
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self.verify(c)
            prior=c.execute("SELECT a.id,c.status FROM attempts a LEFT JOIN captures c ON a.id=c.attempt_id WHERE source=? AND instrument=? AND utc_day=?",(source,i,d)).fetchone()
            if prior:return {"attempt_id":prior["id"],"status":"ALREADY_ATTEMPTED","previous":prior["status"] or "INTERRUPTED_OR_PENDING"}
            c.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?)",(rid,source,i,d,started,url));c.commit()
        raw=None
        try:
            body=transport.fetch(source,i);finished=iso_time(clock())
            if not isinstance(body,bytes) or len(body)>MAX_BYTES or finished<started:raise DataError("Corps/horodatage invalide")
            detail=(parse_ecb(body,finished) if url==ECB_LEGACY_URL else parse_ecb_portal(body,finished)) if source=="ECB" else parse_sec(body,i,finished) if source=="SEC" else parse_prices(body,i,finished,price_window=price_window_for_url(i,url))
            raw=body;status="SUCCESS"
        except (DataError,KeyError,TypeError,ValueError,OSError) as exc:
            finished=iso_time(clock())
            if finished<started:raise DataError("Horloge en recul ; tentative non finalisée")
            # Do not log provider response or errors that could contain credentials.
            detail={"reason":exc.code if isinstance(exc,TransportFailure) else "INVALID_RESPONSE" if source=="ECB" and isinstance(exc,(DataError,KeyError,TypeError,ValueError)) else "UNAVAILABLE_OR_INVALID_RESPONSE","retry_same_day":False};status="FAILED"
        h=digest(raw) if raw is not None else None;rh=digest([rid,finished,status,h,detail])
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self.verify(c)
            c.execute("INSERT INTO captures VALUES(?,?,?,?,?,?,?)",(rid,finished,status,h,raw,canonical(detail),rh));c.commit()
        return {"attempt_id":rid,"status":status,"detail":detail}
    def add_review(self,i,status,*,clock=now):
        # Zoya free status only; manual observation, not attested report, no credential or screenshot.
        if i not in PILOT or status not in STATUSES:raise DataError("Revue manuelle hors périmètre")
        captured=iso_time(clock())
        p={"source":"ZOYA_MANUAL_FREE","source_url":"https://zoya.finance/","methodology_reported":"AAOIFI","status_reported":status,"kind":"STATUS_ONLY_UNVERIFIED","no_certificate":True}
        rid=digest([i,captured,p])
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self.verify(c);c.execute("INSERT OR IGNORE INTO reviews VALUES(?,?,?,?)",(rid,i,captured,canonical(p)));c.commit()
        return {"id":rid,"status":"OBSERVATION_ONLY","eligible":False}
    def audit(self,as_of=None):
        stamp=iso_time(as_of or now());seed=public_extract()
        public_known=iso_time(seed["captured_at"])<=stamp
        with self.connect() as c:
            c.execute("BEGIN");self.verify(c)
            rows=[dict(r) for r in c.execute("SELECT a.id,a.source,a.instrument,a.utc_day,a.started_at,a.url,c.finished_at,c.status,c.detail,c.body FROM attempts a LEFT JOIN captures c ON a.id=c.attempt_id WHERE a.started_at<=? ORDER BY a.started_at DESC",(stamp,))]
            for r in rows:
                if not r["finished_at"] or r["finished_at"]>stamp:r.update({"status":"INTERRUPTED_OR_PENDING","finished_at":None,"detail":None})
                else:r["detail"]=strict_json(r["detail"])
            reviews=[{**dict(r),"payload":strict_json(r["payload"])} for r in c.execute("SELECT * FROM reviews WHERE captured_at<=? ORDER BY captured_at DESC",(stamp,))]
            count=c.execute("SELECT COUNT(*) FROM assessments WHERE captured_at<=?",(stamp,)).fetchone()[0]
        def latest(src,i):
            return next((r for r in rows if r["source"]==src and r["instrument"]==i),None)
        latest_fx=latest("ECB","GLOBAL")
        assets=[]
        for i in IDS:
            s=latest("SEC",i);p=latest("TWELVE",i);rev=next((x for x in reviews if x["instrument"]==i),None)
            blockers=["INDEPENDENT_CONFORMITY_NOT_VALIDATED","NO_QUALIFIED_EXECUTION_PRICE","CORPORATE_ACTION_COVERAGE_UNQUALIFIED","CALENDAR_UNQUALIFIED","PURIFICATION_UNQUANTIFIED"]
            cal=check_calendar([],stamp)
            if i in ETFS:blockers+=["VENUE_CURRENCY_AND_FUND_DOCUMENTS_UNQUALIFIED"]
            else:
                if not s or s["status"]!="SUCCESS":blockers+=["SEC_API_RAW_MISSING_OR_FAILED"]
                if not p or p["status"]!="SUCCESS":blockers+=["PRICE_API_RAW_MISSING_OR_FAILED"]
                else:
                    _,dates=parse_prices(p["body"],i,p["finished_at"],include_dates=True,price_window=price_window_for_url(i,p["url"]))
                    cal=check_calendar(dates,stamp)
                    if cal["status"]=="SCHEDULE_MISMATCH":blockers+=["RAW_PRICE_CALENDAR_MISMATCH"]
                    if (datetime.fromisoformat(stamp[:10])-datetime.fromisoformat(p["detail"]["last"])).days>4:blockers+=["RAW_PRICE_STALE"]
                if not rev:blockers+=["NO_MANUAL_REVIEW"]
                elif rev["payload"]["status_reported"]!="COMPLIANT":blockers+=["SCREENER_REPORTED_NOT_COMPLIANT_OR_UNCERTAIN"]
                else:blockers+=["SCREENER_STATUS_ONLY_NO_CERTIFICATE"]
                if rev and (datetime.fromisoformat(stamp)-datetime.fromisoformat(rev["captured_at"])).days>=7:blockers+=["MANUAL_STATUS_STALE"]
            assets.append({"instrument_id":i,"kind":"STOCK" if i in PILOT else "ETF","decision":"BLOCK","eligible":False,
                "sec_public_extract":next((x for x in seed["filings"] if x["instrument_id"]==i),None) if public_known else None,
                "sec_api_status":s["status"] if s else "NOT_REQUESTED",
                "raw_price_status":p["status"] if p else "NOT_REQUESTED",
                "raw_price_rows":p["detail"]["rows"] if p and p["status"]=="SUCCESS" else 0,
                "raw_price_last":p["detail"]["last"] if p and p["status"]=="SUCCESS" else None,
                "calendar_check":cal,"manual_status":rev["payload"]["status_reported"] if rev else "UNKNOWN",
                "manual_captured_at":rev["captured_at"] if rev else None,"blockers":blockers})
        for asset in assets:
            asset["market_quality"]=price_quality(asset,stamp)
        # Deliberately exclude private payloads, price values, contact, keys and SEC raw facts from exported audit.
        safe_attempts=[{"id":r["id"],"source":r["source"],"instrument":r["instrument"],"utc_day":r["utc_day"],"status":r["status"],"failure_reason":r["detail"].get("reason") if r["status"]=="FAILED" and r["detail"].get("reason") in FAILURE_CODES else None} for r in rows]
        return {"version":VERSION,"as_of":stamp,"mode":"PROSPECTIVE_OBSERVATION_ONLY","public_extract":seed if public_known else None,
            "fx_api_status":latest_fx["status"] if latest_fx else "NOT_REQUESTED",
            "fx_endpoint":"XML" if latest_fx and latest_fx["url"]==ECB_LEGACY_URL else "SDMX_CSV" if latest_fx else None,
            "fx_failure_reason":latest_fx["detail"].get("reason") if latest_fx and latest_fx["status"]=="FAILED" and latest_fx["detail"].get("reason") in FAILURE_CODES else None,
            "fx_api_reference":latest_fx["detail"] if latest_fx and latest_fx["status"]=="SUCCESS" else None,
            "fx_quality":fx_quality(latest_fx["status"] if latest_fx else "NOT_REQUESTED",
                latest_fx["detail"] if latest_fx and latest_fx["status"]=="SUCCESS" else None,stamp),
            "assets":assets,"attempts":safe_attempts,"assessments_recorded":count,
            "eligible_count":0,"qualified_daily_market_rows":0,"historical_conformity_qualified":0,"active_signal_count":0,
            "accounts":[{"profile":k,"status":"NOT_INITIALIZED_FOR_MARKET","planned_initial_eur":1000,"planned_monthly_eur":250,"virtual_orders":0} for k in "PEDB"],
            "paper_trading":"BLOCKED_NOT_QUALIFIED","purchase_real":False,"broker_connected":False,"real_capital_eur":0}
    def record_assessment(self,as_of=None):
        snap=self.audit(as_of);stamp=snap["as_of"];rid=digest([stamp,snap])
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self.verify(c);c.execute("INSERT OR IGNORE INTO assessments VALUES(?,?,?)",(rid,stamp,canonical(snap)));c.commit()
        return snap
    def recent_sec(self,i,as_of):
        stamp=iso_time(as_of)
        with self.connect() as c:
            self.verify(c)
            row=c.execute("SELECT a.id,c.finished_at FROM attempts a JOIN captures c ON a.id=c.attempt_id WHERE a.source='SEC' AND a.instrument=? AND c.status='SUCCESS' AND c.finished_at<=? ORDER BY c.finished_at DESC LIMIT 1",(i,stamp)).fetchone()
            if row and (datetime.fromisoformat(stamp)-datetime.fromisoformat(row["finished_at"])).total_seconds()<7*86400:return row["id"]
        return None
    def cycle(self,transport,*,include_sec=False,include_prices=False,clock=now):
        if include_sec and not getattr(transport,"sec",None):raise DataError("Contact SEC absent")
        if include_prices and not getattr(transport,"key",None):raise DataError("Clé locale absente")
        out=[self.capture("ECB","GLOBAL",transport,clock=clock)]
        if include_sec:
            for i in PILOT:
                cached=self.recent_sec(i,clock())
                out.append({"attempt_id":cached,"status":"CACHED_SEVEN_DAYS"} if cached else self.capture("SEC",i,transport,clock=clock))
        if include_prices:
            for i in PILOT:out.append(self.capture("TWELVE",i,transport,clock=clock))
        snap=self.record_assessment(clock())
        return {"attempts":[{"attempt_id":x["attempt_id"],"status":x["status"]} for x in out],"assessment":snap}
