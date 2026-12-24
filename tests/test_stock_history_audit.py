"""Synthetic archives only; no provider data or network in this suite."""
import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date,timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from halal_quant.calendar_check import scheduled
from halal_quant.data import DataError
from halal_quant.prospective import PILOT,ProspectiveStore
from halal_quant.stock_history_audit import (audit_stock_histories, audit_stock_history_bundle,
    interactive, _band, PRICE_BOUNDS, VOLUME_BOUNDS)
from tests.test_prospective import bar,quote,clock

OLD="2026-12-23T12:00:00Z"
NEW="2026-12-24T12:00:00Z"
LATER="2026-12-25T12:00:00Z"
I=next(iter(PILOT))


def recent(end,n):
    ds=[]
    d=date.fromisoformat(end)
    while len(ds)<n:
        if scheduled(d):
            ds.append(d.isoformat())
        d-=timedelta(days=1)
    return ds


class LocalTransport:
    def __init__(self,body,window=100):
        self.body=body
        self.price_window=window
    def fetch(self,*_):
        if self.body is None:
            raise DataError("fixture failed")
        return self.body


class StockHistoryAudit(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"prospective.sqlite"
        self.store=ProspectiveStore(self.path)

    def capture(self,i,stamp,values,window=100,**meta):
        return self.store.capture("TWELVE",i,LocalTransport(quote(i,values,**meta) if values is not None else None,window),clock=clock(stamp))

    def result(self,stamp=NEW):
        return {r["instrument"]:r for r in audit_stock_histories(self.path,as_of=stamp)}

    def seed(self,i=I):
        old=[bar(d) for d in recent("2026-12-22",99)]
        new=[bar(d,close="105.00") for d in recent("2026-12-23",269)]
        # unfinished current candle omitted, even if it differs next day
        old.insert(0,bar("2026-12-23",close="99"))
        new.insert(0,bar("2026-12-24",close="99"))
        self.capture(i,OLD,old)
        self.capture(i,NEW,new,270)

    def test_expanded_window_stable_and_no_private_values(self):
        for i in PILOT:
            self.seed(i)
        before=self.path.read_bytes()
        with patch("urllib.request.urlopen",side_effect=AssertionError("network")),patch("urllib.request.build_opener",side_effect=AssertionError("network")):
            values,group=audit_stock_history_bundle(self.path,as_of=NEW)
            reports={r["instrument"]:r for r in values}
            with patch("halal_quant.stock_history_audit.audit_stock_history_bundle",return_value=(values,group)),redirect_stdout(io.StringIO()) as out:
                interactive(self.store)
            self.assertEqual(group["status"],"AUCUNE_MODIFICATION")
        self.assertEqual(self.path.read_bytes(),before)
        for r in reports.values():
            self.assertEqual(r["status"],"HISTORIQUE_AUDITE")
            self.assertTrue(r["threshold"])
            self.assertFalse(r["qualified"])
            self.assertEqual(r["received"],269)
            self.assertEqual(r["comparison"],"STABLE_SUR_SEANCES_COMMUNES")
            self.assertEqual(r["counts"],{"common":99,"identical":99,"ohlc_changed":0,
                "close_changed":0,"volume_changed":0,"any_changed":0,"prior_only":0,"latest_only":170})
            self.assertNotIn("2026-12-23",str(r))
            self.assertNotIn("105.00",str(r))
        self.assertIn("Comparaisons stables : 4 / 4",out.getvalue())
        for s in ("105.00","2026-12-22","unadjustedValue"):
            self.assertNotIn(s,out.getvalue())

    def test_exact_numeric_changes_and_counts(self):
        a,b,c="2026-12-18","2026-12-21","2026-12-22"
        self.capture(I,OLD,[bar(a),bar(b),bar(c)])
        self.capture(I,NEW,[bar(a,open="99"),bar(b,close="104.99999",volume="201"),bar(c,volume="0"),bar("2026-12-23")])
        r=self.result()[I]
        self.assertEqual(r["comparison"],"DIFFERENCES_A_EXAMINER")
        self.assertEqual(r["counts"],{"common":3,"identical":0,"ohlc_changed":2,
            "close_changed":1,"volume_changed":2,"any_changed":3,"prior_only":0,"latest_only":1})
        self.assertEqual(r["zero_volume"],1)
        self.assertFalse(r["qualified"])

    def _seed_group(self, change=lambda i:"2026-12-22"):
        dates=("2026-12-18","2026-12-21","2026-12-22")
        for i in PILOT:
            self.capture(i,OLD,[bar(d) for d in dates])
            new=[bar(d,high="110.001",volume="220") if d==change(i) else bar(d) for d in dates]
            self.capture(i,NEW,new+[bar("2026-12-23")])

    def test_same_latest_revision_and_relative_bands(self):
        self._seed_group()
        before=self.path.read_bytes()
        reports,group=audit_stock_history_bundle(self.path,as_of=NEW)
        self.assertEqual(group,{"comparable":4,"status":"UNE_MEME_SEANCE_MODIFIEE_POUR_LES_QUATRE",
            "any_dates":1,"all_dates":1,"all_old_last":True})
        for r in reports:
            self.assertEqual(r["comparison"],"DIFFERENCES_A_EXAMINER")
            rev=r["revisions"]
            self.assertEqual(rev["field_changes"],{"open":0,"high":1,"low":0,"close":0,"volume":1})
            self.assertEqual(rev["price_bands"],[1,0,0,0])
            self.assertEqual(rev["volume_bands"],[0,0,1,0,0])
            self.assertEqual((rev["volume_up"],rev["volume_down"],rev["older_changed"]),(1,0,0))
            self.assertTrue(rev["old_last_changed"])
            self.assertFalse(r["qualified"])
        with patch("halal_quant.stock_history_audit.audit_stock_history_bundle",return_value=(reports,group)),redirect_stdout(io.StringIO()) as out:
            interactive(self.store)
        for private in ("2026-12-22","2026-12-23","110.001","220"):
            self.assertNotIn(private,out.getvalue())
            self.assertNotIn(private,str((reports,group)))
        self.assertEqual(self.path.read_bytes(),before)
        self.assertIn("UNE_MEME_SEANCE_MODIFIEE_POUR_LES_QUATRE",out.getvalue())

    def test_same_older_revision_is_not_last(self):
        self._seed_group(lambda i:"2026-12-21")
        reports,group=audit_stock_history_bundle(self.path,as_of=NEW)
        self.assertEqual(group["status"],"UNE_MEME_SEANCE_MODIFIEE_POUR_LES_QUATRE")
        self.assertFalse(group["all_old_last"])
        self.assertTrue(all(r["revisions"]["older_changed"]==1 for r in reports))

    def test_same_counts_different_dates_not_synchronous(self):
        self._seed_group(lambda i:"2026-12-21" if i==I else "2026-12-22")
        reports,group=audit_stock_history_bundle(self.path,as_of=NEW)
        self.assertTrue(all(r["counts"]["any_changed"]==1 for r in reports))
        self.assertEqual((group["status"],group["any_dates"],group["all_dates"]),
                         ("MODIFICATIONS_NON_IDENTIQUES_ENTRE_TITRES",2,0))

    def test_different_capture_days_not_synchronous(self):
        for i in PILOT:
            stamp="2026-12-22T12:00:00Z" if i==I else OLD
            ds=["2026-12-21"] if i==I else ["2026-12-21","2026-12-22"]
            self.capture(i,stamp,[bar(d) for d in ds])
            self.capture(i,NEW,[bar("2026-12-21",high="111"),bar("2026-12-22"),bar("2026-12-23")])
        _,g=audit_stock_history_bundle(self.path,as_of=NEW)
        self.assertEqual(g["status"],"JOURS_DE_CAPTURE_DIFFERENTS")
        self.assertIsNone(g["all_dates"])

    def test_no_group_if_not_all_comparable(self):
        self.seed()
        _,g=audit_stock_history_bundle(self.path,as_of=NEW)
        self.assertEqual((g["comparable"],g["status"]),(1,"COMPARAISON_GROUPE_NON_ETABLIE"))
        self.assertIsNone(g["any_dates"])

    def test_zero_volume_prior_not_relative(self):
        self.capture(I,OLD,[bar("2026-12-22",volume="0")])
        self.capture(I,NEW,[bar("2026-12-22",volume="123"),bar("2026-12-23")])
        rev=self.result()[I]["revisions"]
        self.assertEqual(rev["volume_bands"],[0,0,0,0,1])
        self.assertEqual(rev["volume_up"],1)

    def test_relative_band_boundaries(self):
        d=Decimal
        for amount,expected in (("100.01",0),("100.01001",1),("100.1",1),("100.1001",2),("101",2),("101.00001",3)):
            self.assertEqual(_band(d("100"),d(amount),PRICE_BOUNDS),expected)
        self.assertEqual(_band(d("1000"),d("999"),VOLUME_BOUNDS),0)
        self.assertEqual(_band(d("0"),d("1"),VOLUME_BOUNDS),4)

    def test_no_database_no_creation(self):
        missing=self.path.parent/"other.sqlite"
        self.assertEqual({r["status"] for r in audit_stock_histories(missing,as_of=NEW)},{"BASE_ABSENTE"})
        self.assertFalse(missing.exists())

    def test_single_success_does_not_imply_stability(self):
        self.capture(I,NEW,[bar("2026-12-23")])
        r=self.result()[I]
        self.assertEqual(r["comparison"],"CAPTURE_PRECEDENTE_ABSENTE")
        self.assertNotIn("counts",r)

    def test_failed_latest_no_fallback(self):
        self.seed()
        self.capture(I,LATER,None)
        self.assertEqual(self.result(LATER)[I]["status"],"DERNIERE_CAPTURE_NON_RAPPROCHABLE")

    def test_failed_previous_no_fallback(self):
        self.capture(I,OLD,None)
        self.capture(I,NEW,[bar("2026-12-23")])
        self.assertEqual(self.result()[I]["comparison"],"CAPTURE_PRECEDENTE_NON_RAPPROCHABLE")

    def test_calendar_mismatch_not_compared(self):
        self.capture(I,OLD,[bar("2026-12-18"),bar("2026-12-22")])
        self.capture(I,NEW,[bar("2026-12-22"),bar("2026-12-23")])
        self.assertEqual(self.result()[I]["comparison"],"CALENDRIER_A_REVOIR")

    def test_mic_change_not_compared(self):
        self.capture(I,OLD,[bar("2026-12-22")])
        self.capture(I,NEW,[bar("2026-12-22"),bar("2026-12-23")],mic_code="XNAS")
        self.assertEqual(self.result()[I]["comparison"],"MIC_DIFFERENT")

    def test_no_common_is_not_stable(self):
        self.capture(I,OLD,[bar("2026-12-22")])
        self.capture(I,NEW,[bar("2026-12-23")])
        self.assertEqual(self.result()[I]["comparison"],"AUCUNE_SEANCE_COMMUNE")

    def test_time_gate_and_old_snapshot_calendar(self):
        self.seed()
        r=self.result(OLD)[I]
        self.assertEqual(r["comparison"],"CAPTURE_PRECEDENTE_ABSENTE")
        self.assertEqual(r["received"],99)
        r=self.result("2026-12-29T12:00:00Z")[I]
        self.assertEqual(r["calendar_at_capture"],"SCHEDULE_MATCH")
        self.assertEqual(r["calendar_today"],"SCHEDULE_MISMATCH")
        self.assertEqual(r["comparison"],"STABLE_SUR_SEANCES_COMMUNES")

    def test_capture_started_but_not_completed_as_of(self):
        self.capture(I,OLD,[bar("2026-12-22")])
        times=iter((NEW,"2026-12-24T12:05:00Z"))
        t=LocalTransport(quote(I,[bar("2026-12-23")]))
        self.store.capture("TWELVE",I,t,clock=lambda:next(times))
        self.assertEqual(self.result("2026-12-24T12:02:00Z")[I]["status"],
                         "DERNIERE_CAPTURE_NON_RAPPROCHABLE")

    def test_tamper_blocks_all(self):
        self.seed()
        with self.store.connect() as c:
            c.execute("DROP TRIGGER captures_no_update")
            c.execute("UPDATE captures SET body=?",(b"tamper",))
        self.assertEqual({r["status"] for r in self.result().values()},{"INTEGRITE_NON_ETABLIE"})

    def test_database_without_tables(self):
        p=self.path.parent/"wrong.sqlite"
        with sqlite3.connect(p) as c:
            c.execute("CREATE TABLE irrelevant(x)")
        self.assertEqual({r["status"] for r in audit_stock_histories(p,as_of=NEW)},{"INTEGRITE_NON_ETABLIE"})


if __name__=="__main__":
    unittest.main()
