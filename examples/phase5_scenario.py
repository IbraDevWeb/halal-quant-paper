"""Artificial future-labelled dates only; completely synthetic USD assets,
FX, prices, corporate actions and status transitions; not a forecast."""
from datetime import date,timedelta
from math import sin,exp
from copy import deepcopy
from examples.phase4_seed import bundle as phase4_bundle
from halal_quant.portfolio import Costs,D
from halal_quant.simulation import simulate
from pathlib import Path
import json
def sessions(end="2027-06-30"):
    d=date(2026,12,21)
    out=[]
    while d<=date.fromisoformat(end):
        if d.weekday()<5:out.append(d.isoformat())
        d+=timedelta(days=1)
    return out
def scenario(stress=False,end="2027-06-30"):
    items=phase4_bundle()["instruments"]
    prior={r["instrument_id"]:float(r["market"]["bars"][-1]["close"]) for r in items}
    kinds={r["instrument_id"]:r["kind"] for r in items}
    ixs=list(prior)
    f=[]
    for j,d in enumerate(sessions(end)):
        # Ordered fictional stress/rebound regimes, not sampled market data.
        if j<30:regime=.0018
        elif j<63:regime=(-.024 if stress else -.006)
        elif j<100:regime=.0047
        else:regime=.0015
        splits={"FICT:ACTION_B":2} if d=="2027-04-01" else {}
        divs={"FICT:ETF_A":"0.40"} if d=="2027-03-15" else ({"FICT:ACTION_A":"0.22","FICT:ETF_B":"0.25"} if d=="2027-06-01" else {})
        op={};cl={};vol={}
        for k,i in enumerate(ixs):
            beta=[1.05,1.35,1.50,1.20,.8,1.10][k]
            bias=[.0006,.0012,.003,-.001,.0004,.0007][k]
            noise=[.006,.010,.012,.008,.004,.008][k]
            start=prior[i]/splits.get(i,1)-float(divs.get(i,"0"))
            open_=max(.5,start*exp(beta*regime*.35+noise*.30*sin(j*.91+k)))
            close_=max(.5,open_*exp(beta*regime*.65+bias+noise*sin(j*1.63+k*.6)))
            op[i]=format(open_,".4f");cl[i]=format(close_,".4f")
            prior[i]=float(cl[i])
            vol[i]=[450000,600000,900000,10000,500000,250000][k]
        fx=.92+.025*sin(j*.05)-(.025 if stress and 30<=j<63 else 0)
        updates={}
        if d in ("2027-02-01","2027-05-03"):
            e=(date.fromisoformat(d).replace(day=1)-timedelta(days=1))
            p=date(e.year-1,e.month,e.day)+timedelta(days=1)
            for i,fee,con,ret,idx in (("FICT:ETF_A",".002",".20",".080",".083"),("FICT:ETF_B",".006",".48",".12",".128")):
                # The strict decimal parser expects a leading zero.
                updates[i]={"currency":"USD","period_start":p.isoformat(),"period_end":e.isoformat(),
                   "known_at":d+"T07:00:00Z","expense_ratio":"0"+fee,"top10_weight":"0"+con,
                   "tracking_basis":"SAME_CURRENCY_TOTAL_RETURN_1Y","fund_total_return":"0"+ret,"index_total_return":"0"+idx}
        f.append({"date":d,"open_usd":op,"close_usd":cl,"close_volume":vol,
                  "fx_open_eur_per_usd":format(fx,".6f"),"fx_close_eur_per_usd":format(fx+.001*sin(j*.8),".6f"),
                  "splits":splits,"dividends_usd":divs,"fund_updates":updates,
                  "status_at_signal":{},"status_at_open":{"FICT:ACTION_B":"SYNTHETIC_UNKNOWN"} if d=="2027-05-10" else {}})
    return {"mode":"FIXTURE","label":"stress_synthetic" if stress else "baseline_synthetic",
            "initial_documents":items,"frames":f}
if __name__=="__main__":
    root=Path(__file__).parent
    for name,s,c in [("base",scenario(),Costs()),("double_cost",scenario(),Costs(fixed=D("1.30"),proportional=D(".002"),spread_half=D(".001"),slippage=D(".001"),fx_markup=D(".002"))),("stress",scenario(True),Costs())]:
        r=simulate(s,c)
        if name in ("base","stress"):
            (root/f"phase5_{name}_scenario.json").write_text(json.dumps(s,ensure_ascii=False,indent=2)+"\n")
        (root/f"phase5_{name}_results.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
        print(name,r["sessions"])
        for k,x in r["portfolios"].items():print(k,x["end_nav_eur"],x["contributed_eur"],x["pnl_unpurified_before_tax_eur"],x["twr_pct"],x["max_drawdown_pct"],x["trade_count"],x["cost_eur"],x["pause_reasons"])
