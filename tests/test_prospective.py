"""All transport responses in this suite are synthetic, in temporary databases."""
import unittest,json,tempfile,sqlite3,sys,subprocess,threading,http.client
from pathlib import Path
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
from halal_quant.prospective import (ProspectiveStore,parse_prices,parse_ecb,parse_sec,public_extract,Transport,validate_key,target,PILOT,ROOT,DataError,accepted_target)
from halal_quant.dashboard_server import LocalServer
from halal_quant.calendar_check import scheduled
from halal_quant.supervision import Store

T="2026-12-22T13:30:00Z";NEXT="2026-12-23T09:00:00Z"
def clock(t=T):return lambda:t
def xml(date="2026-12-21",rate="1.0707"):
    return ('<Envelope xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="'+date+'"><Cube currency="USD" rate="'+rate+'"/></Cube></Cube></Envelope>').encode()
def portal_csv(date="2026-12-21",rate="1.0707"):
    return ("KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\n"
            "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,"+date+","+rate+"\n").encode()
def bar(d="2026-12-21",**kw):
    return {"datetime":d,"open":"100","high":"110","low":"95","close":"105","volume":"200",**kw}
def quote(i="XNAS:AAPL",values=None,**meta):
    return json.dumps({"status":"ok","meta":{"symbol":i.split(":")[1],"interval":"1day","currency":"USD","exchange":"NASDAQ","mic_code":"XNGS","exchange_timezone":"America/New_York","type":"Common Stock",**meta},"values":values if values is not None else [bar()]}).encode()
def sec(i):
    return json.dumps({"cik":int(PILOT[i]),"facts":{"us-gaap":{"Assets":{"units":{"USD":[{"end":"2026-09-26","filed":"2026-11-03","accn":"0000320193-26-000026","form":"10-K","val":1000000}]}}}}}).encode()
class Fake:
    sec=True;key="fake-fixture-only"
    def __init__(self):self.calls=[]
    def fetch(self,s,i):
        self.calls.append((s,i))
        return portal_csv() if s=="ECB" else quote(i) if s=="TWELVE" else sec(i)
