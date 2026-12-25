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
            i=next(i for i,v in se.ISINS.items() if p.path.rsplit("/",1)[1] in (v,i.split(":")[1]))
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

    def mapping(self,i,**updates):
        row={"symbol":i.split(":")[1]+".US","isin":se.ISINS[i],
             "cusip":se.ISINS[i][2:-1],"cik":PILOT[i],**updates}
        return {"meta":{"total":1,"limit":100,"offset":0},"data":[row],"links":{"next":None}}

    def incomplete_search(self,url,key):
        p=urlsplit(url)
        if p.path.startswith("/api/search/"):
            self.calls.append(p.path)
            i="XNAS:"+p.path.rsplit("/",1)[1]
            return json.dumps([identity(i,ISIN=None)]).encode()
        if p.path=="/api/id-mapping":
            self.calls.append(p.path)
            q=parse_qs(p.query)
            self.assertEqual(q["api_token"],[KEY])
            self.assertEqual(q["page[limit]"],["100"])
            self.assertEqual(q["page[offset]"],["0"])
            i="XNAS:"+q["filter[symbol]"][0].removesuffix(".US")
            return json.dumps(self.mapping(i)).encode()
        return self.retrieve(url,key)

    def test_mapping_all_four_within_one_sixteen_call_reservation(self):
        diagnostics={}
        ids,events,_=self.run_batch(retrieve=self.incomplete_search,allow_mapping=True,diagnostics=diagnostics)
        self.assertEqual(set(ids.values()),{se.MATCH})
        self.assertEqual(set(events.values()),{se.READY})
        self.assertEqual(len(self.calls),16)
        for i in se.ISINS:
            self.assertEqual(diagnostics[i],[("SYMBOLE",("ISIN_NON_RENSEIGNE",)),
                ("MAPPING",("MAPPING_SYMBOLE_ISIN_EXACTS","CUSIP_CORRESPONDANT","CIK_CORRESPONDANT"))])
        self.assertEqual(self.calls[:8:2],["/api/search/"+i.split(":")[1] for i in se.ISINS])
        self.assertEqual(self.calls[1:8:2],["/api/id-mapping"]*4)
        self.assertTrue(se.already_reserved(self.event_path,NOW.date()))
        ids,events,_=self.run_batch(retrieve=self.incomplete_search,allow_mapping=True)
        self.assertEqual(set(ids.values()),{se.ALREADY})
        self.assertEqual(len(self.calls),16)
        with closing(sqlite3.connect(self.event_path)) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM stock_events").fetchone()[0],8)
        self.assertNotIn(KEY.encode(),self.event_path.read_bytes())

    def test_missing_primary_cannot_use_mapping(self):
        for v in (None,""):
            row=identity(I,isPrimary=v)
            self.assertEqual(se.identity_diagnostic(json.dumps([row]).encode(),I),
                             (se.NO_MATCH,("PRIMAIRE_NON_RENSEIGNE",),False))
        row=identity(I,ISIN=None)
        del row["isPrimary"]
        diag={}
        def incomplete(url,key):
            self.calls.append(urlsplit(url).path)
            return json.dumps([row]).encode()
        ids,events,_=self.run_batch(retrieve=incomplete,allow_mapping=True,diagnostics=diag)
        self.assertEqual(ids[I],se.NO_MATCH)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})
        self.assertEqual(diag[I],[("SYMBOLE",("ISIN_NON_RENSEIGNE","PRIMAIRE_NON_RENSEIGNE"))])

    def test_mapping_failure_stops_before_events(self):
        for n,(change,reason) in enumerate((
            ({"isin":None},"MAPPING_ISIN_NON_RENSEIGNE"),
            ({"isin":"other"},"MAPPING_ISIN_NON_CORRESPONDANT"),
            ({"symbol":"OTHER.US"},"MAPPING_SYMBOLE_NON_CORRESPONDANT"),
            ({"cusip":"other"},"MAPPING_CUSIP_NON_CORRESPONDANT"),
            ({"cik":"1"},"MAPPING_CIK_NON_CORRESPONDANT"),
        )):
            self.event_path=self.path.parent/f"mappingbad{n}.sqlite"
            def conflict(url,key):
                if urlsplit(url).path=="/api/id-mapping":
                    self.calls.append("/api/id-mapping")
                    return json.dumps(self.mapping(I,**change)).encode()
                return self.incomplete_search(url,key)
            before=len(self.calls)
            diag={}
            ids,events,_=self.run_batch(retrieve=conflict,allow_mapping=True,diagnostics=diag)
            self.assertEqual(ids[I],se.NO_MATCH)
            self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})
            self.assertEqual(len(self.calls)-before,2)
            self.assertEqual(diag[I][-1],("MAPPING",(reason,)))

    def test_mapping_shape_and_uniqueness(self):
        def parse(obj):
            return se.mapping_diagnostic(json.dumps(obj).encode(),I)
        self.assertEqual(parse(self.mapping(I))[:1],(se.MATCH,))
        self.assertEqual(parse(self.mapping(I,cusip=None,cik=None)),
            (se.MATCH,("MAPPING_SYMBOLE_ISIN_EXACTS","CUSIP_NON_RENSEIGNE","CIK_NON_RENSEIGNE")))
        self.assertEqual(parse(self.mapping(I,cik=PILOT[I].lstrip("0")))[0],se.MATCH)
        empty=self.mapping(I)
        empty["data"]=[]
        empty["meta"]["total"]=0
        self.assertEqual(parse(empty),(se.NO_MATCH,("MAPPING_VIDE",)))
        for mode in ("total","duplicate","next"):
            obj=self.mapping(I)
            if mode=="total": obj["meta"]["total"]=2
            elif mode=="duplicate": obj["data"]*=2
            else: obj["links"]["next"]="https://example.test/page2"
            self.assertEqual(parse(obj),(se.AMBIGUOUS,("MAPPING_MULTIPLE_OU_PAGINE",)))
        for mode in ("shape","offset","inconsistent","boolean","limit"):
            obj=self.mapping(I)
            if mode=="shape": del obj["links"]
            elif mode=="offset": obj["meta"]["offset"]=100
            elif mode=="inconsistent": obj["meta"]["total"]=0
            elif mode=="boolean": obj["meta"]["total"]=True
            else: obj["meta"]["limit"]=101
            with self.assertRaises(DataError):
                parse(obj)

    def test_rollover_before_mapping_no_second_query(self):
        ticks=[NOW]*3+[NOW+timedelta(days=1)]*3
        diag={}
        ids,events,_=self.run_batch(retrieve=self.incomplete_search,allow_mapping=True,diagnostics=diag,clock=lambda:ticks.pop(0))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(ids[I],"JOUR_UTC_CHANGE")
        self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})
        self.assertEqual(diag[I],[("SYMBOLE",("ISIN_NON_RENSEIGNE",)),("MAPPING",("JOUR_UTC_CHANGE",))])

    def test_explicit_mismatch_stops_even_with_mapping_authorized(self):
        diag={}
        def conflict(url,key):
            self.calls.append(urlsplit(url).path)
            return json.dumps([identity(I,isPrimary=False,ISIN="wrong")]).encode()
        ids,events,_=self.run_batch(retrieve=conflict,allow_mapping=True,diagnostics=diag)
        self.assertEqual(ids[I],se.NO_MATCH)
        self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})
        self.assertEqual(len(self.calls),1)
        self.assertEqual(diag[I],[("SYMBOLE",("ISIN_NON_CORRESPONDANT","PRIMAIRE_NON_DECLARE"))])
        self.assertNotIn("wrong",str(diag))

    def test_missing_identity_fields_are_not_accepted(self):
        for field,label in (("ISIN","ISIN"),("Currency","DEVISE"),("Type","TYPE")):
            row=identity(I)
            del row[field]
            self.assertEqual(se.identity_diagnostic(json.dumps([row]).encode(),I),
                             (se.NO_MATCH,(label+"_NON_RENSEIGNE",),field=="ISIN"))
        for flag in (1,"true",[],{}):
            self.assertEqual(se.identity_diagnostic(json.dumps([identity(I,isPrimary=flag)]).encode(),I),
                             (se.NO_MATCH,("PRIMAIRE_FORMAT_NON_RECONNU",),False))

    def test_same_vendor_symbol_or_isin_conflict_ambiguous(self):
        for rows,reason in (
            ([identity(I),identity(I,ISIN="wrong")],"PLUSIEURS_LIGNES_SYMBOLE_US"),
            ([identity(I),identity(I,Code="OTHER")],"ISIN_US_AVEC_AUTRE_SYMBOLE"),
            ([identity(I,isPrimary=None),identity(I,Code="OTHER")],"ISIN_US_AVEC_AUTRE_SYMBOLE"),
            ([identity(I)]+[{}]*49,"LIMITE_RESULTATS_ATTEINTE"),
        ):
            self.assertEqual(se.identity_diagnostic(json.dumps(rows).encode(),I),
                             (se.AMBIGUOUS,(reason,),False))

    def test_no_us_listing_diagnostic_cannot_use_mapping(self):
        row=identity(I,Exchange="BA",Currency="ARS")
        self.assertEqual(se.identity_diagnostic(json.dumps([row]).encode(),I),
                         (se.NO_MATCH,("COTATION_SYMBOLE_US_NON_RETROUVEE",),False))
        row=identity(I,Code="OTHER")
        self.assertEqual(se.identity_diagnostic(json.dumps([row]).encode(),I),
                         (se.NO_MATCH,("ISIN_US_AVEC_AUTRE_SYMBOLE",),False))

    def test_mapping_quota_failure_no_events(self):
        diag={}
        def limited(url,key):
            if "/search/" in url:
                return self.incomplete_search(url,key)
            self.calls.append(urlsplit(url).path)
            raise DataError(se.QUOTA)
        ids,events,_=self.run_batch(retrieve=limited,allow_mapping=True,diagnostics=diag)
        self.assertEqual(ids[I],se.QUOTA)
        self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})
        self.assertEqual(diag[I],[("SYMBOLE",("ISIN_NON_RENSEIGNE",)),("MAPPING",(se.QUOTA,))])
        self.assertEqual(len(self.calls),2)

    def test_no_mapping_on_invalid_empty_body_or_without_optin(self):
        for n,raw in enumerate((json.dumps([identity(I,ISIN=None)]).encode(),
                                b'{"error":"private example"}',b"[]")):
            self.event_path=self.path.parent/f"nomap{n}.sqlite"
            def bad(url,key):
                self.calls.append(urlsplit(url).path)
                return raw
            before=len(self.calls)
            ids,events,_=self.run_batch(retrieve=bad,allow_mapping=(n!=0))
            self.assertEqual(len(self.calls)-before,1)
            self.assertEqual(set(events.values()),{se.NOT_ATTEMPTED})

    def test_mapping_only_probe_does_not_change_event_reservation(self):
        se.reserve(self.event_path,NOW.date())
        before=self.event_path.read_bytes()
        ledger=self.path.parent/se.MAPPING_LEDGER
        options=dict(authorized=True,same_account=True,retrieve=self.incomplete_search,clock=lambda:NOW)
        ids,diag=se.run_mapping_probe(ledger,KEY,**options)
        self.assertEqual(set(ids.values()),{se.MATCH})
        self.assertEqual(self.calls,["/api/id-mapping"]*4)
        self.assertEqual(self.event_path.read_bytes(),before)
        self.assertTrue(se.already_reserved(ledger,NOW.date()))
        with closing(sqlite3.connect(ledger)) as c:
            self.assertEqual(c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[("batches",)])
        self.assertNotIn(KEY.encode(),ledger.read_bytes())
        for isin in se.ISINS.values():
            self.assertNotIn(isin.encode(),ledger.read_bytes())
        ids,diag=se.run_mapping_probe(ledger,KEY,**options)
        self.assertEqual(set(ids.values()),{se.ALREADY})
        self.assertEqual(diag,{})
        self.assertEqual(len(self.calls),4)

    def test_mapping_probe_stops_on_incomplete_and_requires_opt_in(self):
        ledger=self.path.parent/se.MAPPING_LEDGER
        for kwargs in ({"authorized":False,"same_account":True},{"authorized":True,"same_account":False}):
            with self.assertRaises(DataError):
                se.run_mapping_probe(ledger,KEY,retrieve=self.incomplete_search,clock=lambda:NOW,**kwargs)
        self.assertFalse(ledger.exists())
        self.assertEqual(self.calls,[])
        def missing(url,key):
            self.calls.append(urlsplit(url).path)
            return json.dumps(self.mapping(I,isin=None)).encode()
        ids,diag=se.run_mapping_probe(ledger,KEY,authorized=True,same_account=True,retrieve=missing,clock=lambda:NOW)
        self.assertEqual(ids[I],se.NO_MATCH)
        self.assertEqual(list(ids.values()).count(se.NOT_ATTEMPTED),3)
        self.assertEqual(self.calls,["/api/id-mapping"])
        self.assertFalse(self.event_path.exists())

    def test_mapping_interactive_decline_and_preflight(self):
        with patch("builtins.input",return_value="non"),patch.object(se,"secret",side_effect=AssertionError),redirect_stdout(io.StringIO()):
            se.interactive_mapping(self.store)
        ledger=self.path.parent/se.MAPPING_LEDGER
        self.assertFalse(ledger.exists())
        se.reserve(ledger,NOW.date(),schema=se.MAPPING_SCHEMA)
        with patch.object(se,"datetime") as dt,patch("builtins.input",side_effect=AssertionError),patch.object(se,"secret",side_effect=AssertionError),redirect_stdout(io.StringIO()) as out:
            dt.now.return_value=NOW
            se.interactive_mapping(self.store)
        self.assertIn("déjà tenté",out.getvalue())

    def test_preflight_already_reserved_requires_no_key_or_confirmation(self):
        se.reserve(self.event_path,NOW.date())
        self.assertFalse(se.already_reserved(self.event_path,NOW.date()+timedelta(days=1)))
        with patch.object(se,"windows",return_value={}),patch.object(se,"datetime") as dt,patch("builtins.input",side_effect=AssertionError),patch.object(se,"secret",side_effect=AssertionError),redirect_stdout(io.StringIO()) as out:
            dt.now.return_value=NOW
            se.interactive(self.store)
        self.assertIn("déjà tenté",out.getvalue())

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
