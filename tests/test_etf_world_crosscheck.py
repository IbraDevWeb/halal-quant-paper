import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs

from halal_quant.data import DataError
from halal_quant.etf_events import DB as EVENT_DB, archive
from halal_quant.etf_history import DB as HISTORY_DB
from halal_quant.etf_probe import MATCH, NO_MATCH, AMBIGUOUS, ALREADY
from halal_quant.etf_world_crosscheck import (
    ISIN, LEDGER, urls, identity_status, compare, target_period, run, interactive,
)
from tests.test_etf_events import NOW,TODAY,raw,seed_history,dividend
from tests.test_etf_event_audit import matching_rows

KEY="fixture-test-key"
FIRST=date(2026,5,21)
LAST=date(2026,11,19)
IDENTITY={"ISIN":ISIN,"Code":"ISDW","Exchange":"LSE","Currency":"USD","Type":"ETF"}


class WorldCrosscheck(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.history=self.root/HISTORY_DB
        self.event=self.root/EVENT_DB
        self.ledger=self.root/LEDGER

    def seed(self,different=True):
        seed_history(self.history)
        records=matching_rows(ISIN)
        if different:
            for r in records:
                r["unadjustedValue"]=0.2
        archive(self.event,ISIN,"DIVIDENDS",TODAY,raw(records),NOW)

    def invoke(self,retrieve,**kw):
        with patch("halal_quant.etf_world_crosscheck.datetime") as dt:
            dt.now.return_value=NOW
            return run(self.ledger,self.event,self.history,KEY,retrieve=retrieve,**kw)

    def test_exact_urls_and_credit_scope(self):
        a,b=map(urlsplit,urls(KEY,FIRST,LAST))
        self.assertEqual((a.scheme,a.netloc,a.path),("https","eodhd.com",f"/api/search/{ISIN}"))
        self.assertEqual(parse_qs(a.query),{"api_token":[KEY],"fmt":["json"],"type":["etf"],"exchange":["LSE"],"limit":["50"]})
        self.assertEqual((b.scheme,b.netloc,b.path),("https","eodhd.com","/api/div/ISDW.LSE"))
        self.assertEqual(parse_qs(b.query),{"api_token":[KEY],"fmt":["json"],"from":[str(FIRST)],"to":[str(LAST)]})
        for key,f,l in ((KEY,FIRST-timedelta(days=1),LAST),("demo",FIRST,LAST)):
            with self.assertRaises(DataError):
                urls(key,f,l)

    def test_exact_identity_not_near_match(self):
        self.assertEqual(identity_status(raw([IDENTITY])),MATCH)
        self.assertEqual(identity_status(raw([IDENTITY,IDENTITY])),AMBIGUOUS)
        for k,v in (("Code","ISWD"),("Exchange","XETRA"),("Currency","GBP"),("Type","Common Stock"),("ISIN","WRONG")):
            self.assertEqual(identity_status(raw([{**IDENTITY,k:v}])),NO_MATCH)
        for b in (b"{}",b"[null]",b'[{"Code":"X","Code":"Y"}]'):
            with self.assertRaises(DataError):
                identity_status(b)

    def test_gate_requires_exact_mismatch(self):
        self.assertIsNone(target_period(self.event,self.history,NOW))
        self.seed(different=False)
        self.assertIsNone(target_period(self.event,self.history,NOW))

    def test_gate_allows_later_audit_not_outside_free_depth(self):
        self.seed()
        self.assertEqual(target_period(self.event,self.history,NOW),(TODAY,FIRST,LAST))
        self.assertEqual(target_period(self.event,self.history,NOW+timedelta(days=1)),(TODAY,FIRST,LAST))
        self.assertIsNone(target_period(self.event,self.history,NOW+timedelta(days=365)))

    def test_no_network_without_authorization_or_gate(self):
        for kw in ({},{ "authorized":True},{ "same_account":True},{"authorized":True,"same_account":True}):
            with self.assertRaises(DataError):
                self.invoke(lambda *_:self.fail("network"),**kw)
        self.assertFalse(self.ledger.exists())

    def test_two_calls_no_data_saved_no_repetition(self):
        self.seed()
        before=(self.event.read_bytes(),self.history.read_bytes())
        calls=[]
        def retrieve(url,key):
            calls.append(urlsplit(url).path)
            return raw([IDENTITY]) if len(calls)==1 else raw(matching_rows(ISIN))
        result=self.invoke(retrieve,authorized=True,same_account=True)
        self.assertEqual(calls,[f"/api/search/{ISIN}","/api/div/ISDW.LSE"])
        self.assertEqual(result["comparison"],"ANNONCES_CONCORDANTES")
        self.assertEqual(result["exact"],2)
        self.assertFalse(result["qualified"])
        self.assertEqual(before,(self.event.read_bytes(),self.history.read_bytes()))
        self.assertEqual(self.invoke(retrieve,authorized=True,same_account=True)["identity"],ALREADY)
        self.assertEqual(len(calls),2)
        with closing(sqlite3.connect(self.ledger)) as c:
            self.assertEqual(c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[("batches",)])
        self.assertNotIn(KEY.encode(),self.ledger.read_bytes())
        for v in ("0.3174","0.3161","2026-05-21","unadjustedValue",KEY):
            self.assertNotIn(v,str(result))

    def test_failed_or_wrong_identity_stops_after_first_request(self):
        self.seed()
        calls=[]
        def retrieve(url,key):
            calls.append(urlsplit(url).path)
            return raw([{**IDENTITY,"Currency":"GBP"}])
        result=self.invoke(retrieve,authorized=True,same_account=True)
        self.assertEqual(result["identity"],NO_MATCH)
        self.assertEqual(result["comparison"],"NON_SOLLICITE")
        self.assertEqual(len(calls),1)

    def test_key_echo_stops(self):
        self.seed()
        calls=[]
        def retrieve(url,key):
            calls.append(1)
            return raw([{**IDENTITY,"private":key}])
        r=self.invoke(retrieve,authorized=True,same_account=True)
        self.assertNotEqual(r["identity"],MATCH)
        self.assertEqual(len(calls),1)

    def test_compare_rejects_non_session_and_outside_request(self):
        for d in ("2026-05-20","2026-11-20","2026-06-07"):
            with self.assertRaises(DataError):
                compare(raw([dividend(date=d)]),TODAY,FIRST,LAST)
        self.assertEqual(compare(b"[]",TODAY,FIRST,LAST)["comparison"],"ANNONCE_NON_RETROUVEE")

    def test_compare_mismatch_partial_dates(self):
        rows=matching_rows(ISIN)
        for row in rows:
            row.update(paymentDate=None)
        r=compare(raw(rows),TODAY,FIRST,LAST)
        self.assertEqual(r["comparison"],"ANNONCES_CONCORDANTES_DATES_PARTIELLES")
        rows[0]["unadjustedValue"]=0.27
        r=compare(raw(rows),TODAY,FIRST,LAST)
        self.assertEqual((r["comparison"],r["exact"],r["other_difference"]),("MONTANT_NON_AJUSTE_DIFFERENT",1,1))

    def test_no_raw_output(self):
        result={"identity":MATCH,"comparison":"ANNONCES_CONCORDANTES_DATES_PARTIELLES",
                "references":2,"exact":2,"rounded":0,"other_difference":0,
                "other_currency":0,"missing":0,"ambiguous":0,"qualified":False}
        store=SimpleNamespace(path=self.root/"prospective.sqlite")
        with patch("halal_quant.etf_world_crosscheck.target_period",return_value=(TODAY,FIRST,LAST)),patch("builtins.input",return_value="oui"),patch("halal_quant.etf_world_crosscheck.secret",return_value=KEY),patch("halal_quant.etf_world_crosscheck.run",return_value=result),redirect_stdout(io.StringIO()) as out:
            interactive(store)
        output=out.getvalue()
        self.assertIn("Londres concorde",output)
        self.assertIn("aucune qualification",output)
        for v in ("0.3174","0.3161","2026-05-21",KEY):
            self.assertNotIn(v,output)


if __name__=="__main__":
    unittest.main()