class Parsing(unittest.TestCase):
    def test_public_references(self):
        a=public_extract();self.assertEqual(a["fx"]["value"],"1.0707");self.assertEqual(len(a["filings"]),4);self.assertEqual(a["mode"],"PUBLICATION_EXTRACT_NOT_API")
    def test_ecb_parse(self):
        r=parse_ecb(xml(),T);self.assertEqual(r["usd_per_eur"],"1.0707");self.assertIn("NOT_EXECUTION",r["purpose"])
    def test_ecb_future(self):
        with self.assertRaises(DataError):parse_ecb(xml("2026-12-23"),T)
    def test_ecb_missing(self):
        with self.assertRaises(DataError):parse_ecb(b"<root/>",T)
    def test_ecb_zero(self):
        with self.assertRaises(DataError):parse_ecb(xml(rate="0"),T)
    def test_ecb_doctype(self):
        with self.assertRaises(DataError):parse_ecb(b"<!DOCTYPE x><x/>",T)
    def test_ecb_duplicate(self):
        b=xml().replace(b"</Cube></Cube></Envelope>",b'<Cube currency="USD" rate="1.1"/></Cube></Cube></Envelope>')
        with self.assertRaises(DataError):parse_ecb(b,T)
    def test_good_price(self):
        r=parse_prices(quote(),"XNAS:AAPL",T);self.assertEqual(r["rows"],1);self.assertFalse(r["qualified"])
    def test_same_day_discarded(self):
        r=parse_prices(quote(values=[bar("2026-12-22"),bar()]),"XNAS:AAPL",T);self.assertEqual(r["rows"],1);self.assertEqual(r["skipped_same_day"],1)
    def test_prior_utc_date_before_eod_floor(self):
        with self.assertRaises(DataError):parse_prices(quote(),"XNAS:AAPL","2026-12-22T04:30:00Z")
    def test_older_bar_remains_before_eod_floor(self):
        r=parse_prices(quote(values=[bar(),bar("2026-12-18")]),"XNAS:AAPL","2026-12-22T04:30:00Z");self.assertEqual(r["last"],"2026-12-18");self.assertEqual(r["skipped_before_eod_floor"],1)
    def test_only_same_day(self):
        with self.assertRaises(DataError):parse_prices(quote(values=[bar("2026-12-22")]),"XNAS:AAPL",T)
    def test_future(self):
        with self.assertRaises(DataError):parse_prices(quote(values=[bar("2026-12-23")]),"XNAS:AAPL",T)
    def test_duplicate(self):
        with self.assertRaises(DataError):parse_prices(quote(values=[bar(),bar()]),"XNAS:AAPL",T)
    def test_wrong_currency(self):
        with self.assertRaises(DataError):parse_prices(quote(currency="EUR"),"XNAS:AAPL",T)
    def test_wrong_mic(self):
        with self.assertRaises(DataError):parse_prices(quote(mic_code="XNYS"),"XNAS:AAPL",T)
    def test_wrong_symbol(self):
        with self.assertRaises(DataError):parse_prices(quote("XNAS:AMD"),"XNAS:AAPL",T)
    def test_bad_ohlc(self):
        with self.assertRaises(DataError):parse_prices(quote(values=[bar(high="90")]),"XNAS:AAPL",T)
    def test_bad_volume(self):
        with self.assertRaises(DataError):parse_prices(quote(values=[bar(volume="-2")]),"XNAS:AAPL",T)
    def test_weekend(self):
        with self.assertRaises(DataError):parse_prices(quote(values=[bar("2026-12-20")]),"XNAS:AAPL",T)
    def test_quota(self):
        with self.assertRaises(DataError):parse_prices(b'{"status":"error","code":429}',"XNAS:AAPL",T)
    def test_etf_venue_unselected(self):
        with self.assertRaises(DataError):target("TWELVE","ISIN:IE00B27YCN58")
    def test_target_whitelist(self):
        with self.assertRaises(DataError):target("TWELVE","https://example.invalid")
    def test_price_url_no_secret(self):
        u=target("TWELVE","XNAS:AAPL");self.assertIn("adjust=none",u);self.assertNotIn("apikey",u)
    def test_key_demo(self):
        with self.assertRaises(DataError):validate_key("demo")
    def test_key_control(self):
        with self.assertRaises(DataError):validate_key("abcde12345\r\nUnexpected")
    def test_rights_required(self):
        with self.assertRaises(DataError):Transport(key="fakeKey123",rights=False)
    def test_sec_good(self):
        r=parse_sec(sec("XNAS:AAPL"),"XNAS:AAPL",T);self.assertEqual(r["rows"],1);self.assertFalse(r["normalized"])
    def test_sec_wrong_cik(self):
        with self.assertRaises(DataError):parse_sec(sec("XNAS:AMD"),"XNAS:AAPL",T)
