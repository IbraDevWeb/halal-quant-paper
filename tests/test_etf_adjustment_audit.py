import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from halal_quant.etf_adjustment_audit import audit_adjustments, compare_factors, interactive
from halal_quant.etf_history import DB as HISTORY_DB, TARGETS, archive as archive_history, window
from halal_quant.etf_history_audit import expected_dates
from halal_quant.etf_events import DB as EVENT_DB, KINDS, archive
from tests.test_etf_events import TODAY, NOW, raw, dividend, split, seed_history

I,J,K = TARGETS
D1,D2,D3 = "2026-06-02","2026-06-03","2026-06-04"


def bar(d,close=100,adjusted=100):
    return {"date":d,"open":close,"high":close,"low":close,"close":close,
            "adjusted_close":adjusted,"volume":100}


class FactorAudit(unittest.TestCase):
    def test_isolated_distribution_uses_non_adjusted_value_and_prev_close(self):
        bars=[bar(D1,100,98),bar(D2,103,103),bar(D3,105,105)]
        r=compare_factors(bars,[dividend(date=D2,currency="USD",unadjustedValue=2,value=5)],[],"USD")
        self.assertEqual((r["div_match"],r["div_mismatch"],r["quiet"]),(1,0,1))
        r=compare_factors(bars,[dividend(date=D2,currency="USD",unadjustedValue=3,value=2)],[],"USD")
        self.assertEqual((r["div_match"],r["div_mismatch"]),(0,1))

    def test_forward_and_reverse_split(self):
        for ratio,prev_a in (("4/1",25),("1/4",400)):
            r=compare_factors([bar(D1,100,prev_a),bar(D2)],[],[split(date=D2,split=ratio)],"USD")
            self.assertEqual((r["split_match"],r["split_mismatch"]),(1,0))

    def test_no_events_and_small_movement(self):
        r=compare_factors([bar(D1,100,99.995),bar(D2),bar(D3,100,102)],[],[],"USD")
        self.assertEqual((r["transitions"],r["quiet"],r["unexplained"]),(2,1,1))

    def test_small_event_not_counted_as_match(self):
        r=compare_factors([bar(D1,100,99.995),bar(D2)], [dividend(date=D2,unadjustedValue=0.005)],[],"USD")
        self.assertEqual((r["div_small"],r["div_match"]),(1,0))

    def test_different_currency_impossible_and_multiplicity(self):
        bars=[bar(D1,100,99),bar(D2)]
        r=compare_factors(bars,[dividend(date=D2,currency="USD",unadjustedValue=1)],[],"EUR")
        self.assertEqual((r["div_currency"],r["div_match"]),(1,0))
        r=compare_factors(bars,[dividend(date=D2,unadjustedValue=100)],[],"USD")
        self.assertEqual(r["div_invalid"],1)
        r=compare_factors(bars,[dividend(date=D2),dividend(date=D2)],[],"USD")
        self.assertEqual(r["complex_events"],1)
        r=compare_factors(bars,[dividend(date=D2)],[split(date=D2)],"USD")
        self.assertEqual(r["complex_events"],1)

    def test_first_session_no_prev_close(self):
        r=compare_factors([bar(D1),bar(D2)],[dividend(date=D1)],[],"USD")
        self.assertEqual((r["first_session_event"],r["transitions"],r["quiet"]),(1,1,1))


class ArchiveAudit(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.hp=self.root/HISTORY_DB
        self.ep=self.root/EVENT_DB

    def seed(self):
        for i,(_,venue,currency) in TARGETS.items():
            ds=sorted(expected_dates(venue,*window(TODAY)))
            bars=[bar(d,100,99 if d<D2 and i!=K else 100) for d in ds]
            archive_history(self.hp,i,raw(bars),TODAY,NOW)
            rows=[] if i==K else [dividend(date=D2,currency="USD",unadjustedValue=1)]
            for k in KINDS:
                archive(self.ep,i,k,TODAY,raw(rows if k=="DIVIDENDS" else []),NOW)

    def reports(self,as_of=NOW):
        return {r["isin"]:r for r in audit_adjustments(self.hp,self.ep,as_of=as_of)}

    def test_missing_no_creation(self):
        self.assertEqual({r["status"] for r in self.reports().values()},{"BASE_ABSENTE"})
        self.assertFalse(self.hp.exists())
        self.assertFalse(self.ep.exists())

    def test_full_archive_no_mutation_no_network(self):
        self.seed()
        before=(self.hp.read_bytes(),self.ep.read_bytes())
        with patch("urllib.request.urlopen",side_effect=AssertionError("network")),patch("urllib.request.build_opener",side_effect=AssertionError("network")):
            r=self.reports()
            with patch("halal_quant.etf_adjustment_audit.audit_adjustments",return_value=list(r.values())),redirect_stdout(io.StringIO()) as out:
                interactive(SimpleNamespace(path=self.root/"prospective.sqlite"))
        self.assertEqual(before,(self.hp.read_bytes(),self.ep.read_bytes()))
        self.assertTrue(all(x["status"]=="DIAGNOSTIC_EFFECTUE" and not x["qualified"] for x in r.values()))
        self.assertEqual(r[I]["counts"]["div_currency"],1)
        self.assertEqual(r[J]["counts"]["div_match"],1)
        self.assertEqual(r[K]["counts"]["unexplained"],0)
        self.assertEqual(r[K]["counts"]["quiet"],254)
        for v in ("2026-06-03","adjusted_close","unadjustedValue","99.0"):
            self.assertNotIn(v,out.getvalue())
            self.assertNotIn(v,str(r))

    def test_corrupted_history_and_events_fail(self):
        self.seed()
        with closing(sqlite3.connect(self.hp)) as c,c:
            c.execute("UPDATE snapshots SET body_sha256='wrong' WHERE isin=?",(I,))
        with closing(sqlite3.connect(self.ep)) as c,c:
            c.execute("UPDATE event_snapshots SET body_sha256='wrong' WHERE isin=? AND kind='SPLITS'",(J,))
        r=self.reports()
        self.assertEqual(r[I]["status"],"HISTORIQUE_NON_RAPPROCHABLE")
        self.assertEqual(r[J]["status"],"EVENEMENTS_NON_RAPPROCHABLES")
        self.assertNotIn("counts",r[J])
        self.assertEqual(r[K]["status"],"DIAGNOSTIC_EFFECTUE")

    def test_latest_mismatch_no_fallback(self):
        self.seed()
        later=TODAY+timedelta(days=1)
        archive(self.ep,I,"DIVIDENDS",later,raw([]),NOW+timedelta(days=1))
        r=self.reports(NOW+timedelta(days=1))
        self.assertEqual(r[I]["status"],"EVENEMENTS_NON_RAPPROCHABLES")

    def test_old_snapshot_can_be_examined_but_not_qualified(self):
        self.seed()
        r=self.reports(NOW+timedelta(days=3))
        self.assertTrue(all(x["status"]=="DIAGNOSTIC_EFFECTUE" and not x["qualified"] for x in r.values()))

    def test_unexpected_scope(self):
        self.seed()
        with closing(sqlite3.connect(self.ep)) as c,c:
            c.execute("UPDATE event_snapshots SET kind='OTHER' WHERE isin=? AND kind='SPLITS'",(I,))
        self.assertEqual({r["status"] for r in self.reports().values()},{"PERIMETRE_INVALIDE"})

    def test_not_utc_rejected(self):
        with self.assertRaises(ValueError):
            self.reports(NOW.replace(tzinfo=None))


if __name__=="__main__":
    unittest.main()
