"""Chronological synthetic execution harness for the phase-4 score."""
from __future__ import annotations
from copy import deepcopy
from datetime import date,timedelta
from decimal import Decimal as D
from .data import DataError, day, iso_time, digest
from .analysis import analyze_fixture, POLICY_ID as ANALYSIS_POLICY
from .portfolio import (VERSION,POLICY_ID,POLICIES,INITIAL,MONTHLY,Account,Costs,n,valid_id,targets,wire,
                       money,ZERO,ONE,replay_check,exact_units)

def stamps(d):
    return [d+"T"+h+"Z" for h in ("08:00:00","14:30:00","21:00:00")]
def next_capture(d):
    return (date.fromisoformat(d)+timedelta(days=1)).isoformat()+"T06:00:00Z"
def state_check(s):
    if s not in ("SYNTHETIC_PASS","SYNTHETIC_BLOCK","SYNTHETIC_UNKNOWN"):raise DataError("statut fictif invalide")
    return s
def check_document(i,r):
    if not valid_id(i) or r.get("instrument_id")!=i or r.get("mode")!="FIXTURE" or r.get("currency")!="USD" or r.get("kind") not in ("STOCK","ETF"):
        raise DataError("univers fictif USD requis")
    state_check(r.get("fixture_compliance"))
def scores_at(docs,states,signal_at):
    out={}
    for i,doc in docs.items():
        check_document(i,doc)
        latest=doc["market"]["bars"][-1]
        if latest["session"]>=signal_at[:10] or iso_time(latest["known_at"])>iso_time(signal_at):
            raise DataError("barre non disponible au signal")
        x=deepcopy(doc);x["fixture_compliance"]=states[i]
        out[i]=analyze_fixture(x,signal_at)
    return out

def reject(a,i,side,reason,stamp,signal_id,qty=0):
    a.emit(f"{signal_id}:reject:{side}:{i}","REJECT",stamp,instrument_id=i,side=side,quantity=qty,reason=reason,signal_id=signal_id)
def pause_held(a,states,stamp):
    for i in sorted(a.positions):
        reason="COMPLIANCE_REVIEW:"+i
        if states.get(i)!="SYNTHETIC_PASS" and reason not in a.pause_reasons:a.flag(reason,stamp,pause=True)

def rebalance(a,w,scored,states,kinds,quotes,fx,costs,signal,stamp,signal_id):
    pause_held(a,states,stamp)
    if a.pause_reasons:
        reject(a,"ACCOUNT","BUY","ACCOUNT_PAUSED:"+",".join(sorted(a.pause_reasons)),stamp,signal_id)
        return
    if a.policy.code!="B" and any(i not in scored or any(v["score"] is None for v in scored[i]["horizons"].values()) for i in a.positions):
        reject(a,"ACCOUNT","BUY","HELD_SCORE_MISSING_REVIEW",stamp,signal_id);return
    nav=a.nav(quotes,fx)
    desired={i:int(nav*weight/(quotes[i]*fx)) for i,weight in w.items() if i in quotes}
    if a.policy.code=="B":
        # Passive: retain the original fixed fund; buy with available cash only.
        desired["FICT:ETF_A"]=a.positions.get("FICT:ETF_A",0)+int(a.cash/(quotes["FICT:ETF_A"]*fx)) if "FICT:ETF_A" in w and "FICT:ETF_A" in quotes else a.positions.get("FICT:ETF_A",0)
    else:
        for i in sorted(list(a.positions)):
            q=a.positions[i]-desired.get(i,0)
            if q<=0:continue
            if i not in quotes:reject(a,i,"SELL","QUOTE_MISSING",stamp,signal_id,q);continue
            try:a.trade(event_id=f"{signal_id}:SELL:{i}",i=i,side="SELL",qty=q,signal_at=signal,stamp=stamp,
                quotes=quotes,fx=fx,kinds=kinds,status=states[i],costs=costs,signal_id=signal_id)
            except DataError as e:reject(a,i,"SELL",str(e),stamp,signal_id,q)
    # Weights are combined before sizing; no triple counting of the same share.
    for i in sorted(w,key=lambda i:(-w[i],i)):
        if i not in quotes:reject(a,i,"BUY","QUOTE_MISSING",stamp,signal_id);continue
        proposed=desired.get(i,0)-a.positions.get(i,0)
        if proposed<=0:continue
        if states[i]!="SYNTHETIC_PASS":reject(a,i,"BUY","COMPLIANCE_BLOCK_AT_EXECUTION",stamp,signal_id,proposed);continue
        if proposed>1000000:raise DataError("taille hors laboratoire")
        q=proposed;first=None
        while q>0:
            reasons=a.buy_reasons(i,q,quotes,fx,kinds,states[i],costs)
            if not reasons:break
            if first is None:first=reasons[0]
            if reasons[0] in ("ACCOUNT_PAUSED","PASSIVE_LIMIT_BREACH","COMPLIANCE_BLOCK","MIN_NOTIONAL"):q=0;break
            q-=1
        if not q:reject(a,i,"BUY",first or "SIZE_INFEASIBLE",stamp,signal_id,proposed);continue
        a.trade(event_id=f"{signal_id}:BUY:{i}",i=i,side="BUY",qty=q,signal_at=signal,stamp=stamp,
                quotes=quotes,fx=fx,kinds=kinds,status=states[i],costs=costs,signal_id=signal_id)