class Persistence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"prospective.sqlite";self.s=ProspectiveStore(self.path)
    def tearDown(self):self.tmp.cleanup()
    def test_start_blocked(self):
        a=self.s.audit(T);self.assertEqual(a["eligible_count"],0);self.assertEqual(a["qualified_daily_market_rows"],0);self.assertEqual(a["active_signal_count"],0);self.assertEqual(len(a["assets"]),7);self.assertTrue(all(x["virtual_orders"]==0 for x in a["accounts"]));self.assertFalse(a["purchase_real"])
    def test_public_capture_not_backdated(self):
        a=self.s.audit("2026-12-21T23:59:59Z");self.assertIsNone(a["public_extract"])
    def test_ecb_capture_and_restore(self):
        r=self.s.capture("ECB","GLOBAL",Fake(),clock=clock());self.assertEqual(r["status"],"SUCCESS");self.assertEqual(ProspectiveStore(self.path).audit(T)["fx_api_status"],"SUCCESS")
    def test_daily_idempotence(self):
        t=Fake();a=self.s.capture("TWELVE","XNAS:AAPL",t,clock=clock());b=ProspectiveStore(self.path).capture("TWELVE","XNAS:AAPL",t,clock=clock());self.assertEqual(a["attempt_id"],b["attempt_id"]);self.assertEqual(len(t.calls),1)
    def test_next_day_retry(self):
        t=Fake();self.s.capture("ECB","GLOBAL",t,clock=clock());self.s.capture("ECB","GLOBAL",t,clock=clock(NEXT));self.assertEqual(len(t.calls),2)
    def test_no_private_price_export(self):
        self.s.capture("TWELVE","XNAS:AAPL",Fake(),clock=clock())
        a=self.s.audit(T);self.assertEqual(a["assets"][0]["raw_price_rows"],1);self.assertFalse(a["assets"][0]["eligible"]);s=json.dumps(a);self.assertNotIn('"close"',s);self.assertNotIn("fake-fixture-only",s)
    def test_capture_time_gate(self):
        self.s.capture("TWELVE","XNAS:AAPL",Fake(),clock=clock(NEXT));self.assertEqual(self.s.audit(T)["assets"][0]["raw_price_status"],"NOT_REQUESTED")
    def test_failed_response_not_stored(self):
        class Fail:
            def fetch(self,*_):return b'{"status":"error","message":"secret-test"}'
        r=self.s.capture("TWELVE","XNAS:AAPL",Fail(),clock=clock());self.assertEqual(r["status"],"FAILED")
        with self.s.connect() as c:self.assertIsNone(c.execute("SELECT body FROM captures").fetchone()[0])
        self.assertNotIn("secret-test",json.dumps(self.s.audit(T)))
    def test_no_automatic_retry_on_failure(self):
        class Fail:
            def fetch(self,*_):raise DataError("failure")
        self.s.capture("ECB","GLOBAL",Fail(),clock=clock())
        t=Fake();r=self.s.capture("ECB","GLOBAL",t,clock=clock());self.assertEqual(r["status"],"ALREADY_ATTEMPTED");self.assertEqual(t.calls,[])
    def test_capture_concurrent(self):
        t=Fake()
        with ThreadPoolExecutor(2) as pool:r=list(pool.map(lambda _:self.s.capture("ECB","GLOBAL",t,clock=clock()),range(2)))
        self.assertEqual(len(t.calls),1);self.assertEqual({x["status"] for x in r},{"SUCCESS","ALREADY_ATTEMPTED"})
    def test_crash_consumes_attempt(self):
        code="""from halal_quant.prospective import *
import os,sys
class Crash:
 def fetch(self,*_):os._exit(27)
ProspectiveStore(sys.argv[1]).capture('ECB','GLOBAL',Crash(),clock=lambda:'2026-12-22T13:30:00Z')
"""
        r=subprocess.run([sys.executable,"-c",code,str(self.path)],cwd=ROOT,capture_output=True,timeout=20);self.assertEqual(r.returncode,27,r.stderr)
        a=ProspectiveStore(self.path).capture("ECB","GLOBAL",Fake(),clock=clock());self.assertEqual(a["previous"],"INTERRUPTED_OR_PENDING")
    def test_tamper_detected(self):
        self.s.capture("ECB","GLOBAL",Fake(),clock=clock())
        with self.s.connect() as c:
            c.execute("DROP TRIGGER captures_no_update");c.execute("UPDATE captures SET body=?",(b"tamper",))
        with self.assertRaises(DataError):self.s.audit(T)
    def test_append_only(self):
        self.s.capture("ECB","GLOBAL",Fake(),clock=clock())
        with self.s.connect() as c:
            with self.assertRaises(sqlite3.IntegrityError):c.execute("DELETE FROM attempts")
    def test_manual_compliant_never_qualifies(self):
        r=self.s.add_review("XNAS:AAPL","COMPLIANT",clock=clock());a=self.s.audit(T);self.assertFalse(r["eligible"]);self.assertIn("SCREENER_STATUS_ONLY_NO_CERTIFICATE",a["assets"][0]["blockers"])
    def test_review_temporality(self):
        self.s.add_review("XNAS:AAPL","COMPLIANT",clock=clock(NEXT));self.assertEqual(self.s.audit(T)["assets"][0]["manual_status"],"UNKNOWN")
    def test_review_invalid(self):
        with self.assertRaises(DataError):self.s.add_review("XNAS:AAPL","CERTIFIED",clock=clock())
    def test_review_noncompliant(self):
        self.s.add_review("XNAS:AAPL","NON_COMPLIANT",clock=clock());self.assertIn("SCREENER_REPORTED_NOT_COMPLIANT_OR_UNCERTAIN",self.s.audit(T)["assets"][0]["blockers"])
    def test_review_stale(self):
        self.s.add_review("XNAS:AAPL","COMPLIANT",clock=clock());self.assertIn("MANUAL_STATUS_STALE",self.s.audit("2026-12-30T13:30:00Z")["assets"][0]["blockers"])
    def test_full_fixture_cycle_never_trades(self):
        t=Fake();r=self.s.cycle(t,include_sec=True,include_prices=True,clock=clock())
        self.assertEqual(len(t.calls),9);a=r["assessment"];self.assertEqual(a["eligible_count"],0);self.assertTrue(all(not x["eligible"] for x in a["assets"]))
        self.assertEqual(self.s.audit(T)["assessments_recorded"],1)
    def test_weekly_sec_cache(self):
        t=Fake();self.s.cycle(t,include_sec=True,clock=clock());t.calls.clear()
        r=self.s.cycle(t,include_sec=True,clock=clock(NEXT));self.assertEqual(t.calls,[("ECB","GLOBAL")]);self.assertEqual(sum(a["status"]=="CACHED_SEVEN_DAYS" for a in r["attempts"]),4)
    def test_missing_sec_opt_in(self):
        t=Fake();t.sec=None
        with self.assertRaises(DataError):self.s.cycle(t,include_sec=True,clock=clock())
        self.assertEqual(t.calls,[])
    def test_missing_key_opt_in(self):
        t=Fake();t.key=None
        with self.assertRaises(DataError):self.s.cycle(t,include_prices=True,clock=clock())
        self.assertEqual(t.calls,[])
    def test_api_status_safe(self):
        s=self.s
        s.capture("TWELVE","XNAS:AAPL",Fake(),clock=clock())
        with LocalServer(0,Store(self.path.parent/"supervision.sqlite")) as srv:
            th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
            try:
                c=http.client.HTTPConnection("127.0.0.1",srv.server_port,timeout=5);c.request("GET","/api/prospective-status",headers={"Host":srv.authority});r=c.getresponse();b=r.read();self.assertEqual(r.status,200);self.assertNotIn(b'"close"',b);self.assertEqual(json.loads(b)["paper_trading"],"BLOCKED_NOT_QUALIFIED");c.close()
            finally:srv.shutdown();th.join()


