"""Offline stock-event tests with synthetic identities, bars and event payloads."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout, closing
import io
import json
import sqlite3
import tempfile
import unittest
from urllib.parse import urlsplit, parse_qs

from halal_quant.data import DataError
from halal_quant.prospective import PILOT, ProspectiveStore
from halal_quant import stock_events as se
from tests.test_stock_history_audit import recent, LocalTransport, NEW
from tests.test_prospective import bar, quote, clock

NOW=datetime(2026,12,25,12,tzinfo=timezone.utc)
KEY="syntheticKey123"
I=next(iter(PILOT))


def identity(i, **updates):
    return {"Code":i.split(":")[1],"Exchange":"US","Type":"Common Stock","Currency":"USD",
            "ISIN":se.ISINS[i],"isPrimary":True,**updates}


class StockEvents(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/"prospective.sqlite"
        self.store=ProspectiveStore(self.path)
        self.event_path=self.path.parent/se.DB
        self.calls=[]
        self.ds=recent("2026-12-23",269)
        for i in PILOT:
            self.store.capture("TWELVE",i,LocalTransport(quote(i,[bar(d) for d in self.ds]+[bar("2026-12-24")]),270),clock=clock(NEW))

    def retrieve(self,url,key):
        self.assertEqual(key,KEY)
        p=urlsplit(url)
        self.assertEqual((p.scheme,p.netloc),("https","eodhd.com"))
        q=parse_qs(p.query)
        self.assertEqual(q["api_token"],[KEY])
        self.calls.append(p.path)
        if p.path.startswith("/api/search/"):
            i=next(i for i,v in se.ISINS.items() if p.path.endswith(v))
            return json.dumps([identity(i)]).encode()
        self.assertIn(p.path.split("/")[2],("div","splits"))
        self.assertLessEqual((datetime.fromisoformat(q["to"][0])-datetime.fromisoformat(q["from"][0])).days,364)
        return b"[]"

    def run_batch(self,**kwargs):
        options=dict(authorized=True,same_account=True,retrieve=self.retrieve,clock=lambda:NOW)
        options.update(kwargs)
        return se.run_batch(self.event_path,self.path,KEY,**options)

    def test_free_intersection_and_readonly_price_archives(self):
        before=self.path.read_bytes()
        ws=se.windows(self.path,NOW)
        for w in ws.values():
            self.assertGreater(w["outside"],0)
            self.assertEqual(w["outside"]+len(w["covered"]),269)
            self.assertGreaterEqual(w["start"],NOW.date()-timedelta(days=365))
            self.assertEqual(w["end"].isoformat(),"2026-12-23")
        self.assertEqual(self.path.read_bytes(),before)
        ids,events,outside=self.run_batch()
        self.assertEqual(set(ids.values()),{se.MATCH})
        self.assertEqual(set(events.values()),{se.READY})
        self.assertEqual(len(self.calls),12)
        self.assertTrue(all("/search/" in p for p in self.calls[:4]))
        self.assertTrue(all("/search/" not in p for p in self.calls[4:]))
        self.assertEqual(outside,{i:w["outside"] for i,w in ws.items()})
        with closing(sqlite3.connect(self.event_path)) as c:
            rows=c.execute("SELECT instrument,requested_from,requested_to,price_record_sha,body FROM stock_events").fetchall()
            self.assertEqual(len(rows),8)
            for i,a,b,h,body in rows:
                self.assertEqual((a,b,h,body),(ws[i]["start"].isoformat(),ws[i]["end"].isoformat(),ws[i]["record_sha"],b"[]"))
        self.assertNotIn(KEY.encode(),self.event_path.read_bytes())
        self.assertEqual(self.path.read_bytes(),before)

    def test_one_reserved_batch_no_retry(self):
        self.run_batch()
        ids,events,_=self.run_batch()
        self.assertEqual(set(ids.values()),{se.ALREADY})
        self.assertEqual(set(events.values()),{se.ALREADY})
        self.assertEqual(len(self.calls),12)

    def test_unapproved_or_other_account_never_reserves(self):
        for kwargs in ({"authorized":False},{"same_account":False}):
            with self.assertRaises(DataError):
                self.run_batch(**kwargs)
        self.assertFalse(self.event_path.exists())
        self.assertEqual(self.calls,[])

    def test_bad_history_never_reserves(self):
        self.store.capture("TWELVE",I,LocalTransport(None,270),clock=clock("2026-12-25T10:00:00Z"))
        with self.assertRaises(DataError):
            self.run_batch()
        self.assertFalse(self.event_path.exists())
        self.assertEqual(self.calls,[])

    def test_identity_fail_closed_stop_before_events(self):
        def bad(url,key):
            self.calls.append(urlsplit(url).path)
            return json.dumps([identity(I,isPrimary=False)]).encode()
        ids,events,_=self.run_batch(retrieve=bad)
        self.assertEqual(ids[I],se.NO_MATCH)
        self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})
        self.assertEqual(len(self.calls),1)
        self.assertEqual(se.parse_identity(json.dumps([identity(I),identity(I)]).encode(),I),se.AMBIGUOUS)
        for field in ("ISIN","Code","Exchange","Currency","Type"):
            self.assertEqual(se.parse_identity(json.dumps([identity(I,**{field:"bad"})]).encode(),I),se.NO_MATCH)

    def test_quota_stops_event_requests(self):
        def limited(url,key):
            if "/search/" in url:
                return self.retrieve(url,key)
            self.calls.append(urlsplit(url).path)
            raise DataError(se.QUOTA)
        ids,events,_=self.run_batch(retrieve=limited)
        self.assertEqual(set(ids.values()),{se.MATCH})
        self.assertEqual(events[I,"DIVIDENDS"],se.QUOTA)
        self.assertEqual(len(self.calls),5)
        self.assertEqual(list(events.values()).count(se.NOT_ATTEMPTED),7)

    def test_reject_out_of_window_and_token_in_body(self):
        for raw in (b'[{"date":"2020-01-01","value":2,"unadjustedValue":2,"currency":"USD"}]',
                    json.dumps([{"date":"2026-12-22","value":1,"unadjustedValue":1,"currency":"USD","period":KEY}]).encode()):
            with self.subTest(raw=raw):
                # New isolated ledger for each deliberately bad case.
                self.event_path=self.path.parent/("events"+str(len(self.calls))+".sqlite")
                def broken(url,key):
                    return self.retrieve(url,key) if "/search/" in url else raw
                _,events,_=self.run_batch(retrieve=broken)
                self.assertEqual(events[I,"DIVIDENDS"],se.INVALID)
                with closing(sqlite3.connect(self.event_path)) as c:
                    self.assertEqual(c.execute("SELECT count(*) FROM stock_events").fetchone()[0],0)

    def test_event_on_unexpected_session_archived_but_not_qualified(self):
        def synthetic(url,key):
            if "/search/" in url or "/splits/" in url:
                return self.retrieve(url,key)
            return b'[{"date":"2026-12-20","value":1,"unadjustedValue":1,"currency":"USD"}]'
        _,events,_=self.run_batch(retrieve=synthetic)
        self.assertTrue(all(events[i,"DIVIDENDS"]==se.CALENDAR_REVIEW for i in PILOT))

    def test_rollover_stops_before_events(self):
        ticks=[NOW]*9+[NOW+timedelta(days=1)]*5
        _,events,_=self.run_batch(clock=lambda:ticks.pop(0))
        self.assertEqual(len(self.calls),4)
        self.assertEqual(events[I,"DIVIDENDS"],"JOUR_UTC_CHANGE")

    def test_declined_interactive_no_key(self):
        with patch.object(se,"windows",return_value={}),patch("builtins.input",return_value="non"),patch.object(se,"secret",side_effect=AssertionError),redirect_stdout(io.StringIO()):
            se.interactive(self.store)
        self.assertFalse(self.event_path.exists())

    def test_interactive_safe_summary(self):
        ids=dict.fromkeys(se.ISINS,se.MATCH)
        events={(i,k):se.READY for i in se.ISINS for k in se.KINDS}
        with patch.object(se,"windows",return_value={}),patch("builtins.input",return_value="oui"),patch.object(se,"secret",return_value=KEY),patch.object(se,"run_batch",return_value=(ids,events,dict.fromkeys(ids,20))),redirect_stdout(io.StringIO()) as out:
            se.interactive(self.store)
        result=out.getvalue()
        self.assertIn("Réponses archivées : 8 / 8",result)
        self.assertNotIn(KEY,result)
        self.assertNotIn("2026-12-23",result)
        self.assertIn("aucune qualification",result)


if __name__=="__main__":
    unittest.main()
