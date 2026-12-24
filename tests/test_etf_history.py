import json
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import urllib.error
import urllib.parse

from halal_quant.data import DataError
from halal_quant.etf_history import (
    TARGETS, DB, RECEIVED, SHORT, EMPTY, INVALID, FAILED, QUOTA,
    NOT_ATTEMPTED, ALREADY, WARMUP, MAX_BYTES, STORAGE_ERROR,
    history_url, window, parse_history, fetch_history, run_batch,
)

ISIN = next(iter(TARGETS))
KEY = "fixture-test-key"
TODAY = date(2026, 12, 24)


def row(day, **updates):
    return {"date": day.isoformat(), "open": 10.5, "high": 12, "low": 10,
            "close": 11, "adjusted_close": 9, "volume": 100, **updates}


def body(today, n=1):
    return json.dumps([row(window(today)[0] + timedelta(days=i)) for i in range(n)]).encode()


class ETFHistory(unittest.TestCase):
    def test_scope_and_window(self):
        for isin, (ticker, venue, _) in TARGETS.items():
            parsed = urllib.parse.urlsplit(history_url(isin, KEY, TODAY))
            self.assertEqual((parsed.scheme, parsed.netloc, parsed.path),
                             ("https", "eodhd.com", f"/api/eod/{ticker}.{venue}"))
            self.assertEqual(urllib.parse.parse_qs(parsed.query),
                {"api_token":[KEY], "fmt":["json"], "period":["d"], "order":["a"],
                 "from":["2025-12-24"], "to":["2026-12-23"]})
        for i,k in [("AAPL",KEY),(ISIN,"demo"),(ISIN,"https://other.invalid")]:
            with self.assertRaises(DataError):
                history_url(i,k,TODAY)

    def test_parse_valid_no_qualification(self):
        self.assertEqual(parse_history(body(TODAY, WARMUP), TODAY), WARMUP)
        self.assertEqual(parse_history(b"[]", TODAY), 0)

    def test_reject_bad_payloads(self):
        day = window(TODAY)[0]
        bad = [b'{"error":"quota"}', b'[null]', b'[{"date":1,"date":2}]',
               b'[' + b' ' * MAX_BYTES + b']']
        bad += [json.dumps(v).encode() for v in [
            [row(TODAY)], [row(day-timedelta(days=1))], [row(day),row(day)],
            [row(day+timedelta(days=1)),row(day)], [row(day, high=9)],
            [row(day, close=0)], [row(day, adjusted_close=None)], [row(day, volume=-1)],
            [row(day, volume=True)], [row(day, open="10")], [row(day, close=float("nan"))],
            [row(day, volume=float("inf"))], [row(day, extra="unexpected")],
        ]]
        for payload in bad:
            with self.subTest(payload=payload[:100]), self.assertRaisesRegex(DataError, INVALID):
                parse_history(payload, TODAY)

    def test_no_network_without_both_confirmations(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/DB
            for kwargs in [{}, {"authorized":True}, {"identity_confirmed":True}]:
                with self.assertRaises(DataError):
                    run_batch(p,KEY,retrieve=lambda *_: self.fail("unexpected network"),**kwargs)
            self.assertFalse(p.exists())

    def test_archives_private_exact_payloads_once(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/DB
            calls=[]
            def retrieve(i,k,d):
                calls.append(i)
                return body(d, WARMUP if i==ISIN else 1)
            states=run_batch(p,KEY,authorized=True,identity_confirmed=True,retrieve=retrieve)
            self.assertEqual(states,{i:RECEIVED if i==ISIN else SHORT for i in TARGETS})
            self.assertEqual(calls,list(TARGETS))
            with sqlite3.connect(p) as c:
                rows=c.execute("SELECT isin,symbol,currency,body_sha256,body,utc_day FROM snapshots").fetchall()
                self.assertEqual(len(rows),3)
                for i,sym,cur,hash_value,raw,stamp in rows:
                    from hashlib import sha256
                    self.assertEqual(hash_value,sha256(raw).hexdigest())
                    self.assertEqual(sym,".".join(TARGETS[i][:2]))
                    self.assertEqual(cur,TARGETS[i][2])
                    self.assertEqual(parse_history(raw,date.fromisoformat(stamp)),WARMUP if i==ISIN else 1)
            self.assertNotIn(KEY.encode(),p.read_bytes())
            self.assertEqual(set(run_batch(p,KEY,authorized=True,identity_confirmed=True,retrieve=retrieve).values()),{ALREADY})
            self.assertEqual(calls,list(TARGETS))

    def test_stop_on_quota_and_no_sensitive_data(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            def retrieve(*_): raise DataError(QUOTA)
            self.assertEqual(list(run_batch(p,KEY,authorized=True,identity_confirmed=True,retrieve=retrieve).values()),
                             [QUOTA,NOT_ATTEMPTED,NOT_ATTEMPTED])
            self.assertNotIn(KEY.encode(),p.read_bytes())

    def test_empty_and_malformed_not_archived(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            states=run_batch(p,KEY,authorized=True,identity_confirmed=True,
                 retrieve=lambda i,*_:b"[]" if i==ISIN else b'{"detail":"error"}')
            self.assertEqual(list(states.values()),[EMPTY,INVALID,NOT_ATTEMPTED])
            with sqlite3.connect(p) as c:
                self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='snapshots'").fetchone())

    def test_secret_echo_rejected_and_no_storage_error_leak(self):
        for retrieve,expected in [(lambda *_:KEY.encode(),INVALID),(lambda *_:(_ for _ in ()).throw(DataError(KEY)),FAILED)]:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/DB
                result=run_batch(p,KEY,authorized=True,identity_confirmed=True,retrieve=retrieve)
                self.assertEqual(result[ISIN],expected)
                self.assertNotIn(KEY,str(result))
                self.assertNotIn(KEY.encode(),p.read_bytes())

    def test_redirect_and_429(self):
        class R:
            status=200
            headers={}
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def geturl(self):return "https://example.invalid"
        class O:
            def open(self,*_,**__):return R()
        with self.assertRaisesRegex(DataError,FAILED):
            fetch_history(ISIN,KEY,TODAY,opener=O())
        class Limit:
            def open(self,req,**_):raise urllib.error.HTTPError(req.full_url,429,"quota",{},None)
        with self.assertRaisesRegex(DataError,QUOTA) as cm:
            fetch_history(ISIN,KEY,TODAY,opener=Limit())
        self.assertNotIn(KEY,str(cm.exception))

    def test_fetch_returns_only_body_for_expected_url(self):
        url=history_url(ISIN,KEY,TODAY)
        raw=body(TODAY)
        class R:
            status=200
            headers={}
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def geturl(self):return url
            def read(self,_):return raw
        class O:
            def open(self,req,timeout):
                if req.full_url!=url or req.get_method()!="GET":raise AssertionError()
                return R()
        self.assertEqual(fetch_history(ISIN,KEY,TODAY,opener=O()),raw)

    def test_archive_failure_stops(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/DB
            with patch("halal_quant.etf_history.archive",side_effect=sqlite3.Error(KEY)):
                states=run_batch(p,KEY,authorized=True,identity_confirmed=True,retrieve=lambda i,k,d:body(d))
            self.assertEqual(list(states.values()),[STORAGE_ERROR,NOT_ATTEMPTED,NOT_ATTEMPTED])
            self.assertNotIn(KEY,str(states))