class HistoricalWindow(unittest.TestCase):
    def body(self,n=270,last=date(2026,12,21)):
        d=last;values=[]
        while len(values)<n:
            if scheduled(d):values.append(bar(d.isoformat()))
            d-=timedelta(days=1)
        return quote(values=values)

    def test_exact_whitelisted_urls(self):
        i="XNAS:AAPL"
        short=target("TWELVE",i);long=target("TWELVE",i,price_window=270)
        self.assertIn("outputsize=100",short);self.assertIn("outputsize=270",long)
        self.assertTrue(accepted_target("TWELVE",i,short));self.assertTrue(accepted_target("TWELVE",i,long))
        self.assertFalse(accepted_target("TWELVE",i,long.replace("270","5000")))
        self.assertFalse(accepted_target("TWELVE",i,long.replace("symbol=AAPL","symbol=MSFT")))
        with self.assertRaises(DataError):Transport(price_window=5000)

    def test_extended_window_keeps_bound(self):
        i="XNAS:AAPL"
        with self.assertRaises(DataError):parse_prices(self.body(),i,T)
        self.assertEqual(parse_prices(self.body(),i,T,price_window=270)["rows"],270)
        with self.assertRaises(DataError):parse_prices(self.body(271),i,T,price_window=270)

    def test_existing_database_and_daily_limit_unchanged(self):
        i="XNAS:AAPL"
        class Extended(Fake):
            price_window=270
            def fetch(self,s,i):
                self.calls.append((s,i));return body
        body=self.body(last=date(2026,12,22))
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"test.sqlite";store=ProspectiveStore(path)
            self.assertEqual(store.capture("TWELVE",i,Fake(),clock=clock())["status"],"SUCCESS")
            t=Extended()
            self.assertEqual(store.capture("TWELVE",i,t,clock=clock())["status"],"ALREADY_ATTEMPTED")
            self.assertEqual(t.calls,[])
            self.assertEqual(store.capture("TWELVE",i,t,clock=clock(NEXT))["status"],"SUCCESS")
            store=ProspectiveStore(path)
            a=store.audit(NEXT);x=a["assets"][0]
            self.assertEqual(x["raw_price_rows"],270)
            self.assertTrue(x["market_quality"]["history_length_met"])
            self.assertEqual(x["calendar_check"]["status"],"SCHEDULE_MATCH")
            self.assertEqual(x["calendar_check"]["coverage"],"2025-2027")
            self.assertFalse(x["calendar_check"]["is_qualified"])
            self.assertFalse(x["eligible"]);self.assertEqual(a["qualified_daily_market_rows"],0)
            self.assertEqual(store.audit(T)["assets"][0]["raw_price_rows"],1)
            self.assertNotIn('"close"',json.dumps(a))
