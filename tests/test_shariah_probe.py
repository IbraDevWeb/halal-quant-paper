import unittest,tempfile,json,sqlite3
from pathlib import Path
from email.message import Message
from halal_quant.shariah_probe import *
def enc(d):return json.dumps(d).encode()
def ak(**kw):return enc({"ticker":"AAPL","halal_status":"HALAL","last_scanned":"2026-01-01",**kw})
def ht(**kw):return enc({"symbol":"AAPL","aaoifi_compliant":True,"methodology_summary":{"aaoifi":True},
    "by_methodology":{"AAOIFI":{"is_compliant":True,"disposition":"compliant","basis":"market_cap"}},
    "last_checked_at":"2026-01-01","purification_rate":0.1,"is_stale":False,**kw})
class Parsing(unittest.TestCase):
 def test_akinda(self):
    self.assertEqual(parse_akinda(ak(),"AAPL").status,"CONFORME_DECLARE")
    self.assertFalse(parse_akinda(ak(),"AAPL").eligible)
 def test_akinda_doubtful(self):self.assertEqual(parse_akinda(ak(halal_status="DOUBTFUL"),"AAPL").status,"DOUTEUX_DECLARE")
 def test_akinda_error_data(self):self.assertEqual(parse_akinda(ak(halal_status="ERROR_DATA"),"AAPL").status,"DONNEES_INSUFFISANTES")
 def test_akinda_nonhalal(self):self.assertEqual(parse_akinda(ak(halal_status="NOT HALAL"),"AAPL").status,"NON_CONFORME_DECLARE")
 def test_akinda_mismatch(self):
    with self.assertRaises(ProbeError):parse_akinda(ak(ticker="MSFT"),"AAPL")
 def test_akinda_missing_status(self):
    with self.assertRaises(ProbeError):parse_akinda(ak(halal_status=None),"AAPL")
 def test_ht(self):
    r=parse_ht(ht(),"AAPL");self.assertEqual(r.status,"CONFORME_DECLARE");self.assertEqual(r.basis,"CAPITALISATION")
    self.assertTrue(r.purification_present);self.assertFalse(r.eligible)
 def test_ht_doubtful(self):
    r=parse_ht(ht(by_methodology={"AAOIFI":{"is_compliant":True,"disposition":"questionable"}}),"AAPL")
    self.assertEqual(r.status,"DOUTEUX_DECLARE")
 def test_ht_unknown(self):
    r=parse_ht(enc({"symbol":"AAPL","aaoifi_compliant":None}),"AAPL")
    self.assertEqual(r.status,"DONNEES_INSUFFISANTES")
 def test_ht_no_generic_fallback(self):
    with self.assertRaises(ProbeError):parse_ht(enc({"symbol":"AAPL","is_compliant":True,"compliance_status":"COMPLIANT"}),"AAPL")
 def test_ht_inconsistent(self):
    with self.assertRaises(ProbeError):parse_ht(ht(aaoifi_compliant=False),"AAPL")
 def test_ht_duplicate_method(self):
    with self.assertRaises(ProbeError):parse_ht(ht(methodology_summary={"AAOIFI":True,"aaoifi":True}),"AAPL")
 def test_ht_numeric_boolean_rejected(self):
    with self.assertRaises(ProbeError):parse_ht(ht(aaoifi_compliant=1),"AAPL")
 def test_ht_symbol_mismatch(self):
    with self.assertRaises(ProbeError):parse_ht(ht(symbol="NVDA"),"AAPL")
 def test_duplicate_json(self):
    with self.assertRaises(ProbeError):strict_load(b'{"ticker":"AAPL","ticker":"NVDA"}')
 def test_future(self):self.assertEqual(date_state("2099-01-01"),"FUTURE")
 def test_bad_date(self):self.assertEqual(date_state("not a date"),"INVALIDE")
 def test_bad_key(self):self.assertFalse(key_ok("x\r\nAuthorization: token"))
 def test_target(self):
    with self.assertRaises(ProbeError):target("HALAL_TERMINAL","//evil.example")
 def test_free_plan(self):self.assertEqual(ht_plan({"X-Plan":"Free","X-RateLimit-Remaining":"4"}),4)
 def test_plan_guard(self):
    with self.assertRaises(ProbeError):ht_plan({"X-Plan":"Starter"})
 def test_overage_guard(self):
    with self.assertRaises(ProbeError):ht_plan({"X-Plan":"Free","X-Tokens-Overage":"true"})
