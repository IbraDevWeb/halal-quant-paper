import json
import tempfile
import unittest
from pathlib import Path
from halal_quant.data import DataError
from halal_quant.etf_catalog import catalog
from halal_quant.etf_probe import (
    TARGETS, MATCH, NO_MATCH, AMBIGUOUS, FAILED, ALREADY, NOT_ATTEMPTED,
    request_url, parse_identity, fetch_identity, run_batch,
)

ISIN = "IE00B27YCN58"
KEY = "fixture-test-key"

def body(isin=ISIN, **overrides):
    ticker, venue, currency = TARGETS[isin]
    return {"ISIN": isin, "Code": ticker, "Exchange": venue, "Currency": currency,
            "Type": "ETF", "previousClose": 12.34, **overrides}

class IdentityProbe(unittest.TestCase):
    def test_exact_pilot_scope(self):
        for fund in catalog()["funds"]:
            isin = fund["instrument_id"][5:]
            self.assertEqual(TARGETS[isin][0], fund["ticker"])
            self.assertEqual(TARGETS[isin][2], fund["listing_currency"])
            self.assertFalse(fund["eligible"])
        self.assertEqual(len(TARGETS), 3)
    def test_match_and_non_match(self):
        for isin in TARGETS:
            self.assertEqual(parse_identity(json.dumps([body(isin)]).encode(), isin), MATCH)
        for field, value in [("ISIN", None), ("Exchange", "PA"), ("Code", "ISWD"),
                             ("Currency", "USD"), ("Type", "Fund")]:
            self.assertEqual(parse_identity(json.dumps([body(**{field:value})]).encode(), ISIN), NO_MATCH)
    def test_ambiguity_and_bad_payload(self):
        self.assertEqual(parse_identity(json.dumps([body(), body()]).encode(), ISIN), AMBIGUOUS)
        for raw in [b'{"error":"quota"}', b'[{"ISIN":1,"ISIN":2}]', b'[null]']:
            with self.assertRaises(DataError):
                parse_identity(raw, ISIN)
    def test_url_fixed_and_key_validated(self):
        self.assertTrue(request_url(ISIN,KEY).startswith("https://eodhd.com/api/search/"+ISIN+"?"))
        for bad in ["//example.invalid", "demo"]:
            with self.assertRaises(DataError):
                request_url(ISIN,bad)
        with self.assertRaises(DataError):
            request_url("../evil",KEY)
    def test_reserve_once_no_retry_stop_failure(self):
        with tempfile.TemporaryDirectory() as td:
            calls=[]
            def retrieve(i,k):
                calls.append(i)
                raise DataError("sensitive keyed URL")
            p=Path(td)/"test.sqlite"
            with self.assertRaises(DataError):
                run_batch(p,KEY,retrieve=retrieve)
            self.assertFalse(p.exists())
            states=run_batch(p,KEY,authorized=True,retrieve=retrieve)
            self.assertEqual(calls,[ISIN])
            self.assertEqual(list(states.values()),[FAILED,NOT_ATTEMPTED,NOT_ATTEMPTED])
            self.assertEqual(set(run_batch(p,KEY,authorized=True,retrieve=retrieve).values()),{ALREADY})
            self.assertEqual(calls,[ISIN])
            self.assertNotIn(KEY.encode(),p.read_bytes())
    def test_response_redirect_rejected(self):
        class R:
            status=200
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def geturl(self):return "https://example.invalid"
        class O:
            def open(self,*_,**__):return R()
        with self.assertRaisesRegex(DataError, FAILED):
            fetch_identity(ISIN,KEY,opener=O())
    def test_no_result_values_returned(self):
        with tempfile.TemporaryDirectory() as td:
            class R:
                status=200
                def __enter__(self):return self
                def __exit__(self,*_):pass
                def geturl(self):return request_url(ISIN,KEY)
                def read(self,_):return json.dumps([body()]).encode()
            class O:
                def open(self,req,timeout):
                    self_outer.assertEqual(req.full_url,request_url(ISIN,KEY))
                    self_outer.assertEqual(req.get_method(),"GET")
                    return R()
            self_outer=self
            self.assertEqual(fetch_identity(ISIN,KEY,opener=O()),MATCH)