def parse_quotes(f,key,ids):
    src=f.get(key)
    if not isinstance(src,dict) or not set(src)<=set(ids):raise DataError("univers de prix inconnu")
    return {i:n(v,D(".01"),D("100000")) for i,v in src.items()}

def simulate(scenario,costs=None,policies=None):
    if scenario.get("mode")!="FIXTURE":raise DataError("simulation exclusivement fictive")
    costs=costs or Costs();policies=policies or POLICIES
    if set(policies)!=set(POLICIES) or any(policies[k]!=POLICIES[k] for k in POLICIES):raise DataError("politique non reconnue")
    raw=scenario.get("initial_documents")
    if not isinstance(raw,list) or not raw:raise DataError("dossiers absents")
    docs={d["instrument_id"]:deepcopy(d) for d in raw}
    if len(docs)!=len(raw):raise DataError("instruments dupliqués")
    for i,r in docs.items():check_document(i,r)
    if "FICT:ETF_A" not in docs or docs["FICT:ETF_A"]["kind"]!="ETF":raise DataError("benchmark fixe absent")
    kinds={i:d["kind"] for i,d in docs.items()}
    states={i:d["fixture_compliance"] for i,d in docs.items()}
    capshares={i:n(d["annual"]["market_cap"]["value"])/n(d["market"]["bars"][-1]["close"]) for i,d in docs.items() if kinds[i]=="STOCK"}
    accounts={k:Account(p) for k,p in policies.items()}
    frames=scenario.get("frames")
    if not isinstance(frames,list) or not frames or len(frames)>500:raise DataError("calendrier fictif invalide")
    dates=[day(f["date"]) for f in frames]
    if dates!=sorted(set(dates)):raise DataError("séances dupliquées/désordonnées")
    expected=[];d=date.fromisoformat(dates[0]);last=date.fromisoformat(dates[-1])
    while d<=last:
        if d.weekday()<5:expected.append(d.isoformat())
        d+=timedelta(days=1)
    if expected!=dates:raise DataError("trou de calendrier synthétique")
    for i,d in docs.items():
        if d["market"]["bars"][-1]["session"]>=dates[0]:raise DataError("historique chevauchant la simulation")
        # phase-4 fixture already validates raw series/calendar/availability.
    prior_month=None
    for step,f in enumerate(frames):
        d=dates[step];sig,fill,close=stamps(d)
        # Phase 1: information released by signal cutoff; no current-session price used.
        for i,s in f.get("status_at_signal",{}).items():
            if i not in docs:raise DataError("instrument inconnu")
            states[i]=state_check(s)
        for i,update in f.get("fund_updates",{}).items():
            if i not in docs or kinds[i]!="ETF" or iso_time(update["known_at"])>iso_time(sig):raise DataError("mise à jour de fonds future/invalide")
            docs[i]["fund"]=deepcopy(update)
        scored=scores_at(docs,states,sig)
        month=d[:7];flow=INITIAL if step==0 else MONTHLY if month!=prior_month else ZERO
        prior_month=month
        signals={}
        for code,a in accounts.items():
            if flow:a.deposit(f"{code}:deposit:{d}",flow,sig)
            pause_held(a,states,sig)
            due=step==0 or bool(flow) or (a.policy.cadence is not None and step%a.policy.cadence==0)
            if due:
                w=targets(a.policy,scored,states,kinds);sid=f"{code}:signal:{d}"
                compact={i:{"horizons":{h:v["score"] for h,v in r["horizons"].items()},"input_sha256":r["input_sha256"],"status":states[i]}
                      for i,r in scored.items()}
                a.emit(sid,"SIGNAL",sig,policy_id=POLICY_ID,analysis_policy=ANALYSIS_POLICY,targets=w,scores=compact)
                signals[code]=(w,sid)
        # Phase 2: open quotes, execution-time recheck, corporate actions.
        op=parse_quotes(f,"open_usd",docs);fx=n(f["fx_open_eur_per_usd"],D(".01"),D("5"))
        for i,s in f.get("status_at_open",{}).items():
            if i not in docs:raise DataError("instrument inconnu")
            states[i]=state_check(s)
        splits=f.get("splits",{});divs=f.get("dividends_usd",{})
        if not (set(splits)|set(divs))<=set(docs) or set(splits)&set(divs):raise DataError("événements non supportés")
        for i,factor in splits.items():
            exact_units(factor)
            if factor<2 or factor>10 or i not in capshares:raise DataError("split non supporté")
            capshares[i]*=factor
            for a in accounts.values():a.split(i,factor,fill)
        for i,amount in divs.items():
            amount=n(amount,D(".001"),D("100"))
            for a in accounts.values():a.dividend(i,amount,fx,fill,costs.fx_markup)
        for code,a in accounts.items():
            pause_held(a,states,fill)
            # A missing held quote stops the run, never a zero/fabricated NAV.
            open_nav=a.nav(op,fx)
            denominator=a.prior_nav+flow
            open_twr=a.twr*open_nav/denominator
            if a.policy.alert is not None and ONE-open_twr/max(a.peak,open_twr)>=a.policy.alert and "DRAWDOWN" not in a.pause_reasons:
                a.flag("DRAWDOWN",fill,pause=True)
            if code in signals:
                w,sid=signals[code];rebalance(a,w,scored,states,kinds,op,fx,costs,sig,fill,sid)
        # Phase 3: close prices mark-to-market, then make the new bars available
        # on the following UTC day (phase-4 conservative availability convention).
        cl=parse_quotes(f,"close_usd",docs);fxend=n(f["fx_close_eur_per_usd"],D(".01"),D("5"))
        for a in accounts.values():a.mark(d,cl,fxend,flow,kinds,close)
        if set(cl)!=set(docs) or set(f["close_volume"])!=set(docs):raise DataError("clôture ou volume manquant, série incomplète")
        for i,r in docs.items():
            lastbar=r["market"]["bars"][-1]
            prev=n(lastbar["close"],D(".01"));prev_tri=n(lastbar["total_return_index"],D(".000001"))
            # Gross synthetic total return, no double count in ledger: price is raw.
            tri=prev_tri*(cl[i]*splits.get(i,1)+n(divs.get(i,"0"),ZERO))/prev
            vol=f["close_volume"][i]
            if type(vol)is not int or vol<0:raise DataError("volume invalide")
            bar={"session":d,"known_at":next_capture(d),"close":str(cl[i]),"total_return_index":format(tri,".8f"),"volume":str(vol)}
            r["market"]["sessions"].append(d);r["market"]["bars"].append(bar)
            if i in capshares:
                r["annual"]["market_cap"]={"currency":"USD","session":d,"known_at":next_capture(d),"value":format(capshares[i]*cl[i],".4f")}
    reports={k:a.report() for k,a in accounts.items()}
    for r in reports.values():replay_check(r)
    return wire({"version":VERSION,"policy_id":POLICY_ID,"analysis_policy_id":ANALYSIS_POLICY,
        "mode":"FIXTURE","is_market_backtest":False,"scenario_sha256":digest(scenario),"start":dates[0],"end":dates[-1],
        "sessions":len(dates),"cost_policy":costs.__dict__,"portfolios":reports,"reconciled":True,
        "purchase_real":False,"broker_connected":False,"real_capital_eur":"0.00"})
