"""V0.5 synthetic portfolio laboratory. No brokerage or real-data execution."""
from __future__ import annotations
from dataclasses import dataclass,field
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_CEILING
from datetime import date
from .data import DataError, dec, day, iso_time, digest
from .analysis import analyze_fixture, POLICY_ID as ANALYSIS_POLICY

VERSION="0.5.0"
POLICY_ID="HQ-PORTFOLIO-0.5.0"
CENT=D(".01")
ZERO=D(0)
ONE=D(1)
INITIAL=D("1000.00")
MONTHLY=D("250.00")
def money(x): return x.quantize(CENT,rounding=ROUND_HALF_UP)
def ceilmoney(x): return x.quantize(CENT,rounding=ROUND_CEILING)
def n(x,lo=None,hi=None):
    v=dec(x)
    if lo is not None and v<lo or hi is not None and v>hi: raise DataError("nombre hors domaine")
    return v
def valid_id(x):
    return isinstance(x,str) and x.startswith("FICT:") and len(x)<=100
def exact_units(x):
    if type(x) is not int or not 1<=x<=1000000:raise DataError("quantité entière positive requise")
    return x
def wire(x):
    if isinstance(x,D):return format(x,"f")
    if isinstance(x,dict):return {k:wire(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [wire(v) for v in x]
    return x

@dataclass(frozen=True)
class Policy:
    code:str
    exposure:D
    stock_cap:D
    etf_cap:D
    alert:D|None
    etf_share:D
    horizon_weights:tuple
    cadence:int|None
POLICIES={
 "P":Policy("P",D(".50"),D(".05"),D(".30"),D(".10"),D(".80"),(75,25,0),None),
 "E":Policy("E",D(".75"),D(".08"),D(".35"),D(".15"),D(".70"),(50,35,15),10),
 "D":Policy("D",D(".95"),D(".12"),D(".45"),D(".20"),D(".65"),(20,30,50),5),
 "B":Policy("B",ONE,ZERO,ONE,None,ONE,(100,0,0),None),
}

@dataclass(frozen=True)
class Costs:
    fixed:D=D(".65")
    proportional:D=D(".001")
    spread_half:D=D(".0005")
    slippage:D=D(".0005")
    fx_markup:D=D(".001")
    min_notional:D=D("15")
    def __post_init__(self):
        if any(not isinstance(x,D) or not x.is_finite() or x<0 for x in (self.fixed,self.proportional,self.spread_half,self.slippage,self.fx_markup,self.min_notional)):
            raise DataError("coûts invalides")
        if self.proportional+self.spread_half+self.slippage+self.fx_markup>=ONE:raise DataError("coûts excessifs")
    def trade(self,qty,usd,fx):
        exact_units(qty)
        if usd<=0 or fx<=0:raise DataError("cours/change invalides")
        base=money(qty*usd*fx)
        commission=ceilmoney(self.fixed+base*self.proportional)
        spread=ceilmoney(base*self.spread_half)
        slip=ceilmoney(base*self.slippage)
        exchange=ceilmoney(base*self.fx_markup)
        return {"gross_eur":base,"commission_eur":commission,"spread_eur":spread,"slippage_eur":slip,
                "fx_cost_eur":exchange,"cost_eur":commission+spread+slip+exchange}

@dataclass
class Account:
    policy:Policy
    cash:D=ZERO
    contributed:D=ZERO
    positions:dict=field(default_factory=dict)
    ledger:list=field(default_factory=list)
    event_ids:set=field(default_factory=set)
    costs:D=ZERO
    dividends:D=ZERO
    twr:D=ONE
    peak:D=ONE
    max_dd:D=ZERO
    prior_nav:D=ZERO
    pause_reasons:set=field(default_factory=set)
    daily:list=field(default_factory=list)
    def emit(self,event_id,typ,stamp,**payload):
        if event_id in self.event_ids:raise DataError("événement dupliqué")
        self.event_ids.add(event_id)
        self.ledger.append(wire({"event_id":event_id,"type":typ,"at":stamp,**payload,"cash_after_eur":self.cash,"positions_after":dict(sorted(self.positions.items()))}))
    def deposit(self,event_id,amount,stamp):
        if event_id in self.event_ids:raise DataError("apport dupliqué")
        if amount<=0 or money(amount)!=amount:raise DataError("apport invalide")
        self.cash+=amount;self.contributed+=amount
        self.emit(event_id,"DEPOSIT",stamp,amount_eur=amount)
    def flag(self,reason,stamp,*,pause=False):
        if pause:self.pause_reasons.add(reason)
        self.emit(f"{self.policy.code}:flag:{stamp}:{reason}","ALERT",stamp,reason=reason,paused=pause)
    def exposure(self,quotes,fx):
        out={}
        for i,q in self.positions.items():
            if i not in quotes:raise DataError("valorisation impossible : cours détenu manquant")
            out[i]=money(q*quotes[i]*fx)
        return out
    def nav(self,quotes,fx):return self.cash+sum(self.exposure(quotes,fx).values(),ZERO)
    def risk(self,quotes,fx,kinds):
        pos=self.exposure(quotes,fx);nav=self.cash+sum(pos.values(),ZERO)
        reasons=[]
        if nav<=0:return ["NAV_NONPOSITIVE"]
        if sum(pos.values(),ZERO)>self.policy.exposure*nav:reasons.append("EXPOSURE_CAP")
        for i,v in pos.items():
            cap=self.policy.stock_cap if kinds[i]=="STOCK" else self.policy.etf_cap
            if v>cap*nav:reasons.append("POSITION_CAP:"+i)
        return reasons

    def buy_reasons(self,i,qty,quotes,fx,kinds,status,costs):
        if self.pause_reasons:return ["ACCOUNT_PAUSED"]
        if status!="SYNTHETIC_PASS":return ["COMPLIANCE_BLOCK"]
        if i not in quotes:return ["QUOTE_MISSING"]
        if self.risk(quotes,fx,kinds):return ["PASSIVE_LIMIT_BREACH"]
        t=costs.trade(qty,quotes[i],fx)
        if t["gross_eur"]<costs.min_notional:return ["MIN_NOTIONAL"]
        if t["gross_eur"]+t["cost_eur"]>self.cash:return ["CASH"]
        pos=self.exposure(quotes,fx)
        pos[i]=money((self.positions.get(i,0)+qty)*quotes[i]*fx)
        cash=self.cash-t["gross_eur"]-t["cost_eur"]
        nav=cash+sum(pos.values(),ZERO)
        if nav<=0 or sum(pos.values(),ZERO)>self.policy.exposure*nav:return ["EXPOSURE_CAP"]
        cap=self.policy.stock_cap if kinds[i]=="STOCK" else self.policy.etf_cap
        if pos[i]>cap*nav:return ["POSITION_CAP:"+i]
        # Fees can increase weight of other positions.
        for j,v in pos.items():
            if v>(self.policy.stock_cap if kinds[j]=="STOCK" else self.policy.etf_cap)*nav:return ["POSITION_CAP:"+j]
        return []

    def trade(self,*,event_id,i,side,qty,signal_at,stamp,quotes,fx,kinds,status,costs,signal_id):
        if event_id in self.event_ids:raise DataError("transaction dupliquée")
        if not valid_id(i) or i not in kinds or kinds[i] not in ("STOCK","ETF"):raise DataError("instrument non synthétique")
        if side not in ("BUY","SELL"):raise DataError("sens invalide")
        exact_units(qty)
        if iso_time(stamp)<=iso_time(signal_at):raise DataError("exécution non postérieure au signal")
        if i not in quotes or fx<=0:raise DataError("cours/change non disponible")
        if side=="BUY":
            if self.policy.code=="B" and i!="FICT:ETF_A":raise DataError("benchmark fixe")
            reasons=self.buy_reasons(i,qty,quotes,fx,kinds,status,costs)
            if reasons:raise DataError(";".join(reasons))
        else:
            if self.pause_reasons or status!="SYNTHETIC_PASS":raise DataError("sortie à revoir, aucune liquidation automatique")
            if qty>self.positions.get(i,0):raise DataError("vente à découvert")
        t=costs.trade(qty,quotes[i],fx)
        if t["gross_eur"]<costs.min_notional:raise DataError("minimum d'ordre")
        delta=(-t["gross_eur"] if side=="BUY" else t["gross_eur"])-t["cost_eur"]
        if self.cash+delta<0:raise DataError("cash négatif")
        self.cash+=delta;self.costs+=t["cost_eur"]
        new=self.positions.get(i,0)+(qty if side=="BUY" else -qty)
        if new:self.positions[i]=new
        else:self.positions.pop(i,None)
        self.emit(event_id,"TRADE",stamp,instrument_id=i,side=side,quantity=qty,signal_id=signal_id,
                  signal_at=signal_at,quote_usd=quotes[i],fx_eur_per_usd=fx,compliance=status,delta_cash_eur=delta,**t)
    def split(self,i,factor,stamp):
        eid=f"{self.policy.code}:split:{stamp}:{i}"
        if eid in self.event_ids:raise DataError("split dupliqué")
        exact_units(factor)
        old=self.positions.get(i,0)
        if old:
            self.positions[i]=old*factor
            self.emit(eid,"SPLIT",stamp,instrument_id=i,factor=factor,old_quantity=old,new_quantity=self.positions[i])
    def dividend(self,i,usd,fx,stamp,fx_markup):
        eid=f"{self.policy.code}:dividend:{stamp}:{i}"
        if eid in self.event_ids:raise DataError("dividende dupliqué")
        q=self.positions.get(i,0)
        if q:
            gross=money(q*usd*fx);fee=ceilmoney(gross*fx_markup);net=gross-fee
            if net<0:raise DataError("dividende net négatif")
            self.cash+=net;self.costs+=fee;self.dividends+=net
            self.emit(eid,"DIVIDEND",stamp,instrument_id=i,quantity=q,usd_per_share=usd,fx_eur_per_usd=fx,
                      gross_eur=gross,fx_cost_eur=fee,net_eur=net,purification="UNQUANTIFIED_REVIEW_REQUIRED")
    def mark(self,day_,quotes,fx,deposit,kinds,stamp):
        nav=self.nav(quotes,fx)
        denominator=self.prior_nav+deposit
        if denominator<=0 or nav<=0:raise DataError("NAV non positive")
        self.twr*=nav/denominator
        self.peak=max(self.peak,self.twr)
        dd=ONE-self.twr/self.peak;self.max_dd=max(self.max_dd,dd)
        if self.policy.alert is not None and dd>=self.policy.alert and "DRAWDOWN" not in self.pause_reasons:
            self.flag("DRAWDOWN",stamp,pause=True)
        for why in self.risk(quotes,fx,kinds):
            self.flag("PASSIVE_"+why,stamp)
        self.prior_nav=nav
        self.daily.append(wire({"date":day_,"nav_eur":nav,"cash_eur":self.cash,"contributed_eur":self.contributed,
            "risky_eur":nav-self.cash,"twr_index":self.twr,"drawdown":dd,"fees_eur":self.costs,
            "paused":bool(self.pause_reasons),"pause_reasons":sorted(self.pause_reasons),"positions":dict(sorted(self.positions.items()))}))
    def report(self):
        return wire({"profile":self.policy.code,"end_nav_eur":self.prior_nav,"contributed_eur":self.contributed,
          "cash_eur":self.cash,"pnl_unpurified_before_tax_eur":self.prior_nav-self.contributed,"twr_pct":money((self.twr-ONE)*100),
          "max_drawdown_pct":money(self.max_dd*100),"cost_eur":self.costs,"dividends_net_fx_eur":self.dividends,
          "trade_count":sum(x["type"]=="TRADE" for x in self.ledger),
          "buy_count":sum(x["type"]=="TRADE" and x["side"]=="BUY" for x in self.ledger),
          "sell_count":sum(x["type"]=="TRADE" and x["side"]=="SELL" for x in self.ledger),
          "positions":self.positions,"pause_reasons":sorted(self.pause_reasons),
          "purification_status":"NOT_QUANTIFIED_REVIEW_REQUIRED","ledger":self.ledger,"daily":self.daily})

def targets(policy, scored, states, kinds):
    """Fixed ranks, two per kind, capped weight, unused budget retained in cash."""
    if policy.code=="B":
        return {"FICT:ETF_A":ONE} if states.get("FICT:ETF_A")=="SYNTHETIC_PASS" else {}
    output={}; h=("long","medium","short")
    for kind,share,cap in (("ETF",policy.etf_share,policy.etf_cap),("STOCK",ONE-policy.etf_share,policy.stock_cap)):
        candidates=[]
        for i,r in scored.items():
            if kinds[i]!=kind or states.get(i)!="SYNTHETIC_PASS":continue
            if any(r["horizons"][x]["score"] is None for x in h):continue
            value=sum(D(str(r["horizons"][x]["score"]))*w for x,w in zip(h,policy.horizon_weights))/100
            candidates.append((i,value))
        ranked=sorted(candidates,key=lambda x:(-x[1],x[0]))[:2]
        for (i,_),rank_weight in zip(ranked,(D(".60"),D(".40"))):
            output[i]=min(cap,policy.exposure*share*rank_weight)
    return output

def replay_check(account):
    """Rebuild cash, positions and costs independently from append-only events."""
    cash=ZERO;pos={};fees=ZERO;contributed=ZERO;seen=set()
    for e in account["ledger"]:
        if e["event_id"] in seen:raise DataError("identifiant dupliqué au replay")
        seen.add(e["event_id"])
        typ=e["type"]
        if typ=="DEPOSIT":cash+=D(e["amount_eur"]);contributed+=D(e["amount_eur"])
        elif typ=="TRADE":
            i=e["instrument_id"];q=e["quantity"];exact_units(q)
            if iso_time(e["at"])<=iso_time(e["signal_at"]):raise DataError("temporalité trade")
            if e["compliance"]!="SYNTHETIC_PASS":raise DataError("trade non-conforme")
            gross=money(q*D(e["quote_usd"])*D(e["fx_eur_per_usd"]))
            if e["side"] not in ("BUY","SELL"):raise DataError("sens")
            fee=sum((D(e[k]) for k in ("commission_eur","spread_eur","slippage_eur","fx_cost_eur")),ZERO)
            delta=(gross if e["side"]=="SELL" else -gross)-fee
            if gross!=D(e["gross_eur"]) or fee!=D(e["cost_eur"]) or delta!=D(e["delta_cash_eur"]):raise DataError("trade incohérent")
            cash+=delta;fees+=fee;pos[i]=pos.get(i,0)+(q if e["side"]=="BUY" else -q)
            if not pos[i]:del pos[i]
        elif typ=="DIVIDEND":
            if pos.get(e["instrument_id"],0)!=e["quantity"]:raise DataError("dividende quantité")
            gross=money(e["quantity"]*D(e["usd_per_share"])*D(e["fx_eur_per_usd"]))
            if gross!=D(e["gross_eur"]) or gross-D(e["fx_cost_eur"])!=D(e["net_eur"]):raise DataError("dividende incohérent")
            cash+=D(e["net_eur"]);fees+=D(e["fx_cost_eur"])
        elif typ=="SPLIT":
            i=e["instrument_id"]
            if pos.get(i,0)!=e["old_quantity"] or e["new_quantity"]!=e["old_quantity"]*e["factor"]:raise DataError("split incohérent")
            pos[i]*=e["factor"]
        elif typ not in ("ALERT","SIGNAL","REJECT"):raise DataError("événement inconnu")
        if cash<0 or any(q<=0 or type(q)is not int for q in pos.values()):raise DataError("état invalide")
        if cash!=D(e["cash_after_eur"]) or pos!=e["positions_after"]:raise DataError("non réconciliation")
    if cash!=D(account["cash_eur"]) or fees!=D(account["cost_eur"]) or pos!=account["positions"] or contributed!=D(account["contributed_eur"]):raise DataError("non réconciliation finale")
    return True
