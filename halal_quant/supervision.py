"""Offline supervision and durable *synthetic* run archive. No brokerage/live feed."""
from __future__ import annotations
import sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .data import DataError, canonical, digest, strict_json
from .backtest import protocol, verify_protocol, audit_readiness, synthetic_metrics
from .portfolio import Costs, D, POLICIES, replay_check
from .simulation import simulate
from .etf_catalog import catalog
from .market_quality import price_quality, fx_quality
from .research_plan import next_steps

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/"examples"
VERSION="0.7.3"
CASES={"base":"Scénario de base","double_cost":"Frais doublés","stress":"Scénario de crise"}
NAMES={"P":"Prudent","E":"Équilibré","D":"Dynamique","B":"Passif"}
def now():return datetime.now(timezone.utc).isoformat(timespec="microseconds")
def load(path):return strict_json(Path(path).read_bytes())
def scenario(case):
    if case not in CASES:raise DataError("Scénario non autorisé")
    return load(EX/("phase5_stress_scenario.json" if case=="stress" else "phase5_base_scenario.json"))
def costs(case):
    if case not in CASES:raise DataError("Scénario inconnu")
    return Costs(fixed=D("1.30"),proportional=D(".002"),spread_half=D(".001"),slippage=D(".001"),fx_markup=D(".002")) if case=="double_cost" else Costs()
def gate():
    return {"market_data":"BLOCKED_NOT_QUALIFIED","historical_conformity":"NOT_QUALIFIED",
            "prospective_paper_trading":"BLOCKED_NOT_QUALIFIED","real_execution":False,
            "broker_connected":False,"real_capital_eur":0,"continuous_monitoring":False}
def checked_result(r,case):
    if not isinstance(r,dict) or r.get("mode")!="FIXTURE" or r.get("is_market_backtest") is not False or r.get("purchase_real") is not False or r.get("broker_connected") is not False or r.get("real_capital_eur")!="0.00":
        raise DataError("Seuls les résultats synthétiques sans argent réel sont acceptés")
    if set(r["portfolios"])!=set(POLICIES) or r.get("scenario_sha256")!=digest(scenario(case)):
        raise DataError("Résultat incompatible avec le scénario")
    # Verify both ledger and exact immutable V0.5 baseline outputs; no uploads/real data inputs.
    expected=load(EX/f"phase5_{case}_results.json")
    if digest(r)!=digest(expected):raise DataError("Résultat différent de la référence synthétique figée")
    for p in r["portfolios"].values():replay_check(p)
    return r
def identity(case):
    sc=scenario(case);c=costs(case)
    p=load(EX/"phase6_protocol.json");verify_protocol(p,ROOT)
    payload={"case":case,"scenario_sha256":digest(sc),"engine_protocol_sha256":digest(p),"costs":{k:str(v) for k,v in vars(c).items()}}
    return digest(payload),payload
def compact(case,r):
    checked_result(r,case)
    m=synthetic_metrics(r)
    p={}
    for k,item in r["portfolios"].items():
        p[k]={x:y for x,y in item.items() if x not in ("ledger","daily")}
        p[k]["metrics"]=m[k]
        p[k]["daily"]=[{a:d[a] for a in ("date","nav_eur","cash_eur","contributed_eur","twr_index","drawdown","risky_eur","paused")} for d in item["daily"]]
        p[k]["ledger"]=item["ledger"]
    return {"case":case,"name":CASES[case],"start":r["start"],"end":r["end"],"sessions":r["sessions"],
        "cost_policy":r["cost_policy"],"mode":"FIXTURE","result_sha256":digest(r),"portfolios":p}
