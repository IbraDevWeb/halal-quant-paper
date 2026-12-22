import copy, json, sqlite3, tempfile, unittest
from pathlib import Path
from halal_quant.data import (connect,add_instrument,add_observation,import_bundle,review,summary,DataError,
    strict_json,source_url,isin_valid,now,iso_time)
from halal_quant.providers import (collect_sec,parse_companyfacts,parse_alpha_daily,import_daily,SECTransport)
STAMP="2026-12-21T16:00:00Z"
F="FICT:SEC";C="0000000001"
def fixture():
    return dict(id=F,kind="FIXTURE",name="Fictif SEC",code="FICT",venue="FICT",currency="USD",
        cik=C,identity_source="FIXTURE",identity_url="https://fixture.invalid/identity")
def raw_company():
    p={"cik":1,"entityName":"Fictif","facts":{"us-gaap":{
      "Assets":{"units":{"USD":[{"end":"2026-09-30","val":100000,"accn":"0000000001-26-000001","fy":2026,"fp":"Q3","form":"10-Q","filed":"2026-11-01"},
      {"end":"2026-12-31","val":200000,"accn":"0000000001-27-000001","form":"10-Q","filed":"2027-01-03"}]}},
      "Revenues":{"units":{"USD":[{"start":"2026-07-01","end":"2026-09-30","val":20000,"accn":"0000000001-26-000001","form":"10-Q","filed":"2026-11-01"}]}},
      "Other":{"units":{"USD":[{"end":"2026-09-30","val":34,"accn":"0000000001-26-000001","form":"10-Q","filed":"2026-11-01"}]}}
    }}}
    return json.dumps(p).encode()
def price_body(day="2026-12-18"):
    return json.dumps({"Meta Data":{"2. Symbol":"FICT"},"Time Series (Daily)":{day:{"1. open":"10","2. high":"11","3. low":"9","4. close":"10.5","5. volume":"500"}}}).encode()
def seed():
    p=Path("examples/phase3_public_evidence.json")
    if not p.is_file():raise unittest.SkipTest("Dossier documentaire local non publié")
    return strict_json(p.read_bytes())
