"""Phase 4: transparent, deterministic research diagnostics; never an order gate.

Numeric scoring is restricted to synthetic, explicitly isolated, normalized
fixtures until licensed point-in-time market data and corporate actions exist.
"""
from __future__ import annotations
from datetime import date, datetime
from math import sqrt, isfinite
from statistics import mean, stdev
from pathlib import Path
import sqlite3
from .data import DataError, day, iso_time, now, dec, digest, review, instrument, VERSION as DATA_VERSION

VERSION = "0.4.0"
POLICY_ID = "HQ-ANALYSIS-0.4.0"
# Weightings are pre-test engineering hypotheses, not estimated alpha.
STOCK_WEIGHTS = {
 "long": {"value":25,"quality":30,"growth":15,"momentum_long":10,"stability":15,"liquidity":5},
 "medium": {"value":20,"quality":20,"growth":10,"momentum_medium":30,"stability":15,"liquidity":5},
 "short": {"value":5,"quality":10,"growth":5,"momentum_short":45,"stability":20,"liquidity":15},
}
ETF_WEIGHTS = {
 "long": {"cost":25,"diversification":25,"tracking":15,"momentum_long":10,"stability":20,"liquidity":5},
 "medium": {"cost":15,"diversification":15,"tracking":15,"momentum_medium":30,"stability":20,"liquidity":5},
 "short": {"cost":5,"diversification":5,"tracking":10,"momentum_short":45,"stability":20,"liquidity":15},
}
# (bad endpoint, good endpoint); linear interpolation and clipping.
# Rates are decimal fractions, not percentages; dollar volume is USD/session.
ANCHORS = {
 "earnings_yield":(0,.10), "book_to_market":(0,1.0),
 "operating_margin":(-.05,.25), "return_on_assets":(-.05,.15),
 "liabilities_to_assets":(.9,.2), "revenue_growth":(-.15,.20),
 "momentum_short":(-.10,.10), "momentum_medium":(-.20,.20),
 "momentum_long":(-.30,.30), "volatility_63":(.60,.10),
 "max_drawdown_126":(.45,.05), "average_dollar_volume_20":(100_000,20_000_000),
 "expense_ratio":(.01,.001), "top10_weight":(.70,.15),
 "abs_tracking_difference":(.03,0),
}
GROUPS = {
 "value":("earnings_yield","book_to_market"),
 "quality":("operating_margin","return_on_assets","liabilities_to_assets"),
 "growth":("revenue_growth",),
 "momentum_short":("momentum_short",),"momentum_medium":("momentum_medium",),
 "momentum_long":("momentum_long",),
 "stability":("volatility_63","max_drawdown_126"),
 "liquidity":("average_dollar_volume_20",),
 "cost":("expense_ratio",),"diversification":("top10_weight",),
 "tracking":("abs_tracking_difference",),
}
UNITS = {k:"ratio" for k in ANCHORS}
UNITS["average_dollar_volume_20"]="USD/session"
UNITS.update(pe="multiple",ma50_200="ratio",latest_close="USD",tracking_difference="ratio")
MAX_FUND_AGE = 120
MAX_ANNUAL_AGE = 550
MAX_PRICE_AGE = 7

def must_dict(x):
    if not isinstance(x,dict): raise DataError("objet JSON requis")
    return x

def num(x, label, *, lo=None, hi=None, positive=False, optional=True):
    if x is None:
        if optional:return None
        raise DataError(label+": valeur requise")
    f=float(dec(x))
    if not isfinite(f) or (positive and f<=0) or (lo is not None and f<lo) or (hi is not None and f>hi):
        raise DataError(label+": valeur hors domaine")
    return f

def safe_ratio(a,b):
    if a is None or b is None or b<=0: return None
    r=a/b
    if not isfinite(r):raise DataError("ratio hors domaine")
    return r

def age(a,b): return (date.fromisoformat(a)-date.fromisoformat(b)).days
def pack_stamp(p, a, end_key):
    timestamp=iso_time(p.get("known_at"))
    end=day(p.get(end_key))
    if end>timestamp[:10]:raise DataError("période future à la connaissance")
    if timestamp>a:return None
    return end

