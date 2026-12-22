"""Public Pages bundle has no private source records, credentials or market orders."""
import json,re,unittest
from pathlib import Path
from dashboard.build import render
from halal_quant.supervision import reference_bundle,ROOT

class PublicSite(unittest.TestCase):
    def test_public_bundle_closed(self):
        p=reference_bundle(public_only=True)
        self.assertEqual(p["annual"]["funds"],[])
        self.assertFalse(p["modes"]["real_execution"])
        self.assertEqual(p["prospective"]["eligible_count"],0)
        self.assertEqual(p["prospective"]["attempts"],[])
        self.assertTrue(all(x["manual_status"]=="UNKNOWN" and x["raw_price_rows"]==0 for x in p["prospective"]["assets"]))
        self.assertTrue(all(x["documentary_observations"]==0 and x["v0_3_current_status"]=="INSUFFICIENT_EVIDENCE" for x in p["readiness"]["instruments"]))
        self.assertTrue(all(x["mode"]=="FIXTURE" for x in p["cases"].values()))
    def test_static_public_artifact(self):
        page=(ROOT/"docs/index.html").read_text(encoding="utf-8")
        self.assertEqual(page,render(public_only=True))
        self.assertIn('content="STATIC_PREVIEW"',page)
        self.assertIn('Vue publique en lecture seule',page)
        self.assertEqual(json.loads(re.search(r'<script id="hq-data" type="application/json">(.*?)</script>',page,re.S).group(1)),reference_bundle(public_only=True))

