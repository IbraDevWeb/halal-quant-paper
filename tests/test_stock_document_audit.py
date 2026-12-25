"""Only synthetic local capture fixtures; reference dates from public catalogue."""
from contextlib import redirect_stdout
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from halal_quant.data import DataError
from halal_quant.prospective import PILOT, ProspectiveStore
from halal_quant import stock_document_audit as audit
from tests.test_stock_history_audit import recent, LocalTransport
from tests.test_prospective import bar, quote, clock

STAMP="2026-12-25T13:00:00Z"
OLD="2026-12-24T13:00:00Z"
MSFT="XNAS:MSFT"
NVDA="XNAS:NVDA"
AMD="XNAS:AMD"
AAPL="XNAS:AAPL"


def fact(i=MSFT,*,start="2026-01-01",end="2026-03-31",filed="2026-04-30",val=0.91,**kw):
    return {"start":start,"end":end,"filed":filed,"val":val,"form":"10-Q",
            "accn":PILOT[i]+"-26-123456",**kw}


def concept(rows,unit="USD/shares"):
    return {"units":{unit:rows}}


def body(i,gaap):
    return json.dumps({"cik":int(PILOT[i]),"facts":{"us-gaap":{
        "Assets":{"units":{"USD":[{"end":"2026-09-30","filed":"2026-11-01",
          "accn":PILOT[i]+"-26-123457","form":"10-Q","val":100000}]}},**gaap}}}).encode()


