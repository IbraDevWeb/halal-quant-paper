import tempfile,unittest,urllib.error,ssl,sys,types
from pathlib import Path
from unittest.mock import Mock,patch
from halal_quant.prospective import (Transport, ProspectiveStore, target, ECB_URL, ECB_LEGACY_URL,
                                   DataError, network_code, native_ecb_context, TransportFailure)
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

    def test_native_tls_is_opt_in_and_isolated_to_ecb(self):
        context=ssl.create_default_context()
        with patch("halal_quant.prospective.native_ecb_context",return_value=context) as native:
            self.assertIsNone(Transport().ecb_http)
            native.assert_not_called()
            t=Transport(ecb_format="xml",ecb_native_tls=True,key="fakeKey123",rights=True)
            native.assert_called_once_with()
        self.assertIsNot(t.ecb_http,t.http)
        self.assertEqual(context.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        t.ecb_http=Mock();t.http=Mock()
        for opener,url,body in ((t.ecb_http,ECB_LEGACY_URL,xml()),(t.http,target("TWELVE","XNAS:AAPL"),b"{}")):
            response=Mock();response.geturl.return_value=url;response.read.return_value=body
            opener.open.return_value.__enter__=Mock(return_value=response)
            opener.open.return_value.__exit__=Mock(return_value=False)
        self.assertEqual(t.fetch("ECB","GLOBAL"),xml())
        t.http.open.assert_not_called()
        self.assertIsNone(t.ecb_http.open.call_args.args[0].get_header("Authorization"))
        self.assertEqual(t.fetch("TWELVE","XNAS:AAPL"),b"{}")
        t.ecb_http.open.assert_called_once()
        self.assertEqual(t.http.open.call_args.args[0].get_header("Authorization"),"apikey fakeKey123")

    def test_native_context_requires_strict_validation(self):
        cx=ssl.create_default_context()
        factory=Mock(return_value=cx)
        with patch.dict(sys.modules,{"truststore":types.SimpleNamespace(SSLContext=factory)}):
            self.assertIs(native_ecb_context(),cx)
        factory.assert_called_once_with(ssl.PROTOCOL_TLS_CLIENT)
        self.assertEqual(cx.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(cx.check_hostname)
        with patch.dict(sys.modules,{"truststore":None}):
            with self.assertRaises(DataError):Transport(ecb_native_tls=True)

    def test_native_certificate_failure_does_not_retry_or_downgrade(self):
        with patch("halal_quant.prospective.native_ecb_context",return_value=ssl.create_default_context()):
            t=Transport(ecb_native_tls=True)
        t.ecb_http=Mock();t.http=Mock()
        t.ecb_http.open.side_effect=urllib.error.URLError(ssl.SSLCertVerificationError("synthetic"))
        with self.assertRaises(TransportFailure) as raised:t.fetch("ECB","GLOBAL")
        self.assertEqual(raised.exception.code,"TLS_CERTIFICATE_VERIFY_FAILED")
        t.ecb_http.open.assert_called_once();t.http.open.assert_not_called()

    def test_native_transport_does_not_reset_daily_attempt(self):
        with tempfile.TemporaryDirectory() as td:
            store=ProspectiveStore(Path(td)/"test.sqlite")
            t=Transport(ecb_format="xml")
            t.fetch=Mock(side_effect=TransportFailure("TLS_CERTIFICATE_VERIFY_FAILED"))
            self.assertEqual(store.capture("ECB","GLOBAL",t,clock=clock())["status"],"FAILED")
            with patch("halal_quant.prospective.native_ecb_context",return_value=ssl.create_default_context()):
                t=Transport(ecb_format="xml",ecb_native_tls=True)
            t.fetch=Mock(return_value=xml())
            self.assertEqual(store.capture("ECB","GLOBAL",t,clock=clock())["status"],"ALREADY_ATTEMPTED")
            t.fetch.assert_not_called()
