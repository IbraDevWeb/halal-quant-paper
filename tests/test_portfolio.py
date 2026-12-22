import copy,json,unittest
from decimal import Decimal as D
from pathlib import Path
from halal_quant.data import DataError,digest
from halal_quant.portfolio import (Account,Costs,POLICIES,INITIAL,MONTHLY,targets,money,replay_check,wire)
from halal_quant.simulation import simulate,scores_at
from examples.phase5_scenario import scenario
S="2026-12-21T08:00:00Z";T="2026-12-21T14:30:00Z";C="2026-12-21T21:00:00Z"
A="FICT:ACTION_A";B="FICT:ACTION_B";E="FICT:ETF_A";F="FICT:ETF_B";X="FICT:ACTION_C_BLOCK"
K={A:"STOCK",B:"STOCK",E:"ETF",F:"ETF",X:"STOCK"}
Q={i:D("10") for i in K};FX=D(".9")
def args(**kw):
    d=dict(event_id="test",i=E,side="BUY",qty=10,signal_at=S,stamp=T,quotes=Q,fx=FX,kinds=K,status="SYNTHETIC_PASS",costs=Costs(),signal_id="sig")
    d.update(kw);return d
def load(name):return json.loads(Path("examples",name).read_text())
class AccountTests(unittest.TestCase):
    def setUp(self):
        self.a=Account(POLICIES["P"]);self.a.deposit("initial",INITIAL,S)
    def test_cost_formula(self):
        c=Costs().trade(10,D("10"),D(".9"))
        self.assertEqual(c["gross_eur"],D("90.00"))
        self.assertEqual(c["commission_eur"],D(".74"))
        self.assertEqual(c["spread_eur"],D(".05"))
        self.assertEqual(c["slippage_eur"],D(".05"))
        self.assertEqual(c["fx_cost_eur"],D(".09"))
        self.assertEqual(c["cost_eur"],D(".93"))
    def test_cost_nonnegative(self):
        with self.assertRaises(DataError):Costs(fixed=D("-1"))
    def test_real_id_rejected(self):
        with self.assertRaises(DataError):self.a.trade(**args(i="XNAS:AAPL"))
    def test_unknown_status_rejected(self):
        with self.assertRaises(DataError):self.a.trade(**args(status="SYNTHETIC_UNKNOWN"))
    def test_noncompliant_rejected(self):
        with self.assertRaises(DataError):self.a.trade(**args(status="SYNTHETIC_BLOCK"))
    def test_no_future_or_equal_signal(self):
        with self.assertRaises(DataError):self.a.trade(**args(signal_at=T))
    def test_buy_reconciles(self):
        self.a.trade(**args());self.assertEqual(self.a.cash,D("909.07"));self.assertEqual(self.a.positions[E],10)
        self.assertEqual(self.a.nav(Q,FX),D("999.07"))
    def test_sell_reconciles(self):
        self.a.trade(**args())
        self.a.trade(**args(event_id="sell",side="SELL",qty=5))
        self.assertEqual(self.a.positions[E],5);self.assertEqual(self.a.cash,D("953.26"))
    def test_no_short(self):
        with self.assertRaises(DataError):self.a.trade(**args(side="SELL"))
    def test_no_fractional_or_negative(self):
        for q in (1.5,0,-1,True,"2"):
            with self.subTest(q=q):
                with self.assertRaises(DataError):self.a.trade(**args(qty=q))
    def test_min_order(self):
        with self.assertRaises(DataError):self.a.trade(**args(qty=1))
    def test_no_cash_overrun(self):
        with self.assertRaises(DataError):self.a.trade(**args(qty=200))
    def test_stock_cap_postfee(self):
        # 50 euros is exactly 5% pre-fee, but over cap after fees.
        q={**Q,A:D("50")}
        with self.assertRaises(DataError):self.a.trade(**args(i=A,qty=1,quotes=q,fx=D(1)))
    def test_etf_cap_postfee(self):
        with self.assertRaises(DataError):self.a.trade(**args(qty=34))
    def test_exposure_cap(self):
        self.a.trade(**args(i=E,qty=32))
        self.a.trade(**args(i=F,qty=20,event_id="other"))
        # 468 risky, another 36 would exceed 50% exposure.
        with self.assertRaises(DataError):self.a.trade(**args(i=A,qty=4,event_id="stock"))
    def test_passive_overweight_blocks_new_buy(self):
        self.a.trade(**args(i=E,qty=32))
        changed={**Q,E:D("30")}
        self.assertTrue(self.a.risk(changed,FX,K))
        with self.assertRaises(DataError):self.a.trade(**args(i=F,qty=5,event_id="other",quotes=changed))
    def test_paused_no_buy_or_sell(self):
        self.a.trade(**args());self.a.pause_reasons.add("DRAWDOWN")
        for side in ("BUY","SELL"):
            with self.assertRaises(DataError):self.a.trade(**args(side=side,event_id=side))
    def test_unavailable_quote(self):
        with self.assertRaises(DataError):self.a.trade(**args(quotes={}))
    def test_held_price_missing_nav(self):
        self.a.trade(**args())
        with self.assertRaises(DataError):self.a.nav({},FX)
    def test_duplicate_trade_id_atomic(self):
        self.a.trade(**args());cash=self.a.cash
        with self.assertRaises(DataError):self.a.trade(**args())
        self.assertEqual(self.a.cash,cash)
    def test_duplicate_deposit_atomic(self):
        with self.assertRaises(DataError):self.a.deposit("initial",INITIAL,S)
        self.assertEqual(self.a.cash,INITIAL)
    def test_split_units_preserves_value(self):
        self.a.trade(**args());nav=self.a.nav(Q,FX)
        self.a.split(E,2,T);self.assertEqual(self.a.positions[E],20)
        self.assertEqual(self.a.nav({**Q,E:Q[E]/2},FX),nav)
    def test_dividend_existing_units(self):
        self.a.trade(**args());self.a.dividend(E,D(".4"),FX,T,D(".001"))
        self.assertEqual(self.a.dividends,D("3.59"));self.assertEqual(self.a.ledger[-1]["purification"],"UNQUANTIFIED_REVIEW_REQUIRED")
    def test_no_dividend_unheld(self):
        self.a.dividend(E,D(".4"),FX,T,D(".001"));self.assertEqual(self.a.cash,INITIAL);self.assertEqual(len(self.a.ledger),1)
    def test_benchmark_only_fixed_fund(self):
        a=Account(POLICIES["B"]);a.deposit("d",INITIAL,S)
        with self.assertRaises(DataError):a.trade(**args(i=F))
    def test_flow_neutralization(self):
        self.a.mark("2026-12-21",Q,FX,INITIAL,K,C)
        self.a.deposit("m",MONTHLY,"2027-01-01T08:00:00Z")
        self.a.mark("2027-01-01",Q,FX,MONTHLY,K,"2027-01-01T21:00:00Z")
        self.assertEqual(self.a.twr,D(1));self.assertEqual(self.a.max_dd,D(0))
    def test_drawdown_latches(self):
        self.a.trade(**args(qty=32));self.a.mark("2026-12-21",Q,FX,INITIAL,K,C)
        self.a.mark("2026-12-22",{**Q,E:D("1")},FX,D(0),K,"2026-12-22T21:00:00Z")
        self.assertIn("DRAWDOWN",self.a.pause_reasons)
    def test_replay_tamper(self):
        self.a.trade(**args());self.a.mark("2026-12-21",Q,FX,INITIAL,K,C)
        r=self.a.report();self.assertTrue(replay_check(r))
        r["ledger"][1]["cash_after_eur"]="900"
        with self.assertRaises(DataError):replay_check(r)
    def test_replay_cost_tamper(self):
        self.a.trade(**args());self.a.mark("2026-12-21",Q,FX,INITIAL,K,C)
        r=self.a.report();r["ledger"][1]["cost_eur"]="0"
        with self.assertRaises(DataError):replay_check(r)
