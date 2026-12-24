import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from halal_quant.etf_events import DB, TARGETS, KINDS, archive
from halal_quant.etf_history import DB as HISTORY_DB, window
from halal_quant.etf_event_audit import audit_events, compare_dividends, diagnose_dividends, DECLARATIONS, ACCUMULATION, interactive
from tests.test_etf_events import NOW, TODAY, raw, seed_history, dividend, split

I = "IE00B27YCN58"
J = "IE00B296QM64"


def matching_rows(isin):
    return [dict(date=d,currency=c,value=0.1,unadjustedValue=float(v),
                 declarationDate=a,recordDate=r,paymentDate=p)
            for d,c,v,a,r,p in DECLARATIONS.get(isin,())]


class ETFEventAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root/DB
        self.history = self.root/HISTORY_DB

    def seed(self, overrides=None):
        seed_history(self.history)
        for i in TARGETS:
            for k in KINDS:
                rows = matching_rows(i) if k == "DIVIDENDS" else []
                rows = (overrides or {}).get((i,k),rows)
                if rows is not None:
                    archive(self.path,i,k,TODAY,raw(rows),NOW)

    def reports(self, as_of=NOW):
        return {(r["isin"],r["kind"]):r for r in audit_events(self.path,self.history,as_of=as_of)}

    def test_all_reference_matches_readonly_no_network_or_values(self):
        self.seed()
        before = (self.path.read_bytes(), self.history.read_bytes())
        with patch("urllib.request.urlopen",side_effect=AssertionError("network")), patch("urllib.request.build_opener",side_effect=AssertionError("network")):
            reports = self.reports()
            with redirect_stdout(io.StringIO()) as out, patch("halal_quant.etf_event_audit.audit_events", return_value=list(reports.values())):
                interactive(SimpleNamespace(path=self.root/"prospective.sqlite"))
        self.assertEqual(before,(self.path.read_bytes(),self.history.read_bytes()))
        self.assertEqual(len(reports),6)
        self.assertTrue(all(r["archive"]=="COHERENT" and not r["qualified"] for r in reports.values()))
        for i in (I,J):
            self.assertEqual(reports[i,"DIVIDENDS"]["comparison"],"ANNONCES_CONCORDANTES")
        self.assertEqual(reports[ACCUMULATION,"DIVIDENDS"]["comparison"],"COHERENT_POLITIQUE_CAPITALISATION_NON_EXHAUSTIF")
        self.assertTrue(all(reports[i,"SPLITS"]["comparison"]=="ABSENCE_NON_PROUVEE" for i in TARGETS))
        for value in ("0.3174","0.2709","2026-05-21","USD","unadjustedValue"):
            self.assertNotIn(value,out.getvalue())
            self.assertNotIn(value,str(reports))

    def test_missing_database_does_not_create(self):
        self.assertEqual({r["archive"] for r in self.reports().values()},{"ABSENT"})
        self.assertFalse(self.path.exists())
        self.assertFalse(self.history.exists())

    def test_dates_currency_amount_and_extra(self):
        start,end=window(TODAY)
        cases=[
            ([], "ANNONCE_NON_RETROUVEE"),
            (matching_rows(I)[:1],"ANNONCE_NON_RETROUVEE"),
            (matching_rows(I)+matching_rows(I)[:1],"RAPPROCHEMENT_AMBIGU"),
            ([{**r,"currency":"EUR"} for r in matching_rows(I)],"DEVISE_DIFFERENTE_A_VERIFIER"),
            ([{**r,"unadjustedValue":0.1} for r in matching_rows(I)],"MONTANT_NON_AJUSTE_DIFFERENT"),
            ([{**r,"paymentDate":None} for r in matching_rows(I)],"ANNONCES_CONCORDANTES_DATES_PARTIELLES"),
            ([{**r,"recordDate":"2026-05-19"} for r in matching_rows(I)],"DATE_COMPLEMENTAIRE_DIFFERENTE"),
            (matching_rows(I)+[dividend()],"AUTRES_EVENEMENTS_A_VERIFIER"),
        ]
        for rows,expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(compare_dividends(I,rows,start,end),expected)

    def test_rounding_is_hypothesis_not_qualification(self):
        rows = matching_rows(I)
        rows[0].update(unadjustedValue=0.32, value=0.3174)
        rows[1].update(unadjustedValue=0.316, paymentDate=None)
        self.seed({(I,"DIVIDENDS"):rows})
        r = self.reports()[I,"DIVIDENDS"]
        self.assertEqual(r["comparison"],"MONTANT_NON_AJUSTE_DIFFERENT")
        self.assertFalse(r["qualified"])
        self.assertEqual(r["diagnostic"],{
            "references":2,"dates_absentes":0,"dates_ambigues":0,
            "devises_differentes":0,"montants_exacts":0,"arrondis_compatibles":2,
            "autres_ecarts_montants":0,"ajuste_seul_exact":1,"champs_dates_exacts":5,
            "champs_dates_absents":1,"champs_dates_differents":0,"autres_dates_non_referencees":0
        })

    def test_diagnostic_does_not_infer_rounding_from_small_difference(self):
        rows = matching_rows(I)
        rows[0].update(unadjustedValue=0.3175, value=0.3174)
        rows[1].update(currency="EUR",unadjustedValue=0.3161,recordDate=None)
        d=diagnose_dividends(I,rows,*window(TODAY))
        self.assertEqual(d["arrondis_compatibles"],0)
        self.assertEqual(d["autres_ecarts_montants"],1)
        self.assertEqual(d["ajuste_seul_exact"],1)
        self.assertEqual(d["devises_differentes"],1)
        self.assertEqual(d["montants_exacts"],0)
        self.assertEqual(d["champs_dates_absents"],1)

    def test_detail_independent_missing_duplicate_and_date_mismatch(self):
        rows = matching_rows(I)
        d=diagnose_dividends(I,rows[:1]*2+[dividend()],*window(TODAY))
        self.assertEqual((d["dates_absentes"],d["dates_ambigues"],d["autres_dates_non_referencees"]),(1,1,1))
        self.assertEqual(d["montants_exacts"],0)
        rows[1].update(recordDate="2026-11-21",paymentDate=None)
        d=diagnose_dividends(I,rows,*window(TODAY))
        self.assertEqual((d["champs_dates_exacts"],d["champs_dates_absents"],d["champs_dates_differents"]),(4,1,1))
        self.assertEqual(d["montants_exacts"],2)

    def test_diagnostic_not_returned_for_invalid_or_non_reference(self):
        self.seed()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE event_snapshots SET body_sha256='wrong' WHERE isin=?",(I,))
        r=self.reports()
        self.assertNotIn("diagnostic",r[I,"DIVIDENDS"])
        self.assertNotIn("diagnostic",r[ACCUMULATION,"DIVIDENDS"])
        self.assertNotIn("diagnostic",r[J,"SPLITS"])
        self.assertEqual(r[J,"DIVIDENDS"]["diagnostic"]["montants_exacts"],2)

    def test_hsbc_distribution_and_split_require_review(self):
        self.seed({(ACCUMULATION,"DIVIDENDS"):[dividend()],(I,"SPLITS"):[split()]})
        r=self.reports()
        self.assertEqual(r[ACCUMULATION,"DIVIDENDS"]["comparison"],"POLITIQUE_CAPITALISATION_A_REVOIR")
        self.assertEqual(r[I,"SPLITS"]["comparison"],"EVENEMENTS_A_VERIFIER")

    def test_missing_or_damaged_records(self):
        self.seed({(I,"DIVIDENDS"):None})
        self.assertEqual(self.reports()[I,"DIVIDENDS"]["archive"],"ABSENT")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE event_snapshots SET body_sha256='wrong' WHERE isin=?",(J,))
        self.assertEqual(self.reports()[J,"SPLITS"]["archive"],"INVALIDE")

    def test_wrong_identity_future_capture_and_window(self):
        self.seed()
        for field,value in (("symbol","wrong"),("requested_from","2025-01-01"),("captured_at",(NOW+timedelta(days=1)).isoformat())):
            with self.subTest(field=field), closing(sqlite3.connect(self.path)) as conn:
                original=conn.execute(f"SELECT {field} FROM event_snapshots WHERE isin=? AND kind='DIVIDENDS'",(I,)).fetchone()[0]
                with conn:
                    conn.execute(f"UPDATE event_snapshots SET {field}=? WHERE isin=? AND kind='DIVIDENDS'",(value,I))
                self.assertEqual(self.reports()[I,"DIVIDENDS"]["archive"],"INVALIDE")
                with conn:
                    conn.execute(f"UPDATE event_snapshots SET {field}=? WHERE isin=? AND kind='DIVIDENDS'",(original,I))

    def test_latest_mismatched_and_later_audit(self):
        self.seed()
        self.assertEqual(self.reports(NOW+timedelta(days=3))[I,"DIVIDENDS"]["archive"],"COHERENT")
        day=TODAY+timedelta(days=1)
        archive(self.path,I,"DIVIDENDS",day,raw(matching_rows(I)),NOW+timedelta(days=1))
        self.assertEqual(self.reports(NOW+timedelta(days=1))[I,"DIVIDENDS"]["archive"],"HISTORIQUE_NON_RAPPROCHABLE")
        self.assertEqual(self.reports(NOW)[I,"DIVIDENDS"]["archive"],"INVALIDE")

    def test_missing_or_corrupted_history(self):
        self.seed()
        with closing(sqlite3.connect(self.history)) as conn,conn:
            conn.execute("UPDATE snapshots SET body_sha256='wrong' WHERE isin=?",(I,))
        self.assertEqual(self.reports()[I,"DIVIDENDS"]["archive"],"HISTORIQUE_NON_RAPPROCHABLE")

    def test_invalid_calendar_and_unknown_scope(self):
        self.seed({(I,"SPLITS"):[split(date="2026-06-07")]})
        self.assertEqual(self.reports()[I,"SPLITS"]["archive"],"DATES_A_REVOIR")
        with closing(sqlite3.connect(self.path)) as conn,conn:
            conn.execute("UPDATE event_snapshots SET kind='UNKNOWN' WHERE isin=? AND kind='SPLITS'",(I,))
        self.assertEqual({r["archive"] for r in self.reports().values()},{"PERIMETRE_INVALIDE"})

    def test_window_does_not_imply_coverage(self):
        from datetime import date
        self.assertEqual(compare_dividends(I,[],date(2025,1,1),date(2025,12,31)),"REFERENCE_NON_ETABLIE")


if __name__ == "__main__":
    unittest.main()
