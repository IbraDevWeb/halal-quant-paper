import unittest
from halal_quant.etf_catalog import catalog
from halal_quant.prospective import ETFS

class ETFInventory(unittest.TestCase):
    def test_exact_pilot_scope(self):
        items=catalog()["funds"]
        self.assertEqual({f["instrument_id"] for f in items},set(ETFS))
        self.assertEqual(len(items),3)
        self.assertTrue(all(not f["eligible"] and f["certificate"]=="NOT_VALIDATED" for f in items))
        self.assertTrue(all(f["source"].startswith("https://") and f["document"].startswith("https://") for f in items))
    def test_listed_currency_is_distinct(self):
        items=catalog()["funds"]
        self.assertEqual([(f["ticker"],f["mic"],f["listing_currency"],f["fund_currency"]) for f in items],
                         [("IUSD","XETR","EUR","USD"),("ISDU","XLON","USD","USD"),("HIWS","XPAR","EUR","USD")])
    def test_returns_copy(self):
        catalog()["funds"][0]["ticker"]="BAD"
        self.assertEqual(catalog()["funds"][0]["ticker"],"IUSD")

    def test_signed_opinions_are_only_documentary_evidence(self):
        result=catalog()
        self.assertEqual(result["mode"],"PUBLIC_DOCUMENTARY_REVIEW_ONLY")
        self.assertEqual(result["consulted_on"],"2026-12-23")
        self.assertTrue(result["dossier"].endswith("DOSSIER_QUALIFICATION_ETF.md"))
        items=result["funds"]
        self.assertTrue(all(f["documentary_status"]=="SIGNED_OPINION_LOCATED" for f in items))
        self.assertEqual(len({f["evidence"]["opinion_id"] for f in items}),2)
        self.assertEqual([f["evidence"]["opinion_date"] for f in items],
                         ["2026-01-13","2026-01-13","2026-04-22"])
        for f in items:
            e=f["evidence"]
            self.assertLessEqual(e["period_end"],e["opinion_date"])
            self.assertLessEqual(e["opinion_date"],result["consulted_on"])
            self.assertTrue(e["opinion_url"].startswith("https://"))
            self.assertTrue(e["policy_url"].startswith("https://"))
            self.assertIn("non vérifiés",e["purification"])
            self.assertIn(e["aaoifi"],("EQUIVALENCE_NOT_ESTABLISHED","DECLARED_BY_COMMITTEE_SCOPE_TO_VERIFY"))
            self.assertFalse(f["eligible"])
            self.assertEqual(f["certificate"],"NOT_VALIDATED")
        self.assertIn("financement temporaire",items[2]["evidence"]["practice"])
        items[2]["evidence"]["opinion_date"]="2070-01-01"
        self.assertEqual(catalog()["funds"][2]["evidence"]["opinion_date"],"2026-04-22")
