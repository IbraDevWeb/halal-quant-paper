import unittest
from halal_quant.cloud_lab import run_lab
from halal_quant.supervision import CASES

class CloudLab(unittest.TestCase):
    def test_ephemeral_synthetic(self):
        r=run_lab()
        self.assertEqual(set(r["scenarios"]),set(CASES))
        self.assertTrue(all(x["mode"]=="FIXTURE" and len(x["result_sha256"])==64 for x in r["scenarios"].values()))
        self.assertEqual(r["profiles_per_scenario"],4)
        self.assertEqual(r["real_orders"],0)
        self.assertEqual(r["prospective_orders"],0)
        self.assertTrue(r["integrity_verified"])