def reference_bundle(public_only=False):
    """Public views expose no personal research evidence or licensed historical data."""
    prospective=load(EX/"phase7b_readiness.json")
    for item in prospective["assets"]:
        item["market_quality"]=price_quality(item,prospective["as_of"])
    prospective["fx_quality"]=fx_quality(prospective["fx_api_status"],prospective.get("fx_api_reference"),prospective["as_of"])
    neutral={"as_of":prospective["as_of"],"mode":"PUBLIC_INVENTORY_ONLY",
        "qualified_daily_market_rows":0,"historical_conformity_qualified":0,
        "real_backtest_status":"BLOCKED_NOT_QUALIFIED",
        "instruments":[{"instrument_id":x["instrument_id"],"kind":x["kind"],
           "v0_3_current_status":"INSUFFICIENT_EVIDENCE","documentary_observations":0,
           "structural_checks_at_audit_date":{"CONFORMITY":"MISSING","DAILY_PRICE":"MISSING"},
           "reason":"Documents locaux non publiés ; aucune décision d'achat."}
           for x in prospective["assets"]]}
    annual={"funds":[],"mode":"NOT_PUBLISHED"}
    if not public_only:
        if (EX/"phase6_readiness.json").is_file():neutral=load(EX/"phase6_readiness.json")
        if (EX/"phase6_annual_diagnostic.json").is_file():annual=load(EX/"phase6_annual_diagnostic.json")

    # The dashboard is an offline view of the verified reference snapshots.
    return {"version":VERSION,"modes":gate(),"profiles":NAMES,
        "policies":{k:{"exposure":str(v.exposure),"stock_cap":str(v.stock_cap),"etf_cap":str(v.etf_cap),"alert":None if v.alert is None else str(v.alert),"horizon_weights":list(v.horizon_weights),"cadence":v.cadence} for k,v in POLICIES.items()},
        "cases":{k:compact(k,load(EX/f"phase5_{k}_results.json")) for k in CASES},
        "prospective":prospective,"readiness":neutral,"annual":annual,"etf_catalog":catalog(),"research_plan":next_steps(prospective),
        "protocol":load(EX/"phase6_protocol.json"),"prefix_checks":load(EX/"phase6_synthetic_audit.json")["prefix_checks"]}
