import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import urllib.error
import urllib.parse

from halal_quant.data import DataError
from halal_quant.etf_history import DB as HISTORY_DB, archive as archive_history
from halal_quant.etf_history_audit import expected_dates
from halal_quant.etf_events import (
    DB, TARGETS, KINDS, READY, CALENDAR_REVIEW, INVALID, FAILED, QUOTA,
    NOT_ATTEMPTED, ALREADY, STORAGE_ERROR, MAX_BYTES, event_url, event_dates,
    fetch_event, history_ready, run_batch,
)
from halal_quant.etf_history import window

TODAY=date(2026,12,24)
NOW=datetime(2026,12,24,12,tzinfo=timezone.utc)
ISIN=next(iter(TARGETS))
KEY="fixture-test-key"


def dividend(**changes):
    return {"date":"2026-06-03","value":0.2,"unadjustedValue":0.4,
            "currency":"USD","recordDate":None,"declarationDate":None,
            "paymentDate":"2026-06-10","period":None,**changes}


def split(**changes):
    return {"date":"2026-06-03","split":"1.000000/8.000000",**changes}


def raw(rows):
    return json.dumps(rows).encode()


def seed_history(path,day=TODAY):
    for i,(_,venue,_) in TARGETS.items():
        ds=expected_dates(venue,*window(day))
        archive_history(path,i,raw([{"date": d,"open":11,"high":12,"low":9,"close":10,
                  "adjusted_close":9,"volume":100} for d in sorted(ds)]),day,
                  datetime.combine(day,datetime.min.time(),timezone.utc))


