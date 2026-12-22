"""Public SEC API transport and offline price import; raw, non-Sharia-qualified."""
from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
import re, time, urllib.request, urllib.error, json
from .data import DataError, instrument, canonical, digest, strict_json, iso_time, now, day, dec, source_url

MAX_BYTES=24*1024*1024
TAGS={"RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet",
      "Assets","Liabilities","CashAndCashEquivalentsAtCarryingValue","ShortTermBorrowings",
      "LongTermDebtCurrent","LongTermDebtNoncurrent","InterestIncomeOperating",
      "InterestAndDividendIncomeOperating","NetIncomeLoss","OperatingIncomeLoss",
      "StockholdersEquity","CommonStockSharesOutstanding"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
class SECTransport:
    def __init__(self,user_agent):
        if not isinstance(user_agent,str) or len(user_agent)>200 or not re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",user_agent):
            raise DataError("User-Agent SEC avec identification et contact requis")
        self.user_agent=user_agent; self.last=None
        self.opener=urllib.request.build_opener(NoRedirect())
    def __call__(self,url):
        if not re.fullmatch(r"https://data\.sec\.gov/(api/xbrl/companyfacts/CIK|submissions/CIK)\d{10}\.json",url):
            raise DataError("endpoint SEC non autorisé")
        if self.last is not None: time.sleep(max(0,1-(time.monotonic()-self.last)))
        self.last=time.monotonic()
        req=urllib.request.Request(url,headers={"User-Agent":self.user_agent,"Accept":"application/json","Accept-Encoding":"identity"})
        try:
            with self.opener.open(req,timeout=15) as r:
                body=r.read(MAX_BYTES+1)
                if r.geturl()!=url or len(body)>MAX_BYTES: raise DataError("réponse SEC redirigée/trop grande")
                return body
        except (urllib.error.URLError,TimeoutError,OSError) as exc:
            # No retries or evasion on access/quotas.
            raise DataError("accès API SEC échoué (pas de nouvelle tentative automatique)") from exc

def blob(c,b):
    if not isinstance(b,bytes) or len(b)>MAX_BYTES: raise DataError("contenu brut invalide ou trop grand")
    h=digest(b);c.execute("INSERT OR IGNORE INTO blobs VALUES(?,?)",(h,b));return h
def fetch_log(c,source,i,url,mode,status,received,detail,b=None):
    if not ((source=="SEC" and mode=="RESEARCH") or (source=="FIXTURE" and mode=="FIXTURE")): raise DataError("mode fetch invalide")
    retrieved=iso_time(received)
    bsha=blob(c,b) if b is not None else None
    h=digest([source,i,url,mode,status,retrieved,bsha,detail])
    c.execute("INSERT OR IGNORE INTO fetches VALUES(?,?,?,?,?,?,?,?,?)",(h,source,i,url,retrieved,mode,status,bsha,detail))
    return h
def parse_companyfacts(body,expected_cik,known_at):
    if len(body)>MAX_BYTES: raise DataError("corps trop volumineux")
    data=strict_json(body); known=iso_time(known_at)
    if not isinstance(data,dict) or not re.fullmatch(r"\d{10}",expected_cik): raise DataError("réponse/CIK invalide")
    cik=data.get("cik")
    if type(cik) not in (int,str) or not str(cik).isdigit() or str(cik).zfill(10)!=expected_cik: raise DataError("CIK de réponse discordant")
    facts=data.get("facts")
    if not isinstance(facts,dict) or not isinstance(facts.get("us-gaap"),dict): raise DataError("concepts US-GAAP absents")
    out=[]; skipped=0
    for tag in TAGS:
        item=facts["us-gaap"].get(tag)
        if not isinstance(item,dict) or not isinstance(item.get("units"),dict): continue
        for unit, vals in item["units"].items():
            if unit not in ("USD","shares") or not isinstance(vals,list): continue
            for v in vals:
                try:
                    if not isinstance(v,dict) or v.get("form") not in ("10-K","10-Q","10-K/A","10-Q/A"): raise DataError("formulaire hors pilote")
                    end, filed=day(v.get("end")),day(v.get("filed"))
                    start=day(v["start"]) if "start" in v else None
                    if start and start>end or end>filed or filed>known[:10]: raise DataError("temporalité")
                    acc=v.get("accn")
                    if not isinstance(acc,str) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",acc): raise DataError("accession")
                    val=v.get("val")
                    if type(val) not in (int,float):
                        raise DataError("valeur brute invalide")
                    # JSON integers are exact; floats from data source are rejected rather than approximated.
                    if type(val) is float: raise DataError("valeur flottante non normalisée")
                    raw=str(val); dec(raw)
                    out.append(("us-gaap",tag,unit,raw,start,end,filed,acc,v["form"]))
                except DataError: skipped+=1
    return out,skipped
def collect_sec(c,i,transport,*,mode="RESEARCH",fixture_body=None,clock=now,force=False):
    ins=instrument(c,i)
    if mode=="RESEARCH":
        if ins["kind"]!="STOCK" or fixture_body is not None or not isinstance(transport,SECTransport):
            raise DataError("collecte réelle exige instrument action et transport SEC réel explicite")
        cik=ins["cik"]; url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json";source="SEC"
    elif mode=="FIXTURE":
        if ins["kind"]!="FIXTURE" or fixture_body is None: raise DataError("fixture isolée requise")
        cik=ins["cik"];url="https://fixture.invalid/companyfacts";source="FIXTURE"
    else: raise DataError("mode inconnu")
    stamp=iso_time(clock())
    latest=c.execute("SELECT id,retrieved_at FROM fetches WHERE instrument_id=? AND url=? AND mode=? AND status='SUCCESS' ORDER BY retrieved_at DESC LIMIT 1",(i,url,mode)).fetchone()
    if latest and not force and 0<=(datetime.fromisoformat(stamp)-datetime.fromisoformat(latest["retrieved_at"])).total_seconds()<86400:
        return {"status":"CACHE","fetch_id":latest["id"],"new_facts":0}
    body=None
    try:
        body=fixture_body if mode=="FIXTURE" else transport(url)
        stamp=iso_time(clock())
        items,skipped=parse_companyfacts(body,cik,stamp)
        if not items: raise DataError("aucune donnée exploitable pour les concepts pilotes")
        with c:
            fid=fetch_log(c,source,i,url,mode,"SUCCESS",stamp,f"{len(items)} lignes brutes ; {skipped} rejetées",body)
            for item in items:
                rid=digest([fid,*item])
                # raw concepts not mapped to religion; filed-on precision is day only.
                # All facts become accessible in our DB at actual capture time.
                c.execute("INSERT OR IGNORE INTO facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,fid,i,*item,stamp))
        return {"status":"SUCCESS","fetch_id":fid,"new_facts":len(items),"skipped":skipped}
    except (DataError,OSError) as e:
        with c: fid=fetch_log(c,source,i,url,mode,"FAILED",stamp,str(e)[:300],body if isinstance(body,bytes) and len(body)<=MAX_BYTES else None)
        return {"status":"FAILED","fetch_id":fid,"new_facts":0,"reason":str(e)}

def parse_alpha_daily(body,expected_symbol,known_at):
    """Offline parser only; no provider credentials, no API requests."""
    if len(body)>MAX_BYTES: raise DataError("fichier trop volumineux")
    x=strict_json(body); stamp=iso_time(known_at)
    if not isinstance(x,dict) or any(k in x for k in ("Error Message","Information","Note")):
        raise DataError("réponse quota ou erreur fournisseur")
    meta=x.get("Meta Data",{})
    if not isinstance(meta,dict) or meta.get("2. Symbol")!=expected_symbol: raise DataError("symbole discordant")
    series=x.get("Time Series (Daily)")
    if not isinstance(series,dict) or not series: raise DataError("série journalière absente")
    out=[]
    for d,bar in sorted(series.items()):
        day(d)
        # Today's daily candle might still be unfinished: refuse same-day values.
        if d>=stamp[:10]: raise DataError("barre du jour ou future : clôture non établie")
        if not isinstance(bar,dict): raise DataError("barre invalide")
        raw=[bar.get(k) for k in ("1. open","2. high","3. low","4. close","5. volume")]
        o,h,l,cl,v=[dec(z) for z in raw]
        if min(o,h,l,cl)<=0 or v<0 or v!=v.to_integral_value() or h<max(o,l,cl) or l>min(o,h,cl):
            raise DataError("OHLCV incohérent")
        out.append((d,*raw))
    return out

def import_daily(c,i,body,*,source_url_value,currency,mode,rights_confirmed=False,captured_at=None):
    ins=instrument(c,i);stamp=iso_time(captured_at or now())
    if mode=="RESEARCH":
        if ins["kind"]!="STOCK" or rights_confirmed is not True: raise DataError("droits d'utilisation et instrument action requis")
        source="ALPHA_VANTAGE"
    elif mode=="FIXTURE":
        if ins["kind"]!="FIXTURE": raise DataError("fixture isolée")
        source="FIXTURE"
    else: raise DataError("mode inconnu")
    source_url(source,source_url_value)
    if currency!=ins["currency"]: raise DataError("devise non confirmée/discordante")
    parsed=parse_alpha_daily(body,ins["code"],stamp)
    with c:
        bsha=blob(c,body)
        for row in parsed:
            h=digest([i,source,mode,*row,currency,bsha])
            c.execute("INSERT OR IGNORE INTO prices VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(h,i,source,mode,*row,currency,stamp,source_url_value,bsha))
    return {"status":"IMPORTED","rows":len(parsed),"mode":mode,"blob_sha256":bsha}