def annual_metrics(p, a, currency, latest_session):
    """Annual inputs only, end assets (not average), same two consecutive periods."""
    fields=("earnings_yield","book_to_market","operating_margin","return_on_assets","liabilities_to_assets","revenue_growth","pe")
    empty={k:None for k in fields}
    if p is None:return empty,["annual_missing"]
    p=must_dict(p)
    if p.get("currency")!=currency:raise DataError("devise des comptes discordante")
    e=pack_stamp(p,a,"period_end")
    if e is None:return empty,["annual_not_known"]
    s=day(p.get("period_start")); ps=day(p.get("prior_start")); pe=day(p.get("prior_end"))
    filed=day(p.get("filed_on"))
    if not (s<=e<=filed<=iso_time(p["known_at"])[:10] and ps<=pe<s and 350<=age(e,s)+1<=380 and 350<=age(pe,ps)+1<=380 and age(s,pe)==1):
        raise DataError("exercices annuels non cohérents")
    if age(a[:10],e)>MAX_ANNUAL_AGE:return empty,["annual_stale"]
    revenue=num(p.get("revenue"),"revenue",lo=0)
    prior=num(p.get("prior_revenue"),"prior_revenue",lo=0)
    operating=num(p.get("operating_income"),"operating_income")
    earnings=num(p.get("net_income_common"),"net_income_common")
    equity=num(p.get("equity_common"),"equity_common")
    assets=num(p.get("assets"),"assets",positive=True)
    liabilities=num(p.get("liabilities"),"liabilities",lo=0)
    # No assumption that a negative equity or negative income is an absent number.
    cap=None; reasons=[]
    c=p.get("market_cap")
    if c is not None:
        c=must_dict(c)
        if c.get("currency")!=currency:raise DataError("devise capitalisation discordante")
        cd=pack_stamp(c,a,"session")
        if cd is not None and cd==latest_session:
            cap=num(c.get("value"),"market_cap",positive=True)
        else:reasons.append("market_cap_not_aligned")
    else: reasons.append("market_cap_missing")
    return {
     "earnings_yield":safe_ratio(earnings,cap),"book_to_market":safe_ratio(equity,cap),
     "operating_margin":safe_ratio(operating,revenue),"return_on_assets":safe_ratio(earnings,assets),
     "liabilities_to_assets":safe_ratio(liabilities,assets),
     "revenue_growth":None if prior is None or prior<=0 or revenue is None else revenue/prior-1,
     "pe":safe_ratio(cap,earnings),
    },reasons

def max_dd(series):
    high=series[0]; loss=0.
    for x in series:
        high=max(high,x);loss=max(loss,1-x/high)
    return loss

MARKET_KEYS=("momentum_short","momentum_medium","momentum_long","volatility_63","max_drawdown_126","average_dollar_volume_20","ma50_200","latest_close")
def market_metrics(p,a,currency):
    empty={k:None for k in MARKET_KEYS}
    if p is None:return empty,None,["market_missing"]
    p=must_dict(p)
    if p.get("currency")!=currency or currency!="USD":raise DataError("marché pilote USD uniquement")
    if p.get("return_basis")!="TOTAL_RETURN_FIXTURE" or p.get("calendar_basis")!="SYNTHETIC_SESSIONS":
        return empty,None,["unqualified_price_basis"]
    sessions=p.get("sessions"); bars=p.get("bars")
    if not isinstance(sessions,list) or not isinstance(bars,list) or len(sessions)>1500 or len(bars)>1500:raise DataError("série/calendrier invalide")
    sessions=[day(d) for d in sessions]
    if sessions!=sorted(set(sessions)):raise DataError("calendrier dupliqué ou non ordonné")
    known={}; seen=set()
    for b in bars:
        b=must_dict(b); d=day(b.get("session")); k=iso_time(b.get("known_at"))
        if d in seen:raise DataError("barre dupliquée")
        seen.add(d)
        if d not in sessions or d>=k[:10]:raise DataError("barre sans séance ou clôture non établie")
        if k>a or d>=a[:10]:continue
        cl=num(b.get("close"),"close",positive=True,optional=False)
        tr=num(b.get("total_return_index"),"total_return_index",positive=True,optional=False)
        v=num(b.get("volume"),"volume",lo=0,optional=False)
        if v!=int(v):raise DataError("volume fractionnaire")
        known[d]=(cl,tr,v)
    expected=[s for s in sessions if s<a[:10]]
    if not expected or set(known)!=set(expected):
        return empty,None,["missing_expected_sessions"]
    latest=expected[-1]
    if age(a[:10],latest)>MAX_PRICE_AGE:return empty,None,["stale_market"]
    z=[known[d][1] for d in expected]; n=len(z); out=empty.copy()
    for label,window in (("momentum_short",21),("momentum_medium",63)):
        if n>window:out[label]=z[-1]/z[-1-window]-1
    if n>252:out["momentum_long"]=z[-22]/z[-253]-1
    if n>63:
        returns=[z[i]/z[i-1]-1 for i in range(n-63,n)]
        out["volatility_63"]=stdev(returns)*sqrt(252)
    if n>=127:out["max_drawdown_126"]=max_dd(z[-127:])
    if n>=20:out["average_dollar_volume_20"]=mean(known[d][0]*known[d][2] for d in expected[-20:])
    if n>=200:out["ma50_200"]=mean(z[-50:])/mean(z[-200:])-1
    out["latest_close"]=known[latest][0]
    return out,latest,([] if n>252 else ["short_history"])