class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=load("phase5_base_results.json");cls.stress=load("phase5_stress_results.json")
        cls.double=load("phase5_double_cost_results.json");cls.scenario=load("phase5_base_scenario.json")
    def test_receipt_digest(self):
        self.assertEqual(digest(self.scenario),self.base["scenario_sha256"])
    def test_all_accounts(self):
        self.assertEqual(set(self.base["portfolios"]),{"P","E","D","B"})
    def test_equal_7_deposits(self):
        dates=[]
        for p in self.base["portfolios"].values():
            ds=[e for e in p["ledger"] if e["type"]=="DEPOSIT"]
            self.assertEqual(len(ds),7);self.assertEqual(p["contributed_eur"],"2500.00")
            self.assertEqual([e["amount_eur"] for e in ds],["1000.00"]+["250.00"]*6)
            dates.append([e["at"][:10] for e in ds])
        self.assertTrue(all(x==dates[0] for x in dates))
        self.assertEqual(dates[0],["2026-12-21","2027-01-01","2027-02-01","2027-03-01","2027-04-01","2027-05-03","2027-06-01"])
    def test_replay_all_scenarios(self):
        for r in (self.base,self.double,self.stress):
            for p in r["portfolios"].values():self.assertTrue(replay_check(p))
    def test_session_nav_recompute(self):
        for p in self.base["portfolios"].values():
            for daily,f in zip(p["daily"],self.scenario["frames"]):
                prices={i:D(v) for i,v in f["close_usd"].items()};fx=D(f["fx_close_eur_per_usd"])
                risky=sum((money(q*prices[i]*fx) for i,q in daily["positions"].items()),D(0))
                self.assertEqual(risky,D(daily["risky_eur"]));self.assertEqual(risky+D(daily["cash_eur"]),D(daily["nav_eur"]))
    def test_cash_units_and_pnl(self):
        for r in (self.base,self.double,self.stress):
            for p in r["portfolios"].values():
                self.assertEqual(D(p["end_nav_eur"])-D(p["contributed_eur"]),D(p["pnl_unpurified_before_tax_eur"]))
                self.assertTrue(all(D(x["cash_eur"])>=0 and all(type(q)is int and q>0 for q in x["positions"].values()) for x in p["daily"]))
    def test_total_return_reconstructed(self):
        for p in self.base["portfolios"].values():
            idx=D(1);prev=D(0);contributed=D(0);peak=D(1);dd=D(0)
            for x in p["daily"]:
                flow=D(x["contributed_eur"])-contributed
                nav=D(x["nav_eur"])
                idx*=nav/(prev+flow);peak=max(peak,idx);dd=max(dd,1-idx/peak)
                self.assertEqual(idx,D(x["twr_index"]))
                prev=nav;contributed=D(x["contributed_eur"])
            self.assertEqual(money(100*dd),D(p["max_drawdown_pct"]))
    def test_trade_strictly_later(self):
        from halal_quant.data import iso_time
        for p in self.base["portfolios"].values():
            for e in p["ledger"]:
                if e["type"]=="TRADE":self.assertGreater(iso_time(e["at"]),iso_time(e["signal_at"]))
    def test_all_trades_fiction(self):
        for r in (self.base,self.double,self.stress):
            self.assertFalse(r["purchase_real"]);self.assertFalse(r["broker_connected"])
            self.assertFalse(r["is_market_backtest"])
            for p in r["portfolios"].values():
                for e in p["ledger"]:
                    if e["type"]=="TRADE":
                        self.assertTrue(e["instrument_id"].startswith("FICT:"));self.assertEqual(e["compliance"],"SYNTHETIC_PASS")
                        self.assertNotEqual(e["instrument_id"],X)
                        self.assertNotEqual(e["instrument_id"],"FICT:ACTION_D_INCOMPLETE")
    def test_every_buy_within_posttrade_caps(self):
        for result,frames in ((self.base,self.scenario["frames"]),(self.double,self.scenario["frames"]),(self.stress,load("phase5_stress_scenario.json")["frames"])):
            bydate={f["date"]:f for f in frames}
            for code,p in result["portfolios"].items():
                for e in p["ledger"]:
                    if e["type"]!="TRADE" or e["side"]!="BUY":continue
                    f=bydate[e["at"][:10]];fx=D(f["fx_open_eur_per_usd"])
                    vals={i:money(q*D(f["open_usd"][i])*fx) for i,q in e["positions_after"].items()}
                    nav=D(e["cash_after_eur"])+sum(vals.values(),D(0));pol=POLICIES[code]
                    self.assertLessEqual(sum(vals.values(),D(0)),nav*pol.exposure)
                    for i,v in vals.items():self.assertLessEqual(v,nav*(pol.stock_cap if "ACTION" in i else pol.etf_cap))
    def test_inputs_not_mutated(self):
        s=scenario(end="2026-12-22");before=digest(s);simulate(s);self.assertEqual(digest(s),before)
    def test_benchmark_no_sell(self):
        p=self.base["portfolios"]["B"]
        self.assertEqual(p["sell_count"],0)
        self.assertTrue(all(e["instrument_id"]==E for e in p["ledger"] if e["type"]=="TRADE"))
    def test_compliance_transition_pauses(self):
        for k in ("P","E","D"):
            p=self.base["portfolios"][k]
            self.assertIn("COMPLIANCE_REVIEW:"+B,p["pause_reasons"])
            self.assertFalse(any(e["type"]=="TRADE" and e["at"]>="2027-05-10" for e in p["ledger"]))
    def test_stress_drawdown_pauses(self):
        for k in ("P","E","D"):
            p=self.stress["portfolios"][k]
            self.assertIn("DRAWDOWN",p["pause_reasons"])
            alert=next(e["at"] for e in p["ledger"] if e["type"]=="ALERT" and e["reason"]=="DRAWDOWN")
            self.assertFalse(any(e["type"]=="TRADE" and e["at"]>=alert for e in p["ledger"]))
            self.assertGreater(D(p["max_drawdown_pct"]),POLICIES[k].alert*100)
    def test_cost_stress_changes_result(self):
        for k,p in self.base["portfolios"].items():
            self.assertGreater(D(self.double["portfolios"][k]["cost_eur"]),D(p["cost_eur"]))
    def test_cost_policy_recompute_all_trades(self):
        for result in (self.base,self.double,self.stress):
            c=Costs(**{k:D(v) for k,v in result["cost_policy"].items()})
            for p in result["portfolios"].values():
                for e in p["ledger"]:
                    if e["type"]=="TRADE":
                        expect=c.trade(e["quantity"],D(e["quote_usd"]),D(e["fx_eur_per_usd"]))
                        self.assertTrue(all(D(e[k])==v for k,v in expect.items()))
    def test_signal_traces_exist_for_every_order(self):
        for p in self.base["portfolios"].values():
            signals={e["event_id"]:e for e in p["ledger"] if e["type"]=="SIGNAL"}
            for e in p["ledger"]:
                if e["type"]=="TRADE":
                    ref=signals[e["signal_id"]]
                    self.assertEqual(ref["at"],e["signal_at"])
                    self.assertEqual(ref["policy_id"],"HQ-PORTFOLIO-0.5.0")
                    self.assertEqual(len(ref["scores"][e["instrument_id"]]["input_sha256"]),64)
    def test_event_ids_unique_and_ordered(self):
        for p in self.base["portfolios"].values():
            ids=[e["event_id"] for e in p["ledger"]]
            ts=[e["at"] for e in p["ledger"]]
            self.assertEqual(len(ids),len(set(ids)));self.assertEqual(ts,sorted(ts))
    def test_dividend_and_split_occur(self):
        types=[e["type"] for p in self.base["portfolios"].values() for e in p["ledger"]]
        self.assertIn("DIVIDEND",types);self.assertIn("SPLIT",types)
    def test_policy_targets_limits(self):
        docs={i["instrument_id"]:i for i in self.scenario["initial_documents"]}
        states={k:v["fixture_compliance"] for k,v in docs.items()}
        kinds={k:v["kind"] for k,v in docs.items()}
        scored=scores_at(docs,states,S)
        for pol in POLICIES.values():
            w=targets(pol,scored,states,kinds)
            self.assertNotIn(X,w);self.assertLessEqual(sum(w.values(),D(0)),pol.exposure)
            self.assertTrue(all(v<=(pol.stock_cap if kinds[k]=="STOCK" else pol.etf_cap) for k,v in w.items()))
    def test_real_mode_rejected(self):
        s=scenario(end="2026-12-22");s["mode"]="RESEARCH"
        with self.assertRaises(DataError):simulate(s)
    def test_calendar_missing_rejected(self):
        s=scenario(end="2026-12-23");s["frames"].pop(1)
        with self.assertRaises(DataError):simulate(s)
    def test_future_update_rejected(self):
        s=scenario(end="2026-12-22")
        s["frames"][0]["fund_updates"][E]={"known_at":"2026-12-23T00:00:00Z"}
        with self.assertRaises(DataError):simulate(s)
    def test_open_missing_held_quote_rejected(self):
        s=scenario(end="2026-12-22");del s["frames"][1]["open_usd"][E]
        with self.assertRaises(DataError):simulate(s)
    def test_missing_close_rejected(self):
        s=scenario(end="2026-12-21");del s["frames"][0]["close_usd"][E]
        with self.assertRaises(DataError):simulate(s)
    def test_execution_recheck(self):
        s=scenario(end="2026-12-21");s["frames"][0]["status_at_open"][E]="SYNTHETIC_BLOCK"
        r=simulate(s)
        for p in r["portfolios"].values():
            self.assertFalse(any(e["type"]=="TRADE" and e["instrument_id"]==E for e in p["ledger"]))
    def test_no_future_price_in_signal(self):
        s=scenario(end="2026-12-22");v=simulate(s)
        s["frames"][0]["close_usd"][E]="100.0000";w=simulate(s)
        for k in POLICIES:
            x=next(e for e in v["portfolios"][k]["ledger"] if e["type"]=="SIGNAL")
            y=next(e for e in w["portfolios"][k]["ledger"] if e["type"]=="SIGNAL")
            self.assertEqual(x["scores"],y["scores"]);self.assertEqual(x["targets"],y["targets"])
    def test_short_run_deterministic(self):
        s=scenario(end="2026-12-23");self.assertEqual(simulate(s),simulate(s))
if __name__=="__main__":unittest.main()