class TestData(unittest.TestCase):
    def setUp(self):
        self.c=connect(":memory:")
    def tearDown(self):
        self.c.close()
    def load(self):
        return import_bundle(self.c,seed(),captured_at=STAMP)
    def test_seed_schema(self):
        r=self.load();self.assertEqual(r["new_observations"],16)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM instruments").fetchone()[0],7)
        self.assertEqual(self.c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
    def test_seed_reimport_idempotent(self):
        self.load();self.assertEqual(import_bundle(self.c,seed(),captured_at=STAMP)["new_observations"],0)
    def test_historical_no_future_leak(self):
        self.load();r=review(self.c,"XNAS:AAPL","2026-12-20T23:59:59Z")
        self.assertEqual(r["status"],"INSUFFICIENT_EVIDENCE")
    def test_two_sources_documented_candidate(self):
        self.load();r=review(self.c,"XNAS:AAPL",STAMP)
        self.assertEqual(r["status"],"CANDIDATE_CROSSCHECKED")
        self.assertFalse(r["purchase_simulated"]);self.assertFalse(r["purchase_real"])
    def test_doubtful(self):
        self.load();self.assertEqual(review(self.c,"XNAS:MSFT",STAMP)["status"],"EXTERNAL_DOUBTFUL_REVIEW")
    def test_stale(self):
        self.load();self.assertEqual(review(self.c,"XNAS:NVDA",STAMP)["status"],"INSUFFICIENT_EVIDENCE")
    def test_stale_capture_blocks(self):
        self.load();self.assertEqual(review(self.c,"XNAS:AAPL","2026-12-31T16:00:00Z")["status"],"INSUFFICIENT_EVIDENCE")
    def test_conflict(self):
        self.load();self.assertEqual(review(self.c,"XNAS:AMD",STAMP)["status"],"REVIEW_CONFLICT")
    def test_fund_lending_flag(self):
        self.load()
        for i in ("ISIN:IE00B27YCN58","ISIN:IE00B296QM64"):
            r=review(self.c,i,STAMP);self.assertEqual(r["status"],"ETF_RESTRICTION_REVIEW")
            self.assertEqual(r["certificate_copy_count"],0);self.assertFalse(r["purchase_real"])
    def test_fund_document_not_certificate(self):
        self.load();r=review(self.c,"ISIN:IE000X9FTI22",STAMP)
        self.assertEqual(r["status"],"ETF_PANEL_REPORT_REVIEW");self.assertEqual(r["certificate_copy_count"],0);self.assertEqual(r["signed_panel_report_count"],1)
    def test_wrong_ticker(self):
        self.load();o=copy.deepcopy(seed()["observations"][0]);o["payload"]["ticker"]="MSFT"
        with self.assertRaises(DataError): add_observation(self.c,o,captured_at=STAMP)
    def test_nonofficial_domain(self):
        with self.assertRaises(DataError): source_url("SEC","https://www.sec.gov.evil.test/file")
    def test_userinfo_block(self):
        with self.assertRaises(DataError): source_url("SEC","https://x@www.sec.gov/file")
    def test_http_block(self):
        with self.assertRaises(DataError): source_url("SEC","http://www.sec.gov/file")
    def test_invalid_isin(self):
        self.assertFalse(isin_valid("IE00B27YCN59"));self.assertTrue(isin_valid("IE00B27YCN58"))
    def test_bad_instrument(self):
        i=copy.deepcopy(seed()["instruments"][0]);i["id"]="XNAS:MSFT"
        with self.assertRaises(DataError): add_instrument(self.c,i)
    def test_identity_conflict(self):
        self.load();i=copy.deepcopy(seed()["instruments"][0]);i["name"]="Different"
        with self.assertRaises(DataError): add_instrument(self.c,i)
    def test_wrong_mode(self):
        self.load();o=copy.deepcopy(seed()["observations"][0]);o["mode"]="FIXTURE"
        with self.assertRaises(DataError): add_observation(self.c,o,captured_at=STAMP)
    def test_wrong_method(self):
        self.load();o=copy.deepcopy(seed()["observations"][0]);o["payload"]["methodology"]="MSCI"
        with self.assertRaises(DataError): add_observation(self.c,o,captured_at=STAMP)
    def test_future_reported(self):
        self.load();o=copy.deepcopy(seed()["observations"][0]);o["reported_on"]="2026-12-22"
        with self.assertRaises(DataError): add_observation(self.c,o,captured_at=STAMP)
    def test_fund_falsely_claim_certificate(self):
        self.load();o=copy.deepcopy(next(o for o in seed()["observations"] if o["kind"]=="FUND_DOCUMENT"))
        o["payload"]["certificate_copy"]=True
        with self.assertRaises(DataError): add_observation(self.c,o,captured_at=STAMP)
    def test_observation_append_only(self):
        self.load()
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute("DELETE FROM observations")
    def test_price_facts_append_only(self):
        self.c.execute("SELECT * FROM prices")
        self.assertGreater(self.c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger'").fetchone()[0],0)
    def test_negative_update_conservative(self):
        self.load();o=copy.deepcopy(seed()["observations"][0]);o["payload"]["status"]="NON_COMPLIANT";o["payload"]["note"]="Test synthetic update"
        add_observation(self.c,o,captured_at="2026-12-21T16:01:00Z")
        self.assertEqual(review(self.c,"XNAS:AAPL","2026-12-21T16:01:00Z")["status"],"REVIEW_CONFLICT")
    def test_fixture_source_not_research(self):
        add_instrument(self.c,fixture())
        with self.assertRaises(DataError): import_daily(self.c,F,price_body(),source_url_value="https://www.alphavantage.co/documentation/",currency="USD",mode="RESEARCH",rights_confirmed=True,captured_at=STAMP)
    def test_unknown_source(self):
        with self.assertRaises(DataError):source_url("UNTRUSTED","https://www.sec.gov/")
    def test_collect_fixture(self):
        add_instrument(self.c,fixture())
        r=collect_sec(self.c,F,None,mode="FIXTURE",fixture_body=raw_company(),clock=lambda:STAMP)
        self.assertEqual(r["status"],"SUCCESS");self.assertEqual(r["new_facts"],2);self.assertEqual(r["skipped"],1)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM facts").fetchone()[0],2)
        self.assertEqual(review(self.c,F,STAMP)["status"],"FIXTURE_ONLY")
    def test_collect_cache(self):
        add_instrument(self.c,fixture());collect_sec(self.c,F,None,mode="FIXTURE",fixture_body=raw_company(),clock=lambda:STAMP)
        r=collect_sec(self.c,F,None,mode="FIXTURE",fixture_body=raw_company(),clock=lambda:STAMP)
        self.assertEqual(r["status"],"CACHE");self.assertEqual(self.c.execute("SELECT COUNT(*) FROM facts").fetchone()[0],2)
    def test_wrong_cik_response(self):
        with self.assertRaises(DataError): parse_companyfacts(raw_company(),"0000000002",STAMP)
    def test_corrupt_json_failed_record(self):
        add_instrument(self.c,fixture());r=collect_sec(self.c,F,None,mode="FIXTURE",fixture_body=b"bad",clock=lambda:STAMP)
        self.assertEqual(r["status"],"FAILED");self.assertEqual(self.c.execute("SELECT count(*) FROM facts").fetchone()[0],0)
    def test_cannot_inject_fake_real_transport(self):
        self.load()
        with self.assertRaises(DataError): collect_sec(self.c,"XNAS:AAPL",lambda u: raw_company(),mode="RESEARCH",clock=lambda:STAMP)
    def test_user_agent_contact_required(self):
        with self.assertRaises(DataError): SECTransport("anonymous")
    def test_endpoint_limited_before_network(self):
        t=SECTransport("QA contact qa@example.invalid")
        with self.assertRaises(DataError): t("https://example.invalid/")
    def test_date_bad_prices(self):
        with self.assertRaises(DataError):parse_alpha_daily(price_body("2026-12-21"),"FICT",STAMP)
    def test_ohlc_rejected(self):
        b=price_body().replace(b'"2. high": "11"',b'"2. high": "8"')
        with self.assertRaises(DataError):parse_alpha_daily(b,"FICT",STAMP)
    def test_provider_quota_message(self):
        with self.assertRaises(DataError):parse_alpha_daily(b'{"Note":"limit"}',"FICT",STAMP)
    def test_wrong_price_symbol(self):
        with self.assertRaises(DataError):parse_alpha_daily(price_body(),"OTHER",STAMP)
    def test_daily_import(self):
        add_instrument(self.c,fixture())
        r=import_daily(self.c,F,price_body(),source_url_value="https://fixture.invalid/prices",currency="USD",mode="FIXTURE",captured_at=STAMP)
        self.assertEqual(r["rows"],1);self.assertEqual(self.c.execute("SELECT count(*) FROM prices").fetchone()[0],1)
        import_daily(self.c,F,price_body(),source_url_value="https://fixture.invalid/prices",currency="USD",mode="FIXTURE",captured_at=STAMP)
        self.assertEqual(self.c.execute("SELECT count(*) FROM prices").fetchone()[0],1)
    def test_daily_nonconfirmed_rights(self):
        self.load()
        with self.assertRaises(DataError):import_daily(self.c,"XNAS:AAPL",price_body(),source_url_value="https://www.alphavantage.co/documentation/",currency="USD",mode="RESEARCH",captured_at=STAMP)
    def test_duplicate_json(self):
        with self.assertRaises(DataError):strict_json('{"a":1,"a":2}')
    def test_full_report_no_authorization(self):
        self.load();r=summary(self.c,STAMP)
        self.assertFalse(r["purchase_simulated"]);self.assertFalse(r["purchase_real"])
        self.assertEqual(len(r["instruments"]),7)
if __name__=="__main__":unittest.main()