class DocumentAudit(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)/"prospective.sqlite"
        self.store=ProspectiveStore(self.path)

    def reports(self,stamp=STAMP):
        return {r["instrument"]:r for r in audit.audit_stock_documents(self.path,as_of=stamp)}

    def seed(self,i,gaap,stamp=OLD):
        return self.store.capture("SEC",i,LocalTransport(body(i,gaap)),clock=clock(stamp))

    def test_exact_decimal_and_separate_concepts(self):
        tag=audit.TAGS
        # Exact declaration and payment match different known events; no
        # inferred ex date or annual aggregation.
        gaap={tag["DECLARED"]:concept([fact(),fact(filed="2026-09-30")]),
              tag["CASH_PAID"]:concept([fact(val=0.92)])}
        self.seed(MSFT,gaap)
        r=self.reports()[MSFT]
        self.assertEqual(r["sec"],"CAPTURE_REVALIDEE")
        self.assertEqual(r["concepts"]["DECLARED"]["exact"],1)
        self.assertEqual(r["concepts"]["DECLARED"]["periods"],1)
        self.assertEqual(r["concepts"]["CASH_PAID"]["different"],1)
        self.assertFalse(r["qualified"])

    def test_never_infer_zero_or_declaration_from_press_date(self):
        tag=audit.TAGS
        self.seed(AMD,{tag["DECLARED"]:concept([fact(AMD,val=0)])})
        self.seed(NVDA,{tag["DECLARED"]:concept([fact(NVDA,val=0.01)]),
            tag["CASH_PAID"]:concept([fact(NVDA,start="2026-04-01",end="2026-06-30",filed="2026-08-31",val=0.26)])})
        r=self.reports()
        self.assertEqual(r[AMD]["concepts"]["DECLARED"]["zero_periods"],1)
        self.assertEqual(r[AMD]["concepts"]["DECLARED"]["no_reference"],1)
        self.assertEqual(r[AMD]["concepts"]["DECLARED"]["exact"],0)
        self.assertEqual(r[NVDA]["declared_dates"],0)
        self.assertEqual(r[NVDA]["concepts"]["DECLARED"]["no_reference"],1)
        # 0.01 + 0.25 two distinct scheduled payments in reference period.
        self.assertEqual(r[NVDA]["concepts"]["CASH_PAID"]["exact"],1)

    def test_noncomparable_units_and_missing_tags(self):
        self.seed(AAPL,{audit.TAGS["DECLARED"]:concept([fact()],unit="USD")})
        r=self.reports()[AAPL]["concepts"]
        self.assertEqual(r["DECLARED"]["status"],"UNITE_NON_DISPONIBLE")
        self.assertEqual(r["CASH_PAID"]["status"],"CONCEPT_ABSENT")
        self.assertEqual(r["DECLARED"]["exact"],0)

    def test_conflicting_period_ignored_not_latest_wins(self):
        self.seed(MSFT,{audit.TAGS["DECLARED"]:concept([fact(),fact(val=0.92,filed="2026-10-01")])})
        r=self.reports()[MSFT]["concepts"]["DECLARED"]
        self.assertEqual((r["periods"],r["conflicting"],r["exact"]),(1,1,0))

    def test_overlapping_periods_not_double_counted(self):
        self.seed(MSFT,{audit.TAGS["DECLARED"]:concept([fact(),
            fact(start="2026-02-01",end="2026-04-30",filed="2026-05-01")])})
        r=self.reports()[MSFT]["concepts"]["DECLARED"]
        self.assertEqual((r["periods"],r["overlapping"],r["exact"]),(2,2,0))

    def test_partial_annual_future_and_wrong_forms_not_compared(self):
        rows=[fact(start="2025-12-31"),fact(end="2026-06-30",filed="2026-07-30"),
              fact(filed="2026-12-26"),fact(form="8-K"),
              fact(start="2026-09-01",end="2026-12-01",filed="2026-12-12"),
              fact(start="2026-03-10",end="2026-03-10",filed="2026-04-01")]
        self.seed(MSFT,{audit.TAGS["DECLARED"]:concept(rows)})
        c=self.reports()[MSFT]["concepts"]["DECLARED"]
        self.assertEqual(c["periods"],0)
        self.assertEqual(c["exact"],0)

    def test_invalid_facts_explicit_and_no_empty_group(self):
        for v in (True,"0.91",-1,None):
            with self.subTest(v=v):
                c=audit.compare_concept({audit.TAGS["DECLARED"]:concept([fact(val=v)])},
                                        MSFT,"DECLARED",STAMP)
                self.assertEqual((c["invalid_rows"],c["periods"],c["exact"]),(1,0,0))
        c=audit.compare_concept({audit.TAGS["DECLARED"]:concept([fact(accn="not-valid")])},MSFT,"DECLARED",STAMP)
        self.assertEqual(c["invalid_rows"],1)

    def test_json_decimals_exact_and_duplicate_key_rejected(self):
        self.assertEqual(audit.exact_json(b'{"x":0.27000000000001}')["x"],Decimal("0.27000000000001"))
        with self.assertRaises(DataError):
            audit.exact_json(b'{"x":1,"x":2}')
        with self.assertRaises(DataError):
            audit.exact_json(b'{"x":NaN}')

    def test_price_dates_only_and_readonly_no_network(self):
        dates=recent("2026-12-23",270)
        for i in PILOT:
            self.seed(i,{})
            self.store.capture("TWELVE",i,LocalTransport(quote(i,[bar(d) for d in dates]),270),clock=clock(OLD))
        before=self.path.read_bytes()
        with patch("urllib.request.urlopen",side_effect=AssertionError("network")),patch("urllib.request.build_opener",side_effect=AssertionError("network")):
            r=self.reports()
            with patch.object(audit,"audit_stock_documents",return_value=list(r.values())),redirect_stdout(io.StringIO()) as out:
                audit.interactive(self.store)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(r[MSFT]["ex_dates"],5)
        self.assertEqual(r[MSFT]["ex_in_window"],r[MSFT]["ex_present"])
        self.assertEqual(r[MSFT]["ex_absent"],0)
        self.assertIsNone(r[AAPL]["ex_present"])
        self.assertIsNone(r[NVDA]["ex_present"])
        report=out.getvalue()
        self.assertIn("Captures SEC revalidées : 4 / 4",report)
        for secret in ("2026-12-23","0.91","100000","0.25","123456"):
            self.assertNotIn(secret,report)
        self.assertIn("aucune qualification",report)

    def test_recent_failed_attempt_never_falls_back(self):
        self.seed(MSFT,{audit.TAGS["DECLARED"]:concept([fact()])})
        self.store.capture("SEC",MSFT,LocalTransport(None),clock=clock(STAMP))
        r=self.reports()[MSFT]
        self.assertEqual(r["sec"],"DERNIERE_CAPTURE_NON_RAPPROCHABLE")
        self.assertEqual(r["concepts"]["DECLARED"]["exact"],0)

    def test_future_catalogue_or_absent_and_tamper(self):
        self.assertEqual(self.reports(OLD)[MSFT]["sec"],"CATALOGUE_NON_ENCORE_OBSERVE")
        self.assertIsNone(self.reports(OLD)[MSFT]["announcements"])
        self.seed(MSFT,{})
        with self.store.connect() as c:
            c.execute("DROP TRIGGER captures_no_update")
            c.execute("UPDATE captures SET body=?",(b"tamper",))
        self.assertEqual(self.reports()[MSFT]["sec"],"INTEGRITE_NON_ETABLIE")
        self.assertTrue(all(r["sec"]=="BASE_ABSENTE" for r in audit.audit_stock_documents(self.path.parent/"missing",as_of=STAMP)))


if __name__=="__main__":
    unittest.main()
