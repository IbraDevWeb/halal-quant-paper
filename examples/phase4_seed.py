"""Deterministic synthetic examples; no actual issuer, fund or trading calendar."""
from datetime import date,timedelta
from math import sin,exp
from pathlib import Path
import json
ASOF="2026-12-21T16:00:00Z"
def days(n=280):
    d=date(2026,12,18);out=[]
    while len(out)<n:
        if d.weekday()<5:out.append(d.isoformat())
        d-=timedelta(days=1)
    return list(reversed(out))
def fmt(x):return format(x,".8f")
def market(drift,noise,tail,volume,n=280):
    s=days(n); bars=[];idx=100.
    for j,d in enumerate(s):
        idx*=exp(drift+noise*sin(j*1.72)+(tail if j>=n-21 else 0))
        bars.append({"session":d,"known_at":(date.fromisoformat(d)+timedelta(days=1)).isoformat()+"T06:00:00Z",
                 "close":fmt(idx/2),"total_return_index":fmt(idx),"volume":str(volume)})
    return {"currency":"USD","return_basis":"TOTAL_RETURN_FIXTURE","calendar_basis":"SYNTHETIC_SESSIONS","sessions":s,"bars":bars}
def annual(rev,prev,op,net,assets,liabilities,equity,cap):
    return {"currency":"USD","period_start":"2025-07-01","period_end":"2026-06-30","prior_start":"2024-07-01","prior_end":"2025-06-30",
            "filed_on":"2026-08-03","known_at":"2026-08-04T06:00:00Z",
            **{k:str(v) for k,v in zip(("revenue","prior_revenue","operating_income","net_income_common","assets","liabilities","equity_common"),(rev,prev,op,net,assets,liabilities,equity))},
            "market_cap":{"currency":"USD","session":"2026-12-18","known_at":"2026-12-19T06:00:00Z","value":str(cap)}}
def fund(expense,top10,fund_return,index_return):
    return {"currency":"USD","period_start":"2025-11-01","period_end":"2026-10-31","known_at":"2026-11-06T06:00:00Z",
            "expense_ratio":str(expense),"top10_weight":str(top10),"tracking_basis":"SAME_CURRENCY_TOTAL_RETURN_1Y",
            "fund_total_return":str(fund_return),"index_total_return":str(index_return)}
def item(code,kind,market_data,status="SYNTHETIC_PASS",**kw):
    return {"mode":"FIXTURE","instrument_id":"FICT:"+code,"kind":kind,"currency":"USD","fixture_compliance":status,"market":market_data,**kw}
def bundle():
    return {"instruments":[
        item("ACTION_A","STOCK",market(.00045,.008,-.0002,450000),annual=annual(120000000,100000000,30000000,22000000,150000000,40000000,110000000,250000000)),
        item("ACTION_B","STOCK",market(.0003,.012,.003,600000),annual=annual(105000000,100000000,14000000,9000000,150000000,95000000,55000000,300000000)),
        item("ACTION_C_BLOCK","STOCK",market(.001,.007,.004,900000),status="SYNTHETIC_BLOCK",annual=annual(140000000,100000000,41000000,35000000,160000000,32000000,128000000,220000000)),
        item("ACTION_D_INCOMPLETE","STOCK",market(.0001,.008,0,10000,63),status="SYNTHETIC_UNKNOWN",annual=annual(90000000,85000000,5000000,-1000000,100000000,80000000,20000000,200000000)),
        item("ETF_A","ETF",market(.0003,.006,.0001,500000),fund=fund(.002,.20,.08,.083)),
        item("ETF_B","ETF",market(.0005,.015,.003,250000),fund=fund(.006,.48,.12,.128)),
    ]}
if __name__=="__main__":
    Path(__file__).with_name("phase4_fixtures.json").write_text(json.dumps(bundle(),indent=2,ensure_ascii=False)+"\n")
