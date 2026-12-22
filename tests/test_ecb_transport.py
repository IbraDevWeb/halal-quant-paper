import tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import Mock
from halal_quant.prospective import (Transport, ProspectiveStore, target, ECB_URL, ECB_LEGACY_URL,
                                   DataError, network_code)
from tests.test_prospective import T, NEXT, clock, xml, portal_csv

class ECBTransport(unittest.TestCase):
    def test_exact_formats(self):
        for fmt,url,accept,body in (
            ("csv",ECB_URL,"application/vnd.ecb.data+csv;version=1.0.0",portal_csv()),
            ("xml",ECB_LEGACY_URL,"application/xml",xml())):
            t=Transport(ecb_format=fmt)
            response=Mock();response.geturl.return_value=url;response.read.return_value=body
            t.http=Mock();t.http.open.return_value.__enter__=Mock(return_value=response)
            t.http.open.return_value.__exit__=Mock(return_value=False)
            self.assertEqual(t.fetch("ECB","GLOBAL"),body)
            req=t.http.open.call_args.args[0]
            self.assertEqual(req.full_url,url)
            self.assertEqual(req.get_header("Accept"),accept)
            self.assertIsNone(req.get_header("Authorization"))
        with self.assertRaises(DataError):Transport(ecb_format="arbitrary")
    def test_single_attempt_even_if_switch_format(self):
        with tempfile.TemporaryDirectory() as td:
            store=ProspectiveStore(Path(td)/"test.sqlite")
            t=Transport(ecb_format="xml");t.fetch=Mock(return_value=xml())
            self.assertEqual(store.capture("ECB","GLOBAL",t,clock=clock())["status"],"SUCCESS")
            self.assertEqual(store.audit(T)["fx_endpoint"],"XML")
            self.assertEqual(store.audit(T)["fx_api_reference"]["purpose"],"REFERENCE_ONLY_NOT_EXECUTION")
            t=Transport(ecb_format="csv");t.fetch=Mock(return_value=portal_csv())
            self.assertEqual(store.capture("ECB","GLOBAL",t,clock=clock())["status"],"ALREADY_ATTEMPTED")
            t.fetch.assert_not_called()
            self.assertEqual(store.capture("ECB","GLOBAL",t,clock=clock(NEXT))["status"],"SUCCESS")
            self.assertEqual(store.audit(NEXT)["fx_endpoint"],"SDMX_CSV")
    def test_format_diagnostic(self):
        self.assertEqual(network_code(urllib.error.HTTPError(ECB_URL,406,"",{},None)),"HTTP_FORMAT_NOT_ACCEPTED")