class ETFEvents(unittest.TestCase):
    def test_exact_urls_and_window(self):
        for i,(ticker,venue,_) in TARGETS.items():
            for kind,endpoint in KINDS.items():
                p=urllib.parse.urlsplit(event_url(i,kind,KEY,TODAY))
                self.assertEqual((p.scheme,p.netloc,p.path),("https","eodhd.com",f"/api/{endpoint}/{ticker}.{venue}"))
                self.assertEqual(urllib.parse.parse_qs(p.query),{
                    "api_token":[KEY],"fmt":["json"],"from":["2025-12-24"],"to":["2026-12-23"]})
        for i,k,key in [("AAPL","DIVIDENDS",KEY),(ISIN,"INVALID",KEY),(ISIN,"SPLITS","demo")]:
            with self.assertRaises(DataError):
                event_url(i,k,key,TODAY)

    def test_valid_empty_and_optional_dates(self):
        for k,r in [("DIVIDENDS",dividend()),("SPLITS",split())]:
            self.assertEqual(event_dates(raw([r]),k,TODAY),{"2026-06-03"})
            self.assertEqual(event_dates(b"[]",k,TODAY),set())
        self.assertEqual(event_dates(raw([dividend(currency="GBP",paymentDate="2027-01-05"),
               dividend(currency="GBP",value=0.1)]),"DIVIDENDS",TODAY),{"2026-06-03"})
        self.assertEqual(event_dates(raw([{"date":"2026-06-03","value":0,
              "unadjustedValue":0,"currency":"GBp"}]),"DIVIDENDS",TODAY),{"2026-06-03"})

    def test_reject_bad_dividends(self):
        records=[dividend(value=True),dividend(value=-1),dividend(value=float("nan")),
                 dividend(unadjustedValue=None),dividend(currency=None),dividend(currency="US D"),
                 dividend(date="2026-12-24"),dividend(date="2025-12-23"),
                 dividend(date="2026-6-3"),dividend(paymentDate="not-date"),
                 dividend(period=12),dividend(extra="unexpected")]
        for r in records:
            with self.subTest(r=r),self.assertRaisesRegex(DataError,INVALID):
                event_dates(raw([r]),"DIVIDENDS",TODAY)
        for b in (b'{"error":"quota"}',b'[null]',b'[{"date":1,"date":2}]',b' '* (MAX_BYTES+1)):
            with self.assertRaisesRegex(DataError,INVALID):
                event_dates(b,"DIVIDENDS",TODAY)

    def test_split_ratio_finite_positive(self):
        for bad in ["0/1","1/0","1:2","NaN/1","2/-1","1e9/1","1/2/3",2]:
            with self.assertRaisesRegex(DataError,INVALID):
                event_dates(raw([split(split=bad)]),"SPLITS",TODAY)
        self.assertEqual(event_dates(raw([split(split="104.000000/100.000000")]),"SPLITS",TODAY),{"2026-06-03"})

    def test_real_gate_uses_full_snapshot_same_day(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/HISTORY_DB
            self.assertFalse(history_ready(p,NOW))
            seed_history(p)
            self.assertTrue(history_ready(p,NOW))
            self.assertFalse(history_ready(p,NOW+timedelta(days=1)))
            with closing(sqlite3.connect(p)) as c,c:
                c.execute("UPDATE snapshots SET body_sha256='wrong' WHERE isin=?",(ISIN,))
            self.assertFalse(history_ready(p,NOW))

    def test_no_network_without_permissions_and_history(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            h=Path(td)/HISTORY_DB
            with patch("halal_quant.etf_events.datetime") as d:
                d.now.return_value=NOW
                for kw in ({},{"authorized":True},{"same_account":True},{"authorized":True,"same_account":True}):
                    with self.assertRaises(DataError):
                        run_batch(p,h,KEY,retrieve=lambda *_:self.fail("network"),**kw)
            self.assertFalse(p.exists())

    def test_six_calls_and_private_archives_exact_once(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            h=Path(td)/HISTORY_DB
            seed_history(h)
            calls=[]
            def retrieve(i,k,key,today):
                calls.append((i,k))
                return b"[]" if k=="SPLITS" else raw([dividend()])
            with patch("halal_quant.etf_events.datetime") as d:
                d.now.return_value=NOW
                states=run_batch(p,h,KEY,authorized=True,same_account=True,retrieve=retrieve)
                self.assertEqual(set(states.values()),{READY})
                self.assertEqual(len(calls),6)
                self.assertEqual(set(run_batch(p,h,KEY,authorized=True,same_account=True,retrieve=retrieve).values()),{ALREADY})
                self.assertEqual(len(calls),6)
            with closing(sqlite3.connect(p)) as c:
                rows=c.execute("SELECT kind, body, body_sha256 FROM event_snapshots").fetchall()
                self.assertEqual(len(rows),6)
                from hashlib import sha256
                for kind,b,digest in rows:
                    self.assertEqual(b,b"[]" if kind=="SPLITS" else raw([dividend()]))
                    self.assertEqual(digest,sha256(b).hexdigest())
            self.assertNotIn(KEY.encode(),p.read_bytes())
            self.assertNotIn("0.4",str(states))

    def test_non_session_flag_not_qualification(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB;h=Path(td)/HISTORY_DB;seed_history(h)
            with patch("halal_quant.etf_events.datetime") as d:
                d.now.return_value=NOW
                states=run_batch(p,h,KEY,authorized=True,same_account=True,
                    retrieve=lambda i,k,*_:raw([dividend(date="2026-04-04")]) if k=="DIVIDENDS" else b"[]")
            self.assertEqual(states[ISIN,"DIVIDENDS"],CALENDAR_REVIEW)

    def test_quota_and_secret_stop(self):
        for retrieve,status in [(lambda *_:KEY.encode(),INVALID),
                                (lambda *_:(_ for _ in ()).throw(DataError(QUOTA)),QUOTA),
                                (lambda *_:(_ for _ in ()).throw(DataError(KEY)),FAILED)]:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/DB;h=Path(td)/HISTORY_DB;seed_history(h)
                with patch("halal_quant.etf_events.datetime") as d:
                    d.now.return_value=NOW
                    states=run_batch(p,h,KEY,authorized=True,same_account=True,retrieve=retrieve)
                self.assertEqual(list(states.values()),[status]+[NOT_ATTEMPTED]*5)
                self.assertNotIn(KEY,str(states))
                self.assertNotIn(KEY.encode(),p.read_bytes())

    def test_transport_refuses_redirect_and_handles_429(self):
        class R:
            status=200
            headers={}
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def geturl(self):return "https://example.invalid"
        class O:
            def open(self,*_,**__):return R()
        with self.assertRaisesRegex(DataError,FAILED):
            fetch_event(ISIN,"DIVIDENDS",KEY,TODAY,opener=O())
        class Limit:
            def open(self,req,**_):raise urllib.error.HTTPError(req.full_url,429,"quota",{},None)
        with self.assertRaisesRegex(DataError,QUOTA) as cm:
            fetch_event(ISIN,"DIVIDENDS",KEY,TODAY,opener=Limit())
        self.assertNotIn(KEY,str(cm.exception))

    def test_storage_error_stops(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB;h=Path(td)/HISTORY_DB;seed_history(h)
            with patch("halal_quant.etf_events.datetime") as d,patch("halal_quant.etf_events.archive",side_effect=sqlite3.Error(KEY)):
                d.now.return_value=NOW
                states=run_batch(p,h,KEY,authorized=True,same_account=True,retrieve=lambda *_:b"[]")
            self.assertEqual(states[ISIN,"DIVIDENDS"],STORAGE_ERROR)
            self.assertEqual(list(states.values())[1:],[NOT_ATTEMPTED]*5)
