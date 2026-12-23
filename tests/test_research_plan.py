import unittest,tempfile
from pathlib import Path
from halal_quant.prospective import ProspectiveStore
from halal_quant.research_plan import next_steps

class Checklist(unittest.TestCase):
    def test_empty_audit_no_authorization(self):
        with tempfile.TemporaryDirectory() as td:
            a=ProspectiveStore(Path(td)/"test.sqlite").audit("2026-12-22T20:00:00Z")
            p=next_steps(a)
        self.assertEqual(len(p["tasks"]),6)
        self.assertIn("0/4",next(x["detail"] for x in p["tasks"] if x["id"]=="HISTORY"))
        etf=next(x for x in p["tasks"] if x["id"]=="ETF")
        self.assertEqual(etf["status"],"TO_VALIDATE")
        self.assertIn("3/3",etf["detail"])
        self.assertIn("Aucun ETF autorisé",etf["detail"])
        self.assertEqual(p["tasks"][-1]["status"],"BLOCKED")
        self.assertEqual(p["eligible_count"],0)
        self.assertEqual(p["real_orders"],0)