class Transport(unittest.TestCase):
 def test_request_has_key_header_not_url(self):
    class Response:
        status=200;headers={"X-Plan":"free","X-RateLimit-Remaining":"10"}
        def __enter__(self):return self
        def __exit__(self,*_):pass
        def geturl(self):return target("HALAL_TERMINAL","AAPL")
        def read(self,_):return ht()
    class Opener:
        def open(self,req,timeout):
            assert req.get_method()=="GET"
            assert req.full_url==target("HALAL_TERMINAL","AAPL")
            assert req.get_header("X-api-key")=="fixture-safe-key"
            return Response()
    self.assertEqual(fetch("HALAL_TERMINAL","AAPL","fixture-safe-key",Opener())[1],10)
 def test_redirect(self):
    class R:
        status=200;headers={}
        def __enter__(self):return self
        def __exit__(self,*_):pass
        def geturl(self):return "https://example.invalid"
    class O:
        def open(self,*_,**__):return R()
    with self.assertRaises(ProbeError):fetch("AKINDA","AAPL","fixture-safe-key",O())
 def test_reservation_persist(self):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"r.sqlite";self.assertTrue(reserve(p,"AKINDA","AAPL","2026-12-22"));self.assertFalse(reserve(p,"AKINDA","AAPL","2026-12-22"))
        self.assertTrue(reserve(p,"AKINDA","AAPL","2026-12-23"))
 def test_batch_not_repeated(self):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"r.sqlite";self.assertTrue(reserve_batch(p,"AKINDA","2026-12-22"));self.assertFalse(reserve_batch(p,"AKINDA","2026-12-22"))
        self.assertTrue(reserve_batch(p,"AKINDA","2026-12-23"))
 def test_stop_after_error(self):
    with tempfile.TemporaryDirectory() as t:
        calls=[]
        def f(p,s,k):
            calls.append(s);raise ProbeError("ACCES_REFUSE")
        r,state=run_provider("AKINDA","fixture-safe-key",Path(t)/"r.sqlite",retrieve=f,progress=lambda *a,**k:None)
        self.assertEqual(calls,["AAPL"]);self.assertEqual(state["AAPL"],"ACCES_REFUSE")
        r,state=run_provider("AKINDA","fixture-safe-key",Path(t)/"r.sqlite",retrieve=f,progress=lambda *a,**k:None)
        self.assertEqual(calls,["AAPL"]);self.assertEqual(state["AMD"],"LOT_DEJA_TENTE_UTC")
 def test_stop_quota_unconfirmed(self):
    with tempfile.TemporaryDirectory() as t:
        calls=[]
        def f(p,s,k):
            calls.append(s);return parse_ht(ht(symbol=s),s),None
        r,state=run_provider("HALAL_TERMINAL","fixture-safe-key",Path(t)/"r.sqlite",retrieve=f,progress=lambda *a,**k:None)
        self.assertEqual(calls,["AAPL"]);self.assertIn("QUOTA_NON_CONFIRME",state["AAPL"])
 def test_summary_no_verdict(self):
    from io import StringIO
    from contextlib import redirect_stdout
    b=StringIO()
    with redirect_stdout(b):show_summary({"AKINDA":{"AAPL":parse_akinda(ak(),"AAPL")}},{"AKINDA":dict.fromkeys(TICKERS,"FORMAT_RECONNU")})
    self.assertNotIn("CONFORME_DECLARE",b.getvalue());self.assertNotIn("HALAL_STATUS",b.getvalue())


class AkindaDateShape(unittest.TestCase):
 def test_format_diagnostics_without_assumed_time_zone_or_date(self):
    examples=[(None,"NULL"),(12345,"NUMERIQUE"),(False,"BOOLEEN"),([],"NON_TEXTUEL"),
              ("  ","VIDE"),("2026-01-01 ","ESPACES_EXTERIEURS"),
              ("2026-01-01","DATE_ISO"),("02/01/2026","DATE_NON_ISO"),
              ("2026-01-01T12:00:00+00:00","HORODATAGE_AVEC_FUSEAU"),
              ("2026-01-01 12:00:00","HORODATAGE_SANS_FUSEAU"),("secret-text","TEXTE_AUTRE")]
    self.assertEqual(date_shape({},"x"),"ABSENT")
    for value,shape in examples:
        r=parse_akinda(ak(last_scanned=value),"AAPL")
        self.assertEqual(r.scan_shape,shape);self.assertFalse(r.eligible)
        if shape in ("DATE_NON_ISO","HORODATAGE_SANS_FUSEAU","TEXTE_AUTRE","NUMERIQUE"):
            self.assertEqual(r.date,"INVALIDE");self.assertIsNone(r.age_days)
    r=parse_akinda(ak(last_scanned="2026-01-01 12:00:00",last_updated="2026-01-01"),"AAPL")
    self.assertEqual(r.scan_shape,"HORODATAGE_SANS_FUSEAU")
    self.assertEqual(r.update_shape,"DATE_ISO");self.assertEqual(r.date,"INVALIDE")

 def test_summary_never_prints_raw_date(self):
    from io import StringIO
    from contextlib import redirect_stdout
    b=StringIO();r=parse_akinda(ak(last_scanned="PRIVATE_SAMPLE_STRING",last_updated="2026-01-01"),"AAPL")
    with redirect_stdout(b):show_summary({"AKINDA":{"AAPL":r}},{"AKINDA":dict.fromkeys(TICKERS,"FORMAT_RECONNU")})
    self.assertIn("TEXTE_AUTRE=1",b.getvalue());self.assertIn("DATE_ISO=1",b.getvalue())
    self.assertNotIn("PRIVATE_SAMPLE_STRING",b.getvalue());self.assertNotIn("2026-01-01",b.getvalue())
    self.assertNotIn("CONFORME_DECLARE",b.getvalue())

if __name__=="__main__":unittest.main()
