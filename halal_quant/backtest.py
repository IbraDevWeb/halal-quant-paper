"""Phase 6: retrospective reference diagnostics, PIT evidence guard,
frozen protocol and synthetic prefix-invariance checks. No real execution.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from statistics import stdev
from math import sqrt
import hashlib,re
from urllib.parse import urlsplit
from .data import DataError, dec, day, iso_time, digest, strict_json
from .analysis import read_only_db, real_audit
from .portfolio import POLICIES, Costs, replay_check
from .simulation import simulate

VERSION="0.6.0"
ANNUAL_YEARS=list(range(2016,2026))
CAPS={"P":D(".50"),"E":D(".75"),"D":D(".95")}
ONE=D(1); ZERO=D(0)
FUND_IDS={"IE00B27YCN58","IE00B296QM64"}
POLICY_FILES=("halal_quant/analysis.py","halal_quant/compliance.py","halal_quant/data.py","halal_quant/portfolio.py","halal_quant/simulation.py","halal_quant/backtest.py")
EVIDENCE_TYPES={"MEMBERSHIP","CONFORMITY","ANNUAL_FINANCIALS","FUND_DOCUMENTS","DAILY_PRICE","DAILY_FX","SESSION_CALENDAR","CORPORATE_ACTION_COVERAGE","PURIFICATION"}
GLOBAL_TYPES={"DAILY_FX","SESSION_CALENDAR"}
PIT_POLICY="HQ-PIT-0.6.0"

def check_object(x):
    if not isinstance(x,dict):raise DataError("objet JSON requis")
    return x
def url_validate(s,host=None):
    if not isinstance(s,str):raise DataError("URL requise")
    p=urlsplit(s)
    if p.scheme!="https" or not p.hostname or p.username or p.password or (host is not None and p.hostname!=host):
        raise DataError("URL source invalide")
    return s
def num(s,lo=None,hi=None):
    v=dec(s)
    if (lo is not None and v<lo) or (hi is not None and v>hi):raise DataError("nombre hors domaine")
    return v
def pct(x):return round(float(x*100),4)
def money_index(v):return round(float(v*100),4)
def return_summary(returns):
    if not returns or any(x<=-ONE for x in returns):raise DataError("rendements invalides")
    ix=ONE;peak=ONE;maxdd=ZERO;series=[]
    for r in returns:
        ix*=ONE+r;peak=max(peak,ix);maxdd=max(maxdd,ONE-ix/peak);series.append(money_index(ix))
    return {"cumulative_pct":pct(ix-ONE),"cagr_pct":round((float(ix)**(1/len(returns))-1)*100,4),
            "max_drawdown_observed_pct":pct(maxdd),"negative_periods":sum(r<0 for r in returns),
            "worst_period_pct":pct(min(returns)),"best_period_pct":pct(max(returns)),
            "sample_volatility_pct":round(stdev(map(float,returns))*100,4) if len(returns)>1 else None,
            "index_base_100":series}

def annual_diagnostic(data):
    """Manual public factsheet annual returns; descriptive, not trade observations."""
    check_object(data)
    if data.get("mode")!="OBSERVED_ANNUAL_REFERENCE" or data.get("not_trade_data") is not True:raise DataError("mode de référence requis")
    captured=day(data.get("captured_on"));rates=data.get("fx")
    if not isinstance(rates,list) or len(rates)!=11:raise DataError("11 taux de change requis")
    fx={};fxdates={}
    for x in rates:
        y=x["year"];d=day(x["date"])
        if type(y) is not int or y in fx or y not in range(2015,2026) or d[:4]!=str(y) or d[5:7]!="12" or int(d[-2:])<28 or d>=captured:raise DataError("fin d'année FX invalide")
        url_validate(x["source_url"],"www.ecb.europa.eu")
        if x.get("unit")!="USD_PER_EUR":raise DataError("unité FX invalide")
        v=num(x["rate"],D(".01"),D("100"))
        fx[y]=v;fxdates[y]=d
    funds=data.get("funds")
    if not isinstance(funds,list) or len(funds)!=2 or {x.get("isin") for x in funds}!=FUND_IDS:raise DataError("identités des deux fonds requises")
    result=[]
    for f in funds:
        if f.get("currency")!="USD" or f.get("basis")!="NAV_TOTAL_RETURN" or f.get("historical_sharia_status")!="UNVERIFIED":raise DataError("base, devise ou statut historique invalide")
        url_validate(f["source_url"],"www.ishares.com")
        asof=day(f["factsheet_data_as_of"])
        if not "2025-12-31"<asof<=captured:raise DataError("date du document invalide")
        years=f.get("annual")
        if not isinstance(years,list) or [r.get("year") for r in years]!=ANNUAL_YEARS:raise DataError("années manquantes, dupliquées ou non ordonnées")
        usd=[];eurs=[];bench_usd=[];bench_eur=[];rows=[]
        for r in years:
            y=r["year"]
            x=num(r["fund_return_pct"],D("-99.999"),D("1000"))/100
            b=num(r["benchmark_return_pct"],D("-99.999"),D("1000"))/100
            # ECB USD/EUR = USD for 1 EUR. A USD asset translated into EUR
            # gains when EUR weakens, all else equal.
            e=(ONE+x)*fx[y-1]/fx[y]-ONE
            be=(ONE+b)*fx[y-1]/fx[y]-ONE
            usd.append(x);eurs.append(e);bench_usd.append(b);bench_eur.append(be)
            rows.append({"year":y,"usd_return_pct":pct(x),"eur_return_pct_approx":pct(e),"benchmark_usd_return_pct":pct(b),
                         "benchmark_eur_return_pct_approx":pct(be),"fx_start":str(fx[y-1]),"fx_end":str(fx[y]),"fx_start_date":fxdates[y-1],"fx_end_date":fxdates[y]})
        es=return_summary(eurs);bs=return_summary(bench_eur)
        for j,r in enumerate(rows):r["eur_index_base_100"]=es["index_base_100"][j]
        result.append({"isin":f["isin"],"name":f["name"],"source_url":f["source_url"],
             "usd":return_summary(usd),"eur_approx":es,"benchmark_usd":return_summary(bench_usd),"benchmark_eur_approx":bs,
             "mean_tracking_difference_usd_pp":pct(sum((x-b for x,b in zip(usd,bench_usd)),ZERO)/len(usd)),
             "annual_rows":rows,"historical_sharia_status":"UNVERIFIED",
             "hypothetical_annual_cap_mix_eur":{k:return_summary([cap*r for r in eurs]) for k,cap in CAPS.items()}})
    return {"version":VERSION,"mode":"OBSERVED_ANNUAL_REFERENCE_DIAGNOSTIC","captured_on":captured,"years":ANNUAL_YEARS,
            "input_sha256":digest(data),"funds":result,"purchase_real":False,"purchase_simulated":False,
            "historical_active_backtest":False,"real_strategy_trade_count":0,
            "limitations":["NAV total return rounded by publisher; not tradable bid/ask","ECB year-end indicative conversion, not executable, unaligned exact times",
              "annual-only drawdown, not daily/intraday risk","no monthly deposits, taxes, personal trade costs or purification",
              "cap mixes rebalanced once yearly frictionless, cash zero return, not actual realized exposure or executable benchmark",
              "historical conformity and selection not established"]}

def validate_record(x):
    """Structural check only: does not authenticate a claim or confer approval."""
    check_object(x)
    kind=x.get("kind")
    if kind not in EVIDENCE_TYPES:raise DataError("type de preuve inconnu")
    ident=x.get("instrument_id")
    if not isinstance(ident,str) or not ident or len(ident)>100 or ((kind in GLOBAL_TYPES)!=(ident=="GLOBAL")):raise DataError("identité preuve invalide")
    effective=day(x.get("effective_on"));expires=day(x.get("valid_through"))
    if expires<effective:raise DataError("période preuve inversée")
    captured=iso_time(x.get("captured_at"));released=iso_time(x.get("released_at"))
    if released>captured or effective>captured[:10]:raise DataError("publication ou période future à la capture")
    source=url_validate(x.get("source_url"))
    basis=x.get("availability_basis")
    if basis not in ("ARCHIVED_PUBLICATION","CAPTURE_ONLY"):raise DataError("base de disponibilité inconnue")
    if basis=="ARCHIVED_PUBLICATION":
        proof=url_validate(x.get("archive_proof_url"))
        if not proof:raise DataError("preuve archive absente")
    elif x.get("archive_proof_url") is not None:raise DataError("ambiguïté de disponibilité")
    raw_hash=x.get("artifact_sha256")
    if not isinstance(raw_hash,str) or not re.fullmatch(r"[a-f0-9]{64}",raw_hash):raise DataError("empreinte SHA256 requise")
    if x.get("status") not in ("PASS","BLOCK","UNKNOWN","PRESENT"):raise DataError("état inconnu")
    if kind in ("MEMBERSHIP","CONFORMITY") and x["status"]=="PRESENT":raise DataError("statut historique non attesté")
    if kind=="CONFORMITY" and x.get("methodology")!="AAOIFI_REPORTED":raise DataError("méthode de conformité non identifiée")
    if not isinstance(x.get("rights_note"),str) or not x["rights_note"].strip():raise DataError("droits non documentés")
    if not isinstance(x.get("description"),str) or not x["description"].strip():raise DataError("description absente")
    available=released if basis=="ARCHIVED_PUBLICATION" else captured
    return {**x,"effective_on":effective,"valid_through":expires,"released_at":released,"captured_at":captured,"available_at":available}

def select_evidence(records, instrument_id, kind, session, as_of):
    """No forward lookup, no stale carry, no silent conflict resolution."""
    d=day(session);a=iso_time(as_of)
    if d!=a[:10]:raise DataError("cutoff obligatoire le jour UTC de la séance")
    checked=[validate_record(x) for x in records]
    # Select last effective revision known at cutoff; a restrictive/expired new
    # revision must not silently resurrect an older positive record.
    candidates=[x for x in checked if x["instrument_id"]==instrument_id and x["kind"]==kind and x["effective_on"]<=d and x["available_at"]<=a]
    if not candidates:return {"status":"MISSING","record":None}
    latest=max(x["effective_on"] for x in candidates)
    effective=[x for x in candidates if x["effective_on"]==latest]
    newest=max(x["available_at"] for x in effective)
    revisions=[x for x in effective if x["available_at"]==newest]
    unique={digest(x):x for x in revisions}
    if len(unique)!=1:return {"status":"CONFLICT","record":None}
    r=next(iter(unique.values()))
    if r["valid_through"]<d:return {"status":"STALE","record":None}
    return {"status":r["status"],"record":r}

def audit_readiness(db_path,as_of,records=None):
    """Audit the existing real registry. Never promote current documents into PIT evidence."""
    recs=[] if records is None else records
    if not isinstance(recs,list):raise DataError("registre de preuves requis")
    for x in recs:validate_record(x)
    a=iso_time(as_of)
    c=read_only_db(db_path)
    try:previous=real_audit(c,a)
    finally:c.close()
    out=[]
    for x in previous["instruments"]:
        needed=["MEMBERSHIP","CONFORMITY","DAILY_PRICE","DAILY_FX","SESSION_CALENDAR","CORPORATE_ACTION_COVERAGE","PURIFICATION",
                "ANNUAL_FINANCIALS" if x["kind"]=="STOCK" else "FUND_DOCUMENTS"]
        checks={}
        for k in needed:
            status=select_evidence(recs,"GLOBAL" if k in GLOBAL_TYPES else x["instrument_id"],k,a[:10],a)["status"]
            checks[k]=status
        out.append({"instrument_id":x["instrument_id"],"kind":x["kind"],"v0_3_current_status":x["compliance_status"],
            "documentary_observations":x["documentary_observations"],"raw_sec_fact_rows":x["raw_sec_fact_rows"],
            "raw_price_sessions":x["raw_price_sessions"],"structural_checks_at_audit_date":checks,
            "real_backtest_authorized":False,"reason":"historical coverage, authenticity, licensing and religious approval require independent verification"})
    return {"version":VERSION,"as_of":a,"mode":"REAL_DATA_READINESS_AUDIT","instruments":out,
            "records_submitted":len(recs),"qualified_daily_market_rows":0,"historical_conformity_qualified":0,
            "real_backtest_status":"BLOCKED_NOT_QUALIFIED","real_strategy_trade_count":0,"purchase_real":False}

def hash_files(root):
    root=Path(root)
    return {p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in POLICY_FILES}
def protocol(root):
    return {"version":VERSION,"protocol_id":"HQ-BACKTEST-0.6.0","created_on":"2026-12-22",
        "policy_hashes":hash_files(root),
        "partition_plan":[{"role":"development","start":"2016-01-01","end":"2020-12-31"},
          {"role":"validation","start":"2021-01-01","end":"2022-12-31"},
          {"role":"retrospective_test_candidate","start":"2023-01-01","end":"2025-12-31"}],
        "warmup_min_sessions":253,"planned_monthly_deposit_eur":250,"initial_eur":1000,
        "parameter_changes":"none during trial; new protocol hash plus append-only trial registry before changes",
        "planned_variants":["baseline","double_execution_cost","one_session_execution_delay","missing_or_stale_data","status_change","stress"],
        "planned_references":["passive verified investable Islamic fund","cash+reference exposure matched; same costs/flows"],
        "required_pit_evidence_types":sorted(EVIDENCE_TYPES),"pre_registration_status":"LOCAL_PROTOCOL_SNAPSHOT_NOT_INDEPENDENTLY_TIME_STAMPED",
        "historical_test_independent_holdout":False,
        "notes":"Annual references already observed, no claim of untouched out-of-sample market; real backtest blocked. Future prospective period required.",
        "real_execution":False}
def verify_protocol(doc,root):
    expected=protocol(root)
    if doc!=expected:raise DataError("protocole ou moteur modifié")
    return True

def prefix_invariance(scenario,full,cut,costs=None):
    if scenario.get("mode")!="FIXTURE" or full.get("mode")!="FIXTURE":raise DataError("test synthétique exclusivement")
    if digest(scenario)!=full.get("scenario_sha256"):raise DataError("scénario/résultat discordants")
    if type(cut) is not int or not 1<=cut<len(scenario["frames"]):raise DataError("coupe invalide")
    shortened=deepcopy(scenario);shortened["frames"]=shortened["frames"][:cut]
    rr=simulate(shortened,costs)
    end=rr["end"];checks={}
    for code,p in rr["portfolios"].items():
        old=full["portfolios"][code]
        checks[code]={"daily_identical":p["daily"]==old["daily"][:cut],
          "ledger_identical":p["ledger"]==[x for x in old["ledger"] if x["at"][:10]<=end]}
    ok=all(all(v.values()) for v in checks.values())
    if not ok:raise DataError("préfixe modifié par information future")
    return {"prefix_sessions":cut,"end":end,"checks":checks,"passed":ok}

def synthetic_metrics(r):
    if r.get("mode")!="FIXTURE" or r.get("is_market_backtest") is not False:raise DataError("résultat synthétique requis")
    out={}
    for key,p in r["portfolios"].items():
        replay_check(p);daily=p["daily"]
        prev=ONE;returns=[];exposure=[]
        for d in daily:
            ix=D(d["twr_index"]);returns.append(ix/prev-ONE);prev=ix
            exposure.append(D(d["risky_eur"])/D(d["nav_eur"]))
        total_notional=sum((D(e["gross_eur"]) for e in p["ledger"] if e["type"]=="TRADE"),ZERO)
        avg_nav=sum((D(x["nav_eur"]) for x in daily),ZERO)/len(daily)
        out[key]={"twr_pct":float(p["twr_pct"]),"drawdown_pct":float(p["max_drawdown_pct"]),
          "realized_average_exposure_pct":pct(sum(exposure,ZERO)/len(exposure)),
          "period_turnover_pct_of_avg_nav":pct(total_notional/avg_nav),
          "annualized_volatility_pct_diagnostic":round(stdev(map(float,returns))*sqrt(252)*100,4) if len(returns)>1 else None,
          "cost_eur":float(p["cost_eur"]),"trade_count":p["trade_count"],"mode":"FIXTURE"}
    return out
