"""Phase 7: autonomous paper-trading simulator with persistent SQLite state.

Runs unattended, idempotent cycles across the 4 independent EUR accounts
(PRUDENT, EQUILIBRE, DYNAMIQUE, BENCHMARK_PASSIF) with append-only audit logs,
cross-restart T+2 settlement tracking (TX-03), monthly DCA scheduler, watchdog
heartbeats, and an emergency kill-switch.

Strictly isolated to synthetic FIXTURE feeds until real market/Shariah data are
qualified. Zero broker connection, zero real orders.
"""
from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

from .analysis import analyze_bundle, must_dict
from .data import DataError, canonical, day, dec, digest, iso_time, now
from .strategy import (
    BASE_CURRENCY,
    INITIAL_CAPITAL_EUR,
    MONTHLY_CONTRIBUTION_EUR,
    PROFILES,
    ZERO,
    Account,
    CostModel,
    Lot,
    Position,
    allocate_active_profile,
    allocate_passive_benchmark,
    fmt_dec,
    process_compliance_and_reviews,
    rebalance_overweight_positions,
    validate_fx,
    validate_instrument_meta,
)

VERSION = "0.7.0"
POLICY_ID = "HQ-SIMULATOR-0.7.0"

SIM_SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS sim_meta(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_accounts(
    profile_id TEXT PRIMARY KEY,
    cash_eur TEXT NOT NULL,
    total_contributed_eur TEXT NOT NULL,
    total_buy_debits_eur TEXT NOT NULL,
    total_sell_credits_eur TEXT NOT NULL,
    total_commission_eur TEXT NOT NULL,
    total_fx_fee_eur TEXT NOT NULL,
    realized_pnl_eur TEXT NOT NULL,
    purification_accrued_eur TEXT NOT NULL,
    peak_equity_eur TEXT NOT NULL,
    max_drawdown_pct TEXT NOT NULL,
    seq INTEGER NOT NULL,
    prev_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_lots(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id TEXT NOT NULL REFERENCES sim_accounts(profile_id),
    instrument_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    sector TEXT NOT NULL,
    qty INTEGER NOT NULL,
    acquired_on TEXT NOT NULL,
    settles_on TEXT NOT NULL,
    unit_cost_eur TEXT NOT NULL,
    pos_total_cost_eur TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_purification_seen(
    key TEXT PRIMARY KEY,
    recorded_at TEXT NOT NULL
);
-- Append-only audit tables
CREATE TABLE IF NOT EXISTS sim_cycles(
    cycle_id TEXT PRIMARY KEY,
    cycle_num INTEGER NOT NULL,
    as_of TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    status TEXT NOT NULL,
    contribution_eur TEXT NOT NULL,
    eur_usd TEXT,
    detail TEXT NOT NULL,
    executed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_ledger(
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES sim_cycles(cycle_id),
    profile_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    entry_type TEXT NOT NULL,
    as_of TEXT NOT NULL,
    entry_json TEXT NOT NULL,
    entry_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_snapshots(
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES sim_cycles(cycle_id),
    profile_id TEXT NOT NULL,
    as_of TEXT NOT NULL,
    equity_eur TEXT NOT NULL,
    cash_eur TEXT NOT NULL,
    net_equity_after_purif_eur TEXT NOT NULL,
    snapshot_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_alerts(
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES sim_cycles(cycle_id),
    profile_id TEXT NOT NULL,
    as_of TEXT NOT NULL,
    code TEXT NOT NULL,
    alert_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_blocked_orders(
    id TEXT PRIMARY KEY,
    cycle_id TEXT NOT NULL REFERENCES sim_cycles(cycle_id),
    profile_id TEXT NOT NULL,
    as_of TEXT NOT NULL,
    reason TEXT NOT NULL,
    order_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sim_heartbeats(
    id TEXT PRIMARY KEY,
    as_of TEXT NOT NULL,
    status TEXT NOT NULL,
    kill_switch INTEGER NOT NULL,
    detail TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
"""

APPEND_ONLY_SIM_TABLES = (
    "sim_cycles",
    "sim_ledger",
    "sim_snapshots",
    "sim_alerts",
    "sim_blocked_orders",
    "sim_heartbeats",
)


def connect_sim(path: str | Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(path))
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript(SIM_SCHEMA)
    for t in APPEND_ONLY_SIM_TABLES:
        for verb in ("UPDATE", "DELETE"):
            c.execute(
                f"CREATE TRIGGER IF NOT EXISTS prevent_{verb.lower()}_{t} "
                f"BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT, 'sim audit append-only'); END"
            )
    c.commit()
    return c


def init_simulator(
    db_path: str | Path,
    *,
    benchmark_instrument_id: str = "FICT:ETF_CORE",
    cost_model: dict[str, Any] | None = None,
    mode: str = "FIXTURE",
) -> dict[str, Any]:
    if mode != "FIXTURE":
        raise DataError("simulateur autonome Phase 7 limité au mode FIXTURE tant que les données réelles ne sont pas qualifiées")
    if not isinstance(benchmark_instrument_id, str) or not benchmark_instrument_id.startswith("FICT:"):
        raise DataError("benchmark_instrument_id FICT:* requis")
    cm = CostModel.from_dict(cost_model)
    with connect_sim(db_path) as c:
        existing = c.execute("SELECT value FROM sim_meta WHERE key='sim_version'").fetchone()
        if existing is not None:
            raise DataError("simulateur déjà initialisé dans cette base SQLite")
        meta = {
            "sim_version": VERSION,
            "policy_id": POLICY_ID,
            "mode": mode,
            "base_currency": BASE_CURRENCY,
            "benchmark_instrument_id": benchmark_instrument_id,
            "cost_model_json": canonical(cm.to_dict()),
            "kill_switch": "0",
            "kill_switch_reason": "",
            "last_contribution_month": "",
            "last_as_of": "",
            "cycles_completed": "0",
        }
        for k, v in meta.items():
            c.execute("INSERT INTO sim_meta VALUES(?,?)", (k, v))
        for pid in ("PRUDENT", "EQUILIBRE", "DYNAMIQUE", "BENCHMARK_PASSIF"):
            acc = Account(pid, cm)
            c.execute(
                "INSERT INTO sim_accounts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    pid,
                    str(acc.cash_eur),
                    str(acc.total_contributed_eur),
                    str(acc.total_buy_debits_eur),
                    str(acc.total_sell_credits_eur),
                    str(acc.total_commission_eur),
                    str(acc.total_fx_fee_eur),
                    str(acc.realized_pnl_eur),
                    str(acc.purification_accrued_eur),
                    str(acc.peak_equity_eur),
                    str(acc.max_drawdown_pct),
                    acc._seq,
                    acc._prev_hash,
                ),
            )
        hb_ts = now()
        hb_id = digest(["INIT", hb_ts, benchmark_instrument_id])
        c.execute(
            "INSERT INTO sim_heartbeats VALUES(?,?,?,?,?,?)",
            (hb_id, hb_ts, "INITIALIZED", 0, "4 independent EUR paper accounts ready", hb_ts),
        )
        c.commit()
    return {
        "status": "INITIALIZED",
        "version": VERSION,
        "policy_id": POLICY_ID,
        "mode": mode,
        "benchmark_instrument_id": benchmark_instrument_id,
        "cost_model": cm.to_dict(),
        "accounts": ["PRUDENT", "EQUILIBRE", "DYNAMIQUE", "BENCHMARK_PASSIF"],
        "broker_connected": False,
        "purchase_real": False,
    }


def _meta_map(c: sqlite3.Connection) -> dict[str, str]:
    rows = c.execute("SELECT key, value FROM sim_meta").fetchall()
    if not rows:
        raise DataError("base simulateur non initialisée")
    return {r["key"]: r["value"] for r in rows}


def set_kill_switch(db_path: str | Path, active: bool, reason: str = "") -> dict[str, Any]:
    if type(active) is not bool:
        raise DataError("kill_switch booléen requis")
    with connect_sim(db_path) as c:
        _meta_map(c)
        c.execute("UPDATE sim_meta SET value=? WHERE key='kill_switch'", ("1" if active else "0",))
        c.execute("UPDATE sim_meta SET value=? WHERE key='kill_switch_reason'", (reason[:500],))
        ts = now()
        hb_id = digest(["KILL_SWITCH", active, reason, ts])
        c.execute(
            "INSERT INTO sim_heartbeats VALUES(?,?,?,?,?,?)",
            (hb_id, ts, "KILL_SWITCH_ARMED" if active else "KILL_SWITCH_CLEARED", 1 if active else 0, reason[:500] or "operator toggle", ts),
        )
        c.commit()
    return {"kill_switch": active, "reason": reason, "recorded_at": ts}


def _load_accounts(c: sqlite3.Connection, cm: CostModel) -> dict[str, Account]:
    seen_purif = {r["key"] for r in c.execute("SELECT key FROM sim_purification_seen").fetchall()}
    out: dict[str, Account] = {}
    for r in c.execute("SELECT * FROM sim_accounts ORDER BY profile_id").fetchall():
        pid = r["profile_id"]
        acc = Account(pid, cm)
        acc.cash_eur = Decimal(r["cash_eur"])
        acc.total_contributed_eur = Decimal(r["total_contributed_eur"])
        acc.total_buy_debits_eur = Decimal(r["total_buy_debits_eur"])
        acc.total_sell_credits_eur = Decimal(r["total_sell_credits_eur"])
        acc.total_commission_eur = Decimal(r["total_commission_eur"])
        acc.total_fx_fee_eur = Decimal(r["total_fx_fee_eur"])
        acc.realized_pnl_eur = Decimal(r["realized_pnl_eur"])
        acc.purification_accrued_eur = Decimal(r["purification_accrued_eur"])
        acc.peak_equity_eur = Decimal(r["peak_equity_eur"])
        acc.max_drawdown_pct = Decimal(r["max_drawdown_pct"])
        acc._seq = int(r["seq"])
        acc._prev_hash = r["prev_hash"]
        acc.purification_obligations = {k for k in seen_purif if k.startswith(pid + ":")}
        for lr in c.execute("SELECT * FROM sim_lots WHERE profile_id=? ORDER BY id", (pid,)).fetchall():
            iid = lr["instrument_id"]
            if iid not in acc.positions:
                acc.positions[iid] = Position(
                    instrument_id=iid,
                    kind=lr["kind"],
                    sector=lr["sector"],
                    total_cost_eur=Decimal(lr["pos_total_cost_eur"]),
                )
            acc.positions[iid].lots.append(
                Lot(
                    qty=int(lr["qty"]),
                    acquired_on=lr["acquired_on"],
                    settles_on=lr["settles_on"],
                    unit_cost_eur=Decimal(lr["unit_cost_eur"]),
                )
            )
        acc.assert_invariants()
        out[pid] = acc
    return out


def _save_account_state(c: sqlite3.Connection, acc: Account, cycle_id: str, snap: dict[str, Any], as_of: str) -> None:
    acc.assert_invariants()
    c.execute(
        """UPDATE sim_accounts SET
            cash_eur=?, total_contributed_eur=?, total_buy_debits_eur=?,
            total_sell_credits_eur=?, total_commission_eur=?, total_fx_fee_eur=?,
            realized_pnl_eur=?, purification_accrued_eur=?, peak_equity_eur=?,
            max_drawdown_pct=?, seq=?, prev_hash=?
           WHERE profile_id=?""",
        (
            str(acc.cash_eur),
            str(acc.total_contributed_eur),
            str(acc.total_buy_debits_eur),
            str(acc.total_sell_credits_eur),
            str(acc.total_commission_eur),
            str(acc.total_fx_fee_eur),
            str(acc.realized_pnl_eur),
            str(acc.purification_accrued_eur),
            str(acc.peak_equity_eur),
            str(acc.max_drawdown_pct),
            acc._seq,
            acc._prev_hash,
            acc.profile_id,
        ),
    )
    c.execute("DELETE FROM sim_lots WHERE profile_id=?", (acc.profile_id,))
    for iid in sorted(acc.positions):
        pos = acc.positions[iid]
        for lot in pos.lots:
            c.execute(
                "INSERT INTO sim_lots(profile_id,instrument_id,kind,sector,qty,acquired_on,settles_on,unit_cost_eur,pos_total_cost_eur) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    acc.profile_id,
                    pos.instrument_id,
                    pos.kind,
                    pos.sector,
                    lot.qty,
                    lot.acquired_on,
                    lot.settles_on,
                    str(lot.unit_cost_eur),
                    str(pos.total_cost_eur),
                ),
            )
    for key in acc.purification_obligations:
        c.execute("INSERT OR IGNORE INTO sim_purification_seen VALUES(?,?)", (key, as_of))
    for entry in acc.ledger:
        eid = digest([cycle_id, acc.profile_id, entry["seq"], entry["entry_sha256"]])
        c.execute(
            "INSERT INTO sim_ledger VALUES(?,?,?,?,?,?,?,?)",
            (eid, cycle_id, acc.profile_id, entry["seq"], entry["type"], entry["as_of"], canonical(entry), entry["entry_sha256"]),
        )
    sid = digest([cycle_id, acc.profile_id, "SNAP"])
    c.execute(
        "INSERT INTO sim_snapshots VALUES(?,?,?,?,?,?,?,?)",
        (sid, cycle_id, acc.profile_id, as_of, snap["equity_eur"], snap["cash_eur"], snap["net_equity_after_purification_eur"], canonical(snap)),
    )
    for idx_a, alert in enumerate(acc.alerts):
        aid = digest([cycle_id, acc.profile_id, "ALERT", idx_a, alert])
        c.execute("INSERT INTO sim_alerts VALUES(?,?,?,?,?,?)", (aid, cycle_id, acc.profile_id, as_of, alert["code"], canonical(alert)))
    for idx_b, bo in enumerate(acc.blocked_orders):
        bid = digest([cycle_id, acc.profile_id, "BLOCKED", idx_b, bo])
        c.execute("INSERT INTO sim_blocked_orders VALUES(?,?,?,?,?,?)", (bid, cycle_id, acc.profile_id, as_of, bo["reason"], canonical(bo)))


def run_cycle(db_path: str | Path, feed_step: dict[str, Any]) -> dict[str, Any]:
    """Execute one idempotent autonomous paper-trading cycle and persist state atomically."""
    feed_step = must_dict(feed_step)
    as_of = iso_time(feed_step.get("as_of"))
    in_hash = digest(feed_step)
    cycle_id = digest([as_of, in_hash])

    with connect_sim(db_path) as c:
        meta = _meta_map(c)
        if meta["mode"] != "FIXTURE":
            raise DataError("simulateur hors mode FIXTURE interdit")

        # Idempotency guard: exact same cycle already processed
        dup = c.execute("SELECT status, cycle_num FROM sim_cycles WHERE cycle_id=?", (cycle_id,)).fetchone()
        if dup is not None:
            return {
                "status": "IDEMPOTENT_SKIP_ALREADY_PROCESSED",
                "cycle_id": cycle_id,
                "cycle_num": dup["cycle_num"],
                "as_of": as_of,
                "previous_status": dup["status"],
                "broker_connected": False,
                "purchase_real": False,
            }

        last_as_of = meta["last_as_of"]
        if last_as_of and as_of <= last_as_of:
            raise DataError(f"horodatage de cycle non croissant: {as_of} <= {last_as_of}")

        cycles_completed = int(meta["cycles_completed"])
        next_num = cycles_completed + 1
        ts = now()

        # Kill-switch guard: refuse all trading if armed
        if meta["kill_switch"] == "1":
            reason = meta["kill_switch_reason"] or "kill_switch_armed"
            c.execute(
                "INSERT INTO sim_cycles VALUES(?,?,?,?,?,?,?,?,?)",
                (cycle_id, next_num, as_of, in_hash, "PAUSED_KILL_SWITCH", "0.00", None, reason, ts),
            )
            hb_id = digest(["HB", cycle_id, "PAUSED"])
            c.execute("INSERT INTO sim_heartbeats VALUES(?,?,?,?,?,?)", (hb_id, as_of, "PAUSED_KILL_SWITCH", 1, reason, ts))
            c.execute("UPDATE sim_meta SET value=? WHERE key='last_as_of'", (as_of,))
            c.execute("UPDATE sim_meta SET value=? WHERE key='cycles_completed'", (str(next_num),))
            c.commit()
            return {
                "status": "PAUSED_KILL_SWITCH",
                "cycle_id": cycle_id,
                "cycle_num": next_num,
                "as_of": as_of,
                "reason": reason,
                "trades_executed": 0,
                "broker_connected": False,
                "purchase_real": False,
            }

        cm = CostModel.from_dict(json.loads(meta["cost_model_json"]))
        benchmark_id = meta["benchmark_instrument_id"]
        eur_usd = validate_fx(feed_step.get("fx"), as_of)

        bundle = must_dict(feed_step.get("bundle"))
        raw_instruments = bundle.get("instruments")
        if not isinstance(raw_instruments, list) or not raw_instruments:
            raise DataError("univers d'instruments synthétiques requis")
        meta_inst: dict[str, dict[str, Any]] = {}
        for raw_ins in raw_instruments:
            raw_ins = must_dict(raw_ins)
            iid, sector = validate_instrument_meta(raw_ins)
            meta_inst[iid] = {"sector": sector, "kind": raw_ins["kind"]}

        analysis_res = analyze_bundle(bundle, as_of)
        analysis_map = {item["instrument_id"]: item for item in analysis_res["instruments"]}
        prices_usd = {
            iid: Decimal(str(item["metrics"]["latest_close"]["value"]))
            for iid, item in analysis_map.items()
            if item["metrics"]["latest_close"]["value"] is not None
        }

        # Monthly contribution schedule (automated if not explicitly overridden)
        ym = as_of[:7]
        last_month = meta["last_contribution_month"]
        if "contribution_eur" in feed_step and feed_step["contribution_eur"] is not None:
            contrib = dec(feed_step["contribution_eur"])
            if contrib < ZERO:
                raise DataError("contribution_eur négative interdite")
            contrib_reason = "INITIAL_CAPITAL" if cycles_completed == 0 else ("MONTHLY_CONTRIBUTION" if contrib > ZERO else "NONE")
        else:
            if not last_month:
                contrib = INITIAL_CAPITAL_EUR
                contrib_reason = "INITIAL_CAPITAL"
            elif ym > last_month:
                contrib = MONTHLY_CONTRIBUTION_EUR
                contrib_reason = "MONTHLY_CONTRIBUTION"
            else:
                contrib = ZERO
                contrib_reason = "NONE"

        # Validate purification events (anti-lookahead)
        validated_purif = []
        for ev in feed_step.get("purification_events", []):
            ev = must_dict(ev)
            ev_known = iso_time(ev.get("known_at"))
            ev_end = day(ev.get("period_end"))
            if ev_end > ev_known[:10]:
                raise DataError("purification: fin de période > known_at")
            if ev_known > as_of:
                continue
            ev_id = ev.get("obligation_id")
            ev_iid = ev.get("instrument_id")
            if not isinstance(ev_id, str) or not ev_id.strip() or not isinstance(ev_iid, str) or not ev_iid.startswith("FICT:"):
                raise DataError("événement purification invalide")
            ps = dec(ev.get("per_share_usd"))
            if ps <= ZERO:
                raise DataError("per_share_usd positif requis")
            validated_purif.append({"obligation_id": ev_id, "instrument_id": ev_iid, "period_end": ev_end, "per_share_usd": ps})

        accounts = _load_accounts(c, cm)
        snaps: dict[str, dict[str, Any]] = {}
        total_trades = 0
        total_compliance_exits = 0

        c.execute(
            "INSERT INTO sim_cycles VALUES(?,?,?,?,?,?,?,?,?)",
            (cycle_id, next_num, as_of, in_hash, "EXECUTED", fmt_dec(contrib), fmt_dec(eur_usd, 6), f"DCA={contrib_reason}", ts),
        )

        for pid in ("PRUDENT", "EQUILIBRE", "DYNAMIQUE", "BENCHMARK_PASSIF"):
            acc = accounts[pid]
            if contrib > ZERO:
                acc.deposit(contrib, as_of, contrib_reason)
            for pe in validated_purif:
                acc.accrue_purification(
                    obligation_id=pe["obligation_id"],
                    instrument_id=pe["instrument_id"],
                    period_end=pe["period_end"],
                    per_share_usd=pe["per_share_usd"],
                    eur_usd=eur_usd,
                    as_of=as_of,
                )
            process_compliance_and_reviews(acc, analysis_map, prices_usd, eur_usd, as_of)
            if acc.profile["kind"] == "ACTIVE":
                rebalance_overweight_positions(acc, analysis_map, prices_usd, eur_usd, as_of)
                allocate_active_profile(acc, analysis_map, meta_inst, prices_usd, eur_usd, as_of)
            else:
                allocate_passive_benchmark(acc, benchmark_id, analysis_map, meta_inst, prices_usd, eur_usd, as_of)
            snap = acc.snapshot(prices_usd, eur_usd, as_of)
            snaps[pid] = snap
            total_trades += sum(1 for e in acc.ledger if e["type"] in ("BUY", "SELL", "SELL_COMPLIANCE_EXIT"))
            total_compliance_exits += sum(1 for e in acc.ledger if e["type"] == "SELL_COMPLIANCE_EXIT")
            _save_account_state(c, acc, cycle_id, snap, as_of)

        if contrib > ZERO:
            c.execute("UPDATE sim_meta SET value=? WHERE key='last_contribution_month'", (ym,))
        c.execute("UPDATE sim_meta SET value=? WHERE key='last_as_of'", (as_of,))
        c.execute("UPDATE sim_meta SET value=? WHERE key='cycles_completed'", (str(next_num),))
        hb_id = digest(["HB", cycle_id, "OK"])
        c.execute(
            "INSERT INTO sim_heartbeats VALUES(?,?,?,?,?,?)",
            (hb_id, as_of, "CYCLE_OK", 0, f"trades={total_trades}, compliance_exits={total_compliance_exits}", ts),
        )
        c.commit()

    return {
        "status": "EXECUTED",
        "cycle_id": cycle_id,
        "cycle_num": next_num,
        "as_of": as_of,
        "contribution_eur": fmt_dec(contrib),
        "eur_usd": fmt_dec(eur_usd, 6),
        "trades_executed": total_trades,
        "compliance_exits_executed": total_compliance_exits,
        "snapshots": {pid: {"equity_eur": s["equity_eur"], "cash_eur": s["cash_eur"], "net_equity_after_purification_eur": s["net_equity_after_purification_eur"]} for pid, s in snaps.items()},
        "broker_connected": False,
        "purchase_real": False,
    }


def run_autonomous_feed(db_path: str | Path, scenario_doc: dict[str, Any], *, max_cycles: int | None = None) -> dict[str, Any]:
    """Replay a multi-step fixture feed sequentially through the persistent autonomous simulator."""
    scenario_doc = must_dict(scenario_doc)
    if scenario_doc.get("mode") != "FIXTURE":
        raise DataError("flux autonome limité au mode FIXTURE isolé")
    steps = scenario_doc.get("steps")
    if not isinstance(steps, list) or not steps:
        raise DataError("liste d'étapes requise")
    if max_cycles is not None:
        if type(max_cycles) is not int or max_cycles <= 0:
            raise DataError("max_cycles entier positif requis")
        steps = steps[:max_cycles]
    results = [run_cycle(db_path, st) for st in steps]
    return {
        "version": VERSION,
        "policy_id": POLICY_ID,
        "cycles_submitted": len(steps),
        "cycles_results": results,
        "status_summary": get_status(db_path),
        "broker_connected": False,
        "purchase_real": False,
    }


def get_status(db_path: str | Path) -> dict[str, Any]:
    """Read-only operational status & KPI report from the simulator SQLite database."""
    with connect_sim(db_path) as c:
        meta = _meta_map(c)
        cycles = c.execute("SELECT COUNT(*) FROM sim_cycles WHERE status='EXECUTED'").fetchone()[0]
        paused = c.execute("SELECT COUNT(*) FROM sim_cycles WHERE status='PAUSED_KILL_SWITCH'").fetchone()[0]
        alerts_cnt = c.execute("SELECT COUNT(*) FROM sim_alerts").fetchone()[0]
        blocked_cnt = c.execute("SELECT COUNT(*) FROM sim_blocked_orders").fetchone()[0]
        ledger_cnt = c.execute("SELECT COUNT(*) FROM sim_ledger").fetchone()[0]
        accounts_out = {}
        for pid in ("PRUDENT", "EQUILIBRE", "DYNAMIQUE", "BENCHMARK_PASSIF"):
            last_snap_row = c.execute(
                "SELECT snapshot_json FROM sim_snapshots WHERE profile_id=? ORDER BY as_of DESC LIMIT 1",
                (pid,),
            ).fetchone()
            acc_row = c.execute("SELECT * FROM sim_accounts WHERE profile_id=?", (pid,)).fetchone()
            accounts_out[pid] = {
                "cash_eur": fmt_dec(Decimal(acc_row["cash_eur"])),
                "total_contributed_eur": fmt_dec(Decimal(acc_row["total_contributed_eur"])),
                "purification_accrued_eur": fmt_dec(Decimal(acc_row["purification_accrued_eur"])),
                "ledger_entries": int(acc_row["seq"]),
                "last_snapshot": json.loads(last_snap_row["snapshot_json"]) if last_snap_row else None,
            }
        return {
            "version": VERSION,
            "policy_id": POLICY_ID,
            "mode": meta["mode"],
            "kill_switch": meta["kill_switch"] == "1",
            "kill_switch_reason": meta["kill_switch_reason"],
            "last_as_of": meta["last_as_of"] or None,
            "last_contribution_month": meta["last_contribution_month"] or None,
            "cycles_executed": cycles,
            "cycles_paused": paused,
            "total_ledger_entries": ledger_cnt,
            "total_alerts": alerts_cnt,
            "total_blocked_orders": blocked_cnt,
            "accounts": accounts_out,
            "broker_connected": False,
            "purchase_real": False,
        }
