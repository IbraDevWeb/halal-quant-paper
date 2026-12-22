"""Ephemeral reconciliation and live-probe quota handover: no network."""
import unittest,tempfile,sqlite3
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
from io import StringIO
from contextlib import redirect_stdout
from halal_quant.reconciliation import *
from halal_quant.shariah_probe import reserve,reserve_batch,date_info,parse_akinda,parse_ht
from tests.test_shariah_probe import enc,ak,ht
from halal_quant.prospective import ProspectiveStore
from tests.test_prospective import clock,T,Fake

ASOF="2026-12-22T21:00:00+00:00"
def audit(status="COMPLIANT",captured="2026-12-22T19:00:00+00:00"):
    return {"as_of":ASOF,"assets":[{"instrument_id":"XNAS:"+t,"manual_status":status,"manual_captured_at":captured} for t in TICKERS]}
def results():
    return {"AKINDA":{t:Result("FORMAT_RECONNU",status="CONFORME_DECLARE") for t in TICKERS},
            "HALAL_TERMINAL":{t:Result("FORMAT_RECONNU",status="CONFORME_DECLARE",date="PRESENTE",age_days=1,basis="CAPITALISATION") for t in TICKERS}}
def create_fixture_ledger(path):
    for p in TARGETS:
        reserve_batch(path,p,"2026-12-22")
        for t in TICKERS:reserve(path,p,t,"2026-12-22")
class Reconciliation(unittest.TestCase):
    def test_all_agree_never_authorize(self):
        rr=reconcile(results(),audit())
        self.assertTrue(all(x["comparison"]=="ACCORD_INDICATIF_FAVORABLE" for x in rr))
        self.assertTrue(all(not x["eligible"] and x["decision"]=="BLOQUE" for x in rr))
        self.assertTrue(all(x["akinda_date"]=="FRAICHEUR_NON_ETABLIE" for x in rr))
    def test_two_vs_zoya_divergence(self):
        self.assertTrue(all(x["comparison"]=="DIVERGENCE" for x in reconcile(results(),audit("DOUBTFUL"))))
    def test_incomplete(self):
        r=results();del r["AKINDA"]
        self.assertTrue(all(x["comparison"]=="COMPARAISON_INCOMPLETE" for x in reconcile(r,audit())))
    def test_old_zoya(self):
        self.assertTrue(all(x["zoya"]=="PERIME_OU_INVALIDE" for x in reconcile(results(),audit(captured="2026-12-01T19:00:00+00:00"))))
    def test_future_zoya(self):
        self.assertEqual(zoya_for(audit(captured="2026-12-23T00:00:00+00:00")["assets"][0],ASOF),"PERIME_OU_INVALIDE")
    def test_doubtful_all_no_favorable(self):
        r={p:{t:Result("FORMAT_RECONNU","DOUTEUX_DECLARE") for t in TICKERS} for p in TARGETS}
        self.assertTrue(all(x["comparison"]=="ACCORD_INDICATIF_NON_FAVORABLE" for x in reconcile(r,audit("DOUBTFUL"))))
    def test_stale(self):
        self.assertEqual(fresh_label(Result("FORMAT_RECONNU",date="PRESENTE",age_days=8)),"DATE_ANCIENNE")
        self.assertEqual(fresh_label(Result("FORMAT_RECONNU",date="PRESENTE",age_days=0,stale="OUI")),"PERIME_DECLARE")
    def test_akinda_updated_not_screened(self):
        r=parse_akinda(ak(last_scanned=None,last_updated="2026-01-01"),"AAPL")
        self.assertEqual(r.date,"ABSENTE");self.assertEqual(r.updated_date,"PRESENTE")
        self.assertEqual(fresh_label(r),"FRAICHEUR_NON_ETABLIE")
    def test_future_timestamp_same_day(self):
        n=datetime(2026,12,22,10,tzinfo=timezone.utc)
        self.assertEqual(date_info("2026-12-22T11:00:00Z",n),("FUTURE",None))
    def test_share_only_aggregate(self):
        b=StringIO()
        with redirect_stdout(b):show_cross_summary(reconcile(results(),audit()))
        s=b.getvalue()
        self.assertNotIn("AAPL",s);self.assertNotIn("CONFORME_DECLARE",s);self.assertIn("4 /4",s)
    def test_local_audit_no_write(self):
        with tempfile.TemporaryDirectory() as td:
            store=ProspectiveStore(Path(td)/"prospective.sqlite")
            store.add_review("XNAS:AAPL","COMPLIANT",clock=clock())
            with store.connect() as c:before=c.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
            rr=reconcile(results(),store.audit(T))
            self.assertEqual(rr[0]["zoya"],"CONFORME_DECLARE")
            self.assertFalse(rr[0]["eligible"])
            with store.connect() as c:after=c.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
            self.assertEqual(before,after)
            self.assertEqual(store.audit(T)["eligible_count"],0)
class Handover(unittest.TestCase):
    def test_missing_no_create(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/RESERVATIONS_NAME
            with self.assertRaises(ProbeError):verified_ledger(p)
            self.assertFalse(p.exists())
    def test_empty_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/RESERVATIONS_NAME
            reserve_batch(p,"AKINDA","2026-12-22");reserve(p,"AKINDA","AAPL","2026-12-22")
            with self.assertRaises(ProbeError):verified_ledger(p)
    def test_legacy_marker(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/RESERVATIONS_NAME;create_fixture_ledger(p)
            before=p.read_bytes()
            self.assertEqual(len(verified_ledger(p)),2)
            self.assertEqual(before,p.read_bytes())
            self.assertFalse(reserve_batch(p,"AKINDA","2026-12-22"))
    def test_guard_today_no_io(self):
        with patch("halal_quant.reconciliation.today",return_value="2026-12-22"),patch("halal_quant.reconciliation.confirm",side_effect=AssertionError("unexpected network opt-in")),redirect_stdout(StringIO()):
            interactive(None)
    def test_guard_existing_batch(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/RESERVATIONS_NAME;create_fixture_ledger(p)
            for x in TARGETS:reserve_batch(p,x,"2026-12-23")
            class Store:
                path=Path(td)/"prospective.sqlite"
                def audit(self):raise AssertionError("no need to read")
            with patch("halal_quant.reconciliation.today",return_value="2026-12-23"),patch("halal_quant.reconciliation.confirm",side_effect=AssertionError("unexpected network opt-in")),redirect_stdout(StringIO()):
                interactive(Store())
