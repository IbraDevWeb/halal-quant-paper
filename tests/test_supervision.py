"""Phase 7 persistence, failure recovery, integrity and loopback API tests."""
import json, tempfile, sqlite3, subprocess, sys, unittest, threading, http.client, re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
from halal_quant.supervision import Store,ROOT,EX,CASES,load,identity,checked_result,reference_bundle,gate
from halal_quant.dashboard_server import LocalServer
from halal_quant.data import DataError
def fixture_runner(case):
    return lambda *_:load(EX/f"phase5_{case}_results.json")
class Persistence(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/"db.sqlite";self.s=Store(self.path)
    def tearDown(self):self.temp.cleanup()
    def test_initial_state(self):
        r=self.s.status();self.assertEqual(r["runs"],[]);self.assertEqual(r["events"][0]["action"],"INITIALIZED");self.assertFalse(r["paused"]);self.assertTrue(r["integrity_verified"])
    def test_gate_never_enables(self):
        r=gate();self.assertFalse(r["real_execution"] or r["broker_connected"] or r["continuous_monitoring"]);self.assertEqual(r["real_capital_eur"],0);self.assertEqual(r["prospective_paper_trading"],"BLOCKED_NOT_QUALIFIED")
    def test_run_persists(self):
        r=self.s.run("base",fixture_runner("base"))
        self.assertFalse(r["reused"]);self.assertEqual(Store(self.path).status()["runs"][0]["id"],r["id"])
    def test_repeat_after_restart(self):
        a=self.s.run("base",fixture_runner("base"))
        def fail(*args):raise AssertionError("rerun")
        b=Store(self.path).run("base",fail);self.assertTrue(b["reused"]);self.assertEqual(a["id"],b["id"]);self.assertEqual(len(self.s.status()["runs"]),1)
    def test_three_distinct_identities(self):self.assertEqual(len({identity(k)[0] for k in CASES}),3)
    def test_pause_persists(self):
        self.s.set_pause(True);self.assertTrue(Store(self.path).status()["paused"])
        with self.assertRaises(DataError):Store(self.path).run("base",fixture_runner("base"))
    def test_resume_persists(self):
        self.s.set_pause(True);self.s.set_pause(False);self.assertFalse(Store(self.path).status()["paused"])
        self.assertFalse(self.s.run("base",fixture_runner("base"))["reused"])
    def test_no_duplicate_pause(self):
        self.s.set_pause(True);self.s.set_pause(True);self.assertEqual([x["action"] for x in self.s.status()["events"]].count("PAUSE"),1)
    def test_pause_type(self):
        with self.assertRaises(DataError):self.s.set_pause(1)
    def test_unknown_scenario(self):
        with self.assertRaises(DataError):self.s.run("real",fixture_runner("base"))
    def test_reject_real_result(self):
        r=load(EX/"phase5_base_results.json");r["purchase_real"]=True
        with self.assertRaises(DataError):self.s.run("base",lambda *_:r)
        self.assertEqual(self.s.status()["runs"],[])
    def test_reject_modified_result(self):
        r=load(EX/"phase5_base_results.json");r["portfolios"]["P"]["end_nav_eur"]="9000.00"
        with self.assertRaises(DataError):self.s.run("base",lambda *_:r)
    def test_reject_wrong_scenario_result(self):
        with self.assertRaises(DataError):self.s.run("base",fixture_runner("stress"))
    def test_no_ledger_mutation(self):
        self.s.run("base",fixture_runner("base"))
        with sqlite3.connect(self.path) as c:
            with self.assertRaises(sqlite3.IntegrityError):c.execute("UPDATE runs SET result_sha256='bad'")
            with self.assertRaises(sqlite3.IntegrityError):c.execute("DELETE FROM runs")
    def test_no_event_mutation(self):
        with sqlite3.connect(self.path) as c:
            with self.assertRaises(sqlite3.IntegrityError):c.execute("DELETE FROM events")
            with self.assertRaises(sqlite3.IntegrityError):c.execute("UPDATE events SET details='{}'")
    def test_detect_tamper(self):
        with sqlite3.connect(self.path) as c:c.execute("DROP TRIGGER events_no_update");c.execute("UPDATE events SET details='{}'")
        with self.assertRaises(DataError):self.s.status()
    def test_detect_pause_tamper(self):
        with sqlite3.connect(self.path) as c:c.execute("UPDATE metadata SET v='1' WHERE k='paused'")
        with self.assertRaises(DataError):self.s.status()
    def test_detect_result_tamper(self):
        self.s.run("base",fixture_runner("base"))
        with sqlite3.connect(self.path) as c:c.execute("DROP TRIGGER runs_no_update");c.execute("UPDATE runs SET result_sha256='bad'")
        with self.assertRaises(DataError):self.s.status()
    def test_concurrent_idempotence(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            rr=list(pool.map(lambda _:Store(self.path).run("base",fixture_runner("base")),range(2)))
        self.assertEqual(sorted(x["reused"] for x in rr),[False,True]);self.assertEqual(len(self.s.status()["runs"]),1)
    def test_exception_rolls_back(self):
        def fail(*a):raise RuntimeError("interruption")
        with self.assertRaises(RuntimeError):self.s.run("base",fail)
        self.assertEqual(Store(self.path).status()["runs"],[])
    def test_process_crash_after_insert_before_commit(self):
        code="""from halal_quant.supervision import *
import os,sys
s=Store(sys.argv[1])
original=s._event
def crash(c,a,d):
    original(c,a,d)
    if a=='RUN_RECORDED':os._exit(23)
s._event=crash
s.run('base',lambda *_:load(EX/'phase5_base_results.json'))
"""
        r=subprocess.run([sys.executable,"-c",code,str(self.path)],cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(r.returncode,23,r.stderr.decode())
        restored=Store(self.path);self.assertEqual(restored.status()["runs"],[])
        self.assertFalse(restored.run("base",fixture_runner("base"))["reused"])
    def test_backup_restore(self):
        self.s.run("base",fixture_runner("base"));self.s.set_pause(True)
        b=self.s.backup();cp=Store(self.path.parent/b["directory"]/b["name"])
        self.assertTrue(b["verified"]);self.assertTrue(cp.status()["paused"]);self.assertEqual(len(cp.status()["runs"]),1)
    def test_source_audit_no_remote(self):
        a=self.s.audit_sources();self.assertEqual(a["instruments"],7);self.assertFalse(a["remote_fetch"] or a["purchase_real"]);self.assertEqual(a["qualified_daily_market_rows"],0)
        self.assertEqual(Store(self.path).status()["last_source_audit"],a)
    def test_audit_even_when_paused(self):
        self.s.set_pause(True);self.assertEqual(self.s.audit_sources()["status"],"BLOCKED_NOT_QUALIFIED")
    def test_run_atomic_event(self):
        self.s.run("stress",fixture_runner("stress"));s=self.s.status();self.assertEqual(s["runs"][0]["result_sha256"],next(x["details"]["result_sha256"] for x in s["events"] if x["action"]=="RUN_RECORDED"))
class Api(unittest.TestCase):
    def setUp(self):
        from dashboard.build import build_local
        if not (ROOT/"dashboard/supervision.html").is_file():build_local()
        self.temp=tempfile.TemporaryDirectory();self.s=Store(Path(self.temp.name)/"db.sqlite")
        self.srv=LocalServer(0,self.s);self.thread=threading.Thread(target=self.srv.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.srv.shutdown();self.srv.server_close();self.thread.join();self.temp.cleanup()
    def call(self,method,path,body=None,headers=None):
        h=http.client.HTTPConnection("127.0.0.1",self.srv.server_port,timeout=10)
        default={"Host":self.srv.authority}
        if method=="POST":default|={"Content-Type":"application/json","Origin":self.srv.origin,"X-HQ-Token":self.srv.token}
        default.update(headers or {})
        h.request(method,path,body,default);r=h.getresponse();data=r.read();out=(r.status,data,dict(r.getheaders()));h.close();return out
    def test_local_binding(self):self.assertEqual(self.srv.server_address[0],"127.0.0.1")
    def test_get_dashboard(self):
        c,b,h=self.call("GET","/");self.assertEqual(c,200);self.assertIn(self.srv.token.encode(),b);self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
    def test_wrong_host(self):self.assertEqual(self.call("GET","/api/status",headers={"Host":"attacker.invalid"})[0],403)
    def test_status(self):
        c,b,_=self.call("GET","/api/status");self.assertEqual(c,200);self.assertFalse(json.loads(b)["gate"]["real_execution"])
    def test_reject_cross_origin(self):self.assertEqual(self.call("POST","/api/pause",'{"paused":true}',{"Origin":"https://attacker.invalid"})[0],403)
    def test_reject_missing_token(self):self.assertEqual(self.call("POST","/api/pause",'{"paused":true}',{"X-HQ-Token":""})[0],403)
    def test_real_route_absent(self):self.assertEqual(self.call("POST","/api/broker",'{}')[0],404)
    def test_reject_any_real_fields(self):self.assertEqual(self.call("POST","/api/run",'{"case":"base","real":true}')[0],400)
    def test_reject_unknown_scenario(self):self.assertEqual(self.call("POST","/api/run",'{"case":"live"}')[0],400)
    def test_reject_oversized(self):self.assertEqual(self.call("POST","/api/pause",' '*4100)[0],400)
    def test_reject_bad_json(self):self.assertEqual(self.call("POST","/api/pause",'not json')[0],400)
    def test_valid_pause(self):
        c,b,_=self.call("POST","/api/pause",'{"paused":true}');self.assertEqual(c,200);self.assertTrue(json.loads(b)["paused"])
    def test_valid_audit(self):
        c,b,_=self.call("POST","/api/audit",'{}');self.assertEqual(c,200);self.assertFalse(json.loads(b)["remote_fetch"])
    def test_valid_backup(self):
        c,b,_=self.call("POST","/api/backup",'{}');self.assertEqual(c,200);self.assertTrue(json.loads(b)["verified"])
class DashboardData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from dashboard.build import build_local
        build_local()
    def test_snapshot_equals_reference(self):
        text=(ROOT/"dashboard"/"supervision.html").read_text(encoding="utf-8")
        payload=re.search(r'<script id="hq-data" type="application/json">(.*?)</script>',text,re.S).group(1)
        self.assertEqual(json.loads(payload),reference_bundle())
    def test_dashboard_has_no_external_script_or_style(self):
        text=(ROOT/"dashboard"/"supervision.html").read_text(encoding="utf-8")
        self.assertNotRegex(text,r'<script[^>]+src=');self.assertNotRegex(text,r'<link[^>]+stylesheet')
    def test_unique_ids_and_element_references(self):
        class Parser(HTMLParser):
            def __init__(self):super().__init__();self.ids=[]
            def handle_starttag(self,tag,attrs):
                if "id" in dict(attrs):self.ids.append(dict(attrs)["id"])
        text=(ROOT/"dashboard"/"supervision.html").read_text(encoding="utf-8");p=Parser();p.feed(text)
        self.assertEqual(len(p.ids),len(set(p.ids)))
        js=re.search(r'<script>\s*(.*?)</script>',text,re.S).group(1)
        self.assertLessEqual(set(re.findall(r"q\('([^']+)'\)",js)),set(p.ids))