SCHEMA="""
CREATE TABLE IF NOT EXISTS metadata (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, scenario TEXT NOT NULL CHECK(scenario IN ('base','double_cost','stress')),
 created_at TEXT NOT NULL, input_json TEXT NOT NULL, result_json TEXT NOT NULL, result_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, action TEXT NOT NULL,
 details TEXT NOT NULL, previous_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE
);
CREATE TRIGGER IF NOT EXISTS runs_no_update BEFORE UPDATE ON runs BEGIN SELECT RAISE(ABORT,'immutable run'); END;
CREATE TRIGGER IF NOT EXISTS runs_no_delete BEFORE DELETE ON runs BEGIN SELECT RAISE(ABORT,'immutable run'); END;
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
"""
class Store:
    def __init__(self,path):
        self.path=Path(path).resolve()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            c.execute("BEGIN IMMEDIATE")
            c.execute("INSERT OR IGNORE INTO metadata VALUES('schema_version','1')")
            c.execute("INSERT OR IGNORE INTO metadata VALUES('paused','0')")
            if c.execute("SELECT v FROM metadata WHERE k='schema_version'").fetchone()[0]!="1":raise DataError("Version de base incompatible")
            if c.execute("SELECT COUNT(*) FROM events").fetchone()[0]==0:
                self._event(c,"INITIALIZED",{"version":VERSION,"mode":"FIXTURE","gate":gate()})
            c.commit()
            self._verify(c)
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=30)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA synchronous=FULL")
        try:
            with c:yield c
        finally:c.close()
    def _event(self,c,action,details):
        prev=c.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        prev=prev[0] if prev else "0"*64
        at=now();h=digest({"at":at,"action":action,"details":details,"previous_hash":prev})
        c.execute("INSERT INTO events(at,action,details,previous_hash,hash) VALUES(?,?,?,?,?)",(at,action,canonical(details),prev,h))
    def _verify(self,c):
        rows=c.execute("SELECT * FROM events ORDER BY seq").fetchall()
        prev="0"*64;recorded={};paused=False
        if not rows or rows[0]["action"]!="INITIALIZED":raise DataError("Journal initial absent")
        for idx,r in enumerate(rows):
            try:details=strict_json(r["details"])
            except DataError:raise DataError("Journal altéré")
            e={"at":r["at"],"action":r["action"],"details":details,"previous_hash":prev}
            if r["seq"]!=idx+1 or r["previous_hash"]!=prev or r["hash"]!=digest(e):raise DataError("Chaîne d'audit incohérente")
            prev=r["hash"]
            if r["action"]=="RUN_RECORDED":
                rid=details.get("id")
                if rid in recorded:raise DataError("Exécution dupliquée")
                recorded[rid]=details.get("result_sha256")
            elif r["action"]=="PAUSE":paused=True
            elif r["action"]=="RESUME":paused=False
            elif r["action"] not in ("INITIALIZED","BACKUP_REQUESTED","SOURCE_AUDIT"):raise DataError("Action de journal inconnue")
        if c.execute("SELECT v FROM metadata WHERE k='paused'").fetchone()[0]!=str(int(paused)):raise DataError("État pause incohérent")
        runs=c.execute("SELECT * FROM runs").fetchall()
        if set(recorded)!={r["id"] for r in runs}:raise DataError("Journal/exécutions non réconciliés")
        for row in runs:
            key,inp=identity(row["scenario"])
            if row["id"]!=key or strict_json(row["input_json"])!=inp:raise DataError("Identité d'exécution incohérente")
            result=strict_json(row["result_json"])
            if digest(result)!=row["result_sha256"] or row["result_sha256"]!=recorded[row["id"]]:raise DataError("Empreinte résultat incohérente")
            checked_result(result,row["scenario"])
        return True
    def verify(self):
        with self.connect() as c:
            c.execute("BEGIN");return self._verify(c)
    def status(self):
        with self.connect() as c:
            c.execute("BEGIN");self._verify(c)
            runs=[dict(r) for r in c.execute("SELECT id,scenario,created_at,result_sha256 FROM runs ORDER BY created_at DESC")]
            ev=[{**dict(r),"details":strict_json(r["details"])} for r in c.execute("SELECT * FROM events ORDER BY seq DESC")]
            paused=c.execute("SELECT v FROM metadata WHERE k='paused'").fetchone()[0]=="1"
            last_audit=next((e["details"] for e in ev if e["action"]=="SOURCE_AUDIT"),None)
            return {"version":VERSION,"mode":"LOCAL_FIXTURE","gate":gate(),"paused":paused,"last_source_audit":last_audit,
                    "runs":runs,"events":ev,"integrity_verified":True}
    def set_pause(self,paused):
        if type(paused) is not bool:raise DataError("État invalide")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self._verify(c)
            old=c.execute("SELECT v FROM metadata WHERE k='paused'").fetchone()[0]=="1"
            if old!=paused:
                c.execute("UPDATE metadata SET v=? WHERE k='paused'",(str(int(paused)),))
                self._event(c,"PAUSE" if paused else "RESUME",{"scope":"SYNTHETIC_LAB_ONLY"})
            c.commit()
        return self.status()
    def run(self,case,runner=simulate):
        key,inp=identity(case)
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self._verify(c)
            r=c.execute("SELECT id,result_sha256 FROM runs WHERE id=?",(key,)).fetchone()
            if r:
                c.commit();return {"id":r["id"],"result_sha256":r["result_sha256"],"reused":True,"mode":"FIXTURE"}
            if c.execute("SELECT v FROM metadata WHERE k='paused'").fetchone()[0]=="1":raise DataError("Laboratoire en pause")
            result=checked_result(runner(scenario(case),costs(case)),case)
            h=digest(result)
            c.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)",(key,case,now(),canonical(inp),canonical(result),h))
            self._event(c,"RUN_RECORDED",{"id":key,"case":case,"result_sha256":h,"mode":"FIXTURE","real_execution":False})
            c.commit()
            return {"id":key,"result_sha256":h,"reused":False,"mode":"FIXTURE"}
    def audit_sources(self):
        """Re-audit the bundled registry locally; never query or certify a market feed."""
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self._verify(c)
            if (EX/"phase3_pilot.sqlite").is_file():
                summary=audit_readiness(EX/"phase3_pilot.sqlite",now())
            else:
                summary=reference_bundle(public_only=True)["readiness"].copy()
                summary["as_of"]=now()
            result={"as_of":summary["as_of"],"instruments":len(summary["instruments"]),"qualified_daily_market_rows":summary["qualified_daily_market_rows"],"historical_conformity_qualified":summary["historical_conformity_qualified"],"status":summary["real_backtest_status"],"scope":"LOCAL_REGISTRY_ONLY","remote_fetch":False,"purchase_real":False}
            self._event(c,"SOURCE_AUDIT",result);c.commit()
            return result
    def backup(self):
        # No caller-provided filename. The copy is a SQLite online snapshot.
        target_dir=self.path.parent/"backups";target_dir.mkdir(exist_ok=True)
        target=target_dir/f"hq-{uuid.uuid4().hex}.sqlite"
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE");self._verify(c)
            # Events correspond to requests, not a guarantee of backup completion.
            self._event(c,"BACKUP_REQUESTED",{"name":target.name})
            c.commit()
            try:
                with sqlite3.connect(target) as dst:c.backup(dst)
                copied=Store(target);copied.verify()
            except Exception:
                for p in [target,Path(str(target)+"-wal"),Path(str(target)+"-shm")]:
                    if p.exists():p.unlink()
                raise
        return {"name":target.name,"directory":"backups","verified":True}