def etf_metrics(p,a,currency):
    empty={k:None for k in ("expense_ratio","top10_weight","abs_tracking_difference","tracking_difference")}
    if p is None:return empty,["fund_data_missing"]
    p=must_dict(p)
    if p.get("currency")!=currency:raise DataError("devise ETF discordante")
    e=pack_stamp(p,a,"period_end")
    if e is None:return empty,["fund_not_known"]
    if age(a[:10],e)>MAX_FUND_AGE:return empty,["fund_stale"]
    exp=num(p.get("expense_ratio"),"expense_ratio",lo=0,hi=1)
    top=num(p.get("top10_weight"),"top10_weight",lo=0,hi=1)
    td=None; reasons=[]
    if p.get("tracking_basis")=="SAME_CURRENCY_TOTAL_RETURN_1Y":
        start=day(p.get("period_start"))
        if not 350<=age(e,start)+1<=380:raise DataError("suivi ETF non annuel")
        fund=num(p.get("fund_total_return"),"fund_return",lo=-1)
        index=num(p.get("index_total_return"),"index_return",lo=-1)
        if fund is not None and index is not None:td=fund-index
    else:reasons.append("tracking_basis_unverified")
    return {"expense_ratio":exp,"top10_weight":top,"abs_tracking_difference":None if td is None else abs(td),"tracking_difference":td},reasons

def factor_score(k,x):
    if x is None:return None
    bad,good=ANCHORS[k]
    return min(100.,max(0.,100.*(x-bad)/(good-bad)))

def group_scores(metrics):
    out={}
    for group,ks in GROUPS.items():
        values=[factor_score(k,metrics.get(k)) for k in ks]
        out[group]=None if None in values else mean(values)
    return out

def horizon_scores(groups,weights):
    out={}
    for h,w in weights.items():
        if sum(w.values())!=100:raise DataError("poids invalides")
        missing=[k for k in w if groups.get(k) is None]
        coverage=sum(v for k,v in w.items() if k not in missing)
        out[h]={"score":None if missing else round(sum(groups[k]*v for k,v in w.items())/100,2),
                "coverage_pct":coverage,"missing_groups":missing,"weights_pct":w}
    return out

def analyze_fixture(doc, as_of):
    doc=must_dict(doc);a=iso_time(as_of)
    ident=doc.get("instrument_id");kind=doc.get("kind")
    if doc.get("mode")!="FIXTURE" or not isinstance(ident,str) or not ident.startswith("FICT:") or kind not in ("STOCK","ETF"):
        raise DataError("analyse numérique limitée aux fixtures isolées")
    currency=doc.get("currency")
    if currency!="USD":raise DataError("univers USD du pilote")
    if kind=="STOCK" and doc.get("fund") is not None or kind=="ETF" and doc.get("annual") is not None:
        raise DataError("fondamentaux action/ETF incompatibles")
    market,latest,issues=market_metrics(doc.get("market"),a,currency)
    other,reasons=annual_metrics(doc.get("annual"),a,currency,latest) if kind=="STOCK" else etf_metrics(doc.get("fund"),a,currency)
    metrics={**other,**market}
    groups=group_scores(metrics)
    w=STOCK_WEIGHTS if kind=="STOCK" else ETF_WEIGHTS
    scores=horizon_scores(groups,w)
    # A fixture score is for testing only, regardless of synthetic religious state.
    state=doc.get("fixture_compliance")
    if state not in ("SYNTHETIC_PASS","SYNTHETIC_BLOCK","SYNTHETIC_UNKNOWN"):raise DataError("état de test inconnu")
    return {"version":VERSION,"policy_id":POLICY_ID,"as_of":a,"mode":"FIXTURE","instrument_id":ident,
       "kind":kind,"currency":currency,"input_sha256":digest(doc),"latest_session":latest,
       "fixture_compliance":state,"metrics":{k:{"value":None if v is None else round(v,10),"unit":UNITS[k],"factor_score":None if k not in ANCHORS or v is None else round(factor_score(k,v),2)} for k,v in metrics.items()},
       "group_scores":{k:None if v is None else round(v,2) for k,v in groups.items() if k in set().union(*(set(x) for x in w.values()))},
       "horizons":scores,"issues":sorted(set(issues+reasons)),
       "research_status":"FIXTURE_COMPLETE" if all(v["score"] is not None for v in scores.values()) else "FIXTURE_INCOMPLETE",
       "purchase_real":False,"purchase_simulated":False,"order":None}

