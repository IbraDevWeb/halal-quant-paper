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