def analyze_bundle(bundle,a):
    bundle=must_dict(bundle)
    docs=bundle.get("instruments")
    if not isinstance(docs,list) or len(docs)>1000:raise DataError("lot invalide")
    results=[analyze_fixture(d,a) for d in docs]
    if len({x["instrument_id"] for x in results})!=len(results):raise DataError("instruments dupliqués")
    # Ranking is separated by type, horizon and strictly synthetic PASS; no investment eligibility.
    ranks={}
    for kind in ("STOCK","ETF"):
        for horizon in STOCK_WEIGHTS:
            items=[{"instrument_id":r["instrument_id"],"score":r["horizons"][horizon]["score"]} for r in results if r["kind"]==kind and r["fixture_compliance"]=="SYNTHETIC_PASS" and r["horizons"][horizon]["score"] is not None]
            ranks[kind+":"+horizon]=sorted(items,key=lambda r:(-r["score"],r["instrument_id"]))
    return {"version":VERSION,"as_of":iso_time(a),"mode":"FIXTURE","instruments":results,"fixture_rankings":ranks,"purchase_real":False,"purchase_simulated":False}

def read_only_db(path):
    c=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA query_only=ON")
    if c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]!=DATA_VERSION:
        c.close();raise DataError("version base phase 3 incompatible")
    return c

REVENUE_TAGS={"Revenues","SalesRevenueNet","RevenueFromContractWithCustomerExcludingAssessedTax"}
def sec_annual_diagnostics(rows, a):
    """Conservative partial accounting diagnostics. One annual accession,
    currency, period and exact facts; no substitutions across filings.
    Does not assert shareholder earnings, GAAP normalization or Sharia status.
    """
    a=iso_time(a)
    visible=[dict(x) for x in rows if x["taxonomy"]=="us-gaap" and x["unit"]=="USD"
             and x["form"] in ("10-K","10-K/A") and x["available_by"]<=a
             and x["filed_on"]<=a[:10] and x["end_on"]<=x["filed_on"]]
    ann=[x for x in visible if x["tag"] in REVENUE_TAGS and x["start_on"] is not None
         and 350<=age(x["end_on"],x["start_on"])+1<=380]
    empty={"status":"NO_COHERENT_ANNUAL","metrics":{},"reason":"no_annual_revenue"}
    if not ann:return empty
    end=max(x["end_on"] for x in ann)
    if age(a[:10],end)>MAX_ANNUAL_AGE:return {**empty,"reason":"annual_stale"}
    filing=max(x["filed_on"] for x in ann if x["end_on"]==end)
    candidates=[x for x in ann if x["end_on"]==end and x["filed_on"]==filing]
    pairs={(x["accession"],x["start_on"]) for x in candidates}
    if len(pairs)!=1:return {**empty,"reason":"ambiguous_annual_accession_or_period"}
    accession,start=next(iter(pairs))
    if any(x["form"]=="10-K/A" and x["end_on"]==end and x["filed_on"]>=filing and x["accession"]!=accession for x in visible):
        return {**empty,"reason":"amendment_requires_review"}
    chosen=[x for x in visible if x["accession"]==accession and x["filed_on"]==filing]
    ids={}
    def one(name,tags,s,e):
        selected=[x for x in chosen if x["tag"] in tags and x["start_on"]==s and x["end_on"]==e]
        values={dec(x["value_text"]) for x in selected}
        if len(values)!=1:return None
        ids[name]=sorted({x["id"] for x in selected})
        return float(next(iter(values)))
    rev=one("revenue",REVENUE_TAGS,start,end)
    if rev is None or rev<0:return {**empty,"reason":"annual_revenue_conflict_or_invalid"}
    prev_periods={(x["start_on"],x["end_on"]) for x in chosen if x["tag"] in REVENUE_TAGS and x["start_on"] is not None
                  and age(start,x["end_on"])==1 and 350<=age(x["end_on"],x["start_on"])+1<=380}
    prior=one("prior_revenue",REVENUE_TAGS,*next(iter(prev_periods))) if len(prev_periods)==1 else None
    operating=one("operating_income",{"OperatingIncomeLoss"},start,end)
    assets=one("assets",{"Assets"},None,end)
    liabilities=one("liabilities",{"Liabilities"},None,end)
    # No assumption of revenues, debt, income, or missing values from aliases.
    metrics={"operating_margin":safe_ratio(operating,rev),
             "liabilities_to_assets":safe_ratio(liabilities,assets) if liabilities is not None and liabilities>=0 else None,
             "revenue_growth":rev/prior-1 if prior is not None and prior>0 else None}
    return {"status":"PARTIAL_RAW_ANNUAL_DIAGNOSTICS","accession":accession,"period_start":start,"period_end":end,"filed_on":filing,
            "fact_ids":ids,"metrics":{k:None if v is None else round(v,10) for k,v in metrics.items()},
            "reason":"raw_us_gaap_diagnostics_not_normalized_not_scored"}

def real_audit(c,as_of):
    """Real bridge: as-of inventory of raw evidence. No unqualified raw price scoring."""
    a=iso_time(as_of)
    result=[]
    c.execute("BEGIN")
    try:
        # The v0.3 identity table has no known_at; only show identities with
        # documentary evidence available at a. No historical universe claimed.
        for ins in c.execute("SELECT * FROM instruments WHERE kind IN ('STOCK','ETF') ORDER BY id"):
            i=ins["id"]
            ev=c.execute("SELECT count(*) FROM observations WHERE instrument_id=? AND mode='RESEARCH' AND known_at<=?",(i,a)).fetchone()[0]
            factrows=c.execute("""SELECT f.* FROM facts f JOIN fetches x ON f.fetch_id=x.id
                WHERE f.instrument_id=? AND f.available_by<=? AND f.filed_on<=?
                AND x.retrieved_at<=? AND x.mode='RESEARCH' AND x.source_id='SEC' AND x.status='SUCCESS'""",(i,a,a[:10],a)).fetchall()
            fs=len(factrows)
            price=c.execute("""SELECT count(DISTINCT session_on),max(session_on) FROM prices
                WHERE instrument_id=? AND mode='RESEARCH' AND known_at<=? AND session_on<? AND currency=?""",(i,a,a[:10],ins["currency"])).fetchone()
            if ev==0 and fs==0 and price[0]==0:continue
            rr=review(c,i,a)
            excerpts=[{"evidence_id":x["id"],"source_url":x["source_url"],"reported_on":x["reported_on"]} for x in c.execute("SELECT id,source_url,reported_on FROM observations WHERE instrument_id=? AND mode='RESEARCH' AND kind='FILING_EXCERPT' AND known_at<=?",(i,a))]
            missing=["point_in_time_total_return_series_unqualified","exchange_calendar_unqualified","corporate_actions_unqualified"]
            missing+=["normalized_annual_figures_unqualified","market_cap_unqualified"] if ins["kind"]=="STOCK" else ["normalized_etf_metrics_unqualified","venue_unselected"]
            result.append({"instrument_id":i,"kind":ins["kind"],"currency":ins["currency"],"compliance_status":rr["status"],
                "documentary_observations":ev,"raw_sec_fact_rows":fs,"raw_price_sessions":price[0],"last_raw_session":price[1],
                "filing_excerpts":excerpts,"raw_annual_diagnostics":sec_annual_diagnostics(factrows,a) if ins["kind"]=="STOCK" else None,"missing":missing,"horizons":{h:{"score":None,"coverage_pct":0} for h in STOCK_WEIGHTS},
                "research_status":"UNSCORED_REAL_DATA","purchase_real":False,"purchase_simulated":False,"order":None})
        return {"version":VERSION,"as_of":a,"mode":"RESEARCH","instruments":result,"purchase_real":False,"purchase_simulated":False}
    finally:c.rollback()
