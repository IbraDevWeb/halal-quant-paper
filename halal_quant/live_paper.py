"""Forward paper-trading bot connected to real daily closing prices (0 EUR real money).

Runs 6 independent virtual EUR portfolios simultaneously starting from Day 1
into the unknown future (2026 -> 2029):
- PRUDENT               : defensive core (70% ETF / 30% stocks, 20% cash min)
- EQUILIBRE             : balanced multi-horizon (45% ETF / 55% stocks, 10% cash min)
- DYNAMIQUE             : growth & trend (20% ETF / 80% stocks, 5% cash min)
- LAB_MOMENTUM          : experimental short/medium trend strategy (no scalping)
- LAB_QUALITE_DEFENSIF  : experimental low-volatility / low-drawdown quality focus
- BENCHMARK_PASSIF      : passive Islamic ETF benchmark (same 1000 EUR + 250 EUR/month)

Strict invariants:
- Zero real orders, zero broker connection, Phase 8 live lock untouched.
- Exact Decimal accounting, append-only SQLite audit log (cannot edit past runs).
- TX-01..TX-07 enforced (no leverage, no shorting, T+2 settlement, 0% cash interest).
- Real Shariah watchlist freshness checked (90 days); expired statuses freeze new buys.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from math import exp, sin, sqrt
from pathlib import Path
from statistics import mean, stdev
from typing import Any, Callable

from .analysis import ANCHORS, age, factor_score, max_dd, must_dict
from .data import DataError, canonical, day, dec, digest, iso_time, now, strict_json
from .live_market import default_http_get, fetch_eur_usd_fx, fetch_instrument_eod
from .strategy import (
    BASE_CURRENCY,
    INITIAL_CAPITAL_EUR,
    MONTHLY_CONTRIBUTION_EUR,
    ONE,
    PROFILES as BASE_PROFILES,
    ZERO,
    Account,
    CostModel,
    Lot,
    Position,
    buy_cost_eur,
    fmt_dec,
    max_affordable_whole_shares,
    q_eur,
    q_fee,
    sell_proceeds_eur,
)

VERSION = "0.9.0"
POLICY_ID = "HQ-LIVE-PAPER-0.9.0"
TARGET_VALIDATION_MONTHS = 24  # Target: 2026 -> 2029 multi-year unknown-future burn-in
DEFAULT_SHARIAH_MAX_AGE_DAYS = 90
MAX_PRICE_AGE_DAYS = 10

# 6 parallel independent virtual EUR portfolios ("plein de simulations et essais")
LAB_PROFILES: dict[str, dict[str, Any]] = {
    "PRUDENT": {
        **BASE_PROFILES["PRUDENT"],
        "description": "Défensif (70% ETF / 30% actions, 20% cash minimum, priorité stabilité)",
    },
    "EQUILIBRE": {
        **BASE_PROFILES["EQUILIBRE"],
        "description": "Équilibré (45% ETF / 55% actions, 10% cash minimum, multi-horizons)",
    },
    "DYNAMIQUE": {
        **BASE_PROFILES["DYNAMIQUE"],
        "description": "Dynamique (20% ETF / 80% actions, 5% cash minimum, priorité tendance)",
    },
    "LAB_MOMENTUM": {
        "name": "Labo Momentum",
        "kind": "ACTIVE",
        "description": "Essai labo : privilégie les tendances 1–3 mois (sans scalping, 10% cash min)",
        "horizon_weights_pct": {"long": 10, "medium": 35, "short": 55},
        "min_cash_reserve_pct": Decimal("0.10"),
        "target_etf_pct": Decimal("0.15"),
        "target_stock_pct": Decimal("0.85"),
        "max_position_pct_stock": Decimal("0.25"),
        "max_position_pct_etf": Decimal("0.25"),
        "max_sector_pct": Decimal("0.50"),
        "min_score_to_buy": Decimal("62.00"),
        "max_etf_positions": 1,
        "max_stock_positions": 6,
        "rebalance_drift_pct": Decimal("0.07"),
        "drawdown_pause_pct": Decimal("0.18"),
        "stop_review_pct": Decimal("-0.20"),
    },
    "LAB_QUALITE_DEFENSIF": {
        "name": "Labo Qualité & Faible Risque",
        "kind": "ACTIVE",
        "description": "Essai labo : privilégie faible volatilité et baisse limitée (15% cash min)",
        "horizon_weights_pct": {"long": 85, "medium": 15, "short": 0},
        "min_cash_reserve_pct": Decimal("0.15"),
        "target_etf_pct": Decimal("0.40"),
        "target_stock_pct": Decimal("0.60"),
        "max_position_pct_stock": Decimal("0.20"),
        "max_position_pct_etf": Decimal("0.35"),
        "max_sector_pct": Decimal("0.30"),
        "min_score_to_buy": Decimal("65.00"),
        "max_etf_positions": 2,
        "max_stock_positions": 6,
        "rebalance_drift_pct": Decimal("0.08"),
        "drawdown_pause_pct": Decimal("0.12"),
        "stop_review_pct": Decimal("-0.15"),
    },
    "BENCHMARK_PASSIF": {
        **BASE_PROFILES["BENCHMARK_PASSIF"],
        "description": "Juge de paix : 100% ETF islamique passif, mêmes apports 1 000 € + 250 €/mois",
    },
}

PROFILE_ORDER = (
    "PRUDENT",
    "EQUILIBRE",
    "DYNAMIQUE",
    "LAB_MOMENTUM",
    "LAB_QUALITE_DEFENSIF",
    "BENCHMARK_PASSIF",
)

LIVE_SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS lp_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lp_accounts(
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
CREATE TABLE IF NOT EXISTS lp_lots(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id TEXT NOT NULL REFERENCES lp_accounts(profile_id),
    instrument_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    sector TEXT NOT NULL,
    qty INTEGER NOT NULL,
    acquired_on TEXT NOT NULL,
    settles_on TEXT NOT NULL,
    unit_cost_eur TEXT NOT NULL,
    pos_total_cost_eur TEXT NOT NULL
);
-- Append-only forward history tables (cannot rewrite past performance!)
CREATE TABLE IF NOT EXISTS lp_runs(
    run_id TEXT PRIMARY KEY,
    run_num INTEGER NOT NULL,
    run_day TEXT UNIQUE NOT NULL,
    as_of TEXT NOT NULL,
    data_source_mode TEXT NOT NULL,
    status TEXT NOT NULL,
    contribution_eur TEXT NOT NULL,
    eur_usd TEXT,
    fx_session TEXT,
    fx_provider TEXT,
    detail TEXT NOT NULL,
    executed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lp_market_quotes(
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES lp_runs(run_id),
    instrument_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    session_on TEXT NOT NULL,
    close_usd TEXT NOT NULL,
    shariah_status TEXT NOT NULL,
    score_long REAL,
    score_medium REAL,
    score_short REAL,
    detail_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lp_ledger(
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES lp_runs(run_id),
    profile_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    entry_type TEXT NOT NULL,
    as_of TEXT NOT NULL,
    entry_json TEXT NOT NULL,
    entry_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lp_snapshots(
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES lp_runs(run_id),
    profile_id TEXT NOT NULL,
    run_day TEXT NOT NULL,
    as_of TEXT NOT NULL,
    equity_eur TEXT NOT NULL,
    cash_eur TEXT NOT NULL,
    net_equity_after_purif_eur TEXT NOT NULL,
    snapshot_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lp_alerts(
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES lp_runs(run_id),
    profile_id TEXT NOT NULL,
    as_of TEXT NOT NULL,
    code TEXT NOT NULL,
    alert_json TEXT NOT NULL
);
"""

APPEND_ONLY_LP_TABLES = ("lp_runs", "lp_market_quotes", "lp_ledger", "lp_snapshots", "lp_alerts")


def connect_lp(path: str | Path) -> sqlite3.Connection:
    c = sqlite3.connect(str(path))
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript(LIVE_SCHEMA)
    for t in APPEND_ONLY_LP_TABLES:
        for verb in ("UPDATE", "DELETE"):
            c.execute(
                f"CREATE TRIGGER IF NOT EXISTS prevent_{verb.lower()}_{t} "
                f"BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT, 'forward paper log append-only'); END"
            )
    c.commit()
    return c


def _make_account(pid: str, cm: CostModel) -> Account:
    if pid not in LAB_PROFILES:
        raise DataError(f"profil labo inconnu: {pid}")
    acc = Account("EQUILIBRE", cm)  # Base init, then attach custom LAB profile
    acc.profile_id = pid
    acc.profile = LAB_PROFILES[pid]
    acc._prev_hash = "GENESIS:" + pid
    return acc


def init_live_paper(
    db_path: str | Path,
    *,
    benchmark_instrument_id: str = "ETF:SPUS",
    cost_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cm = CostModel.from_dict(cost_model)
    with connect_lp(db_path) as c:
        if c.execute("SELECT value FROM lp_meta WHERE key='version'").fetchone() is not None:
            return {"status": "ALREADY_INITIALIZED", "db_path": str(db_path)}
        ts = now()
        meta = {
            "version": VERSION,
            "policy_id": POLICY_ID,
            "mode": "LIVE_PAPER_FORWARD",
            "base_currency": BASE_CURRENCY,
            "benchmark_instrument_id": benchmark_instrument_id,
            "cost_model_json": canonical(cm.to_dict()),
            "kill_switch": "0",
            "kill_switch_reason": "",
            "started_on": ts[:10],
            "last_contribution_month": "",
            "last_run_day": "",
            "runs_completed": "0",
        }
        for k, v in meta.items():
            c.execute("INSERT INTO lp_meta VALUES(?,?)", (k, v))
        for pid in PROFILE_ORDER:
            acc = _make_account(pid, cm)
            c.execute(
                "INSERT INTO lp_accounts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    pid, str(acc.cash_eur), str(acc.total_contributed_eur),
                    str(acc.total_buy_debits_eur), str(acc.total_sell_credits_eur),
                    str(acc.total_commission_eur), str(acc.total_fx_fee_eur),
                    str(acc.realized_pnl_eur), str(acc.purification_accrued_eur),
                    str(acc.peak_equity_eur), str(acc.max_drawdown_pct),
                    acc._seq, acc._prev_hash,
                ),
            )
        c.commit()
    return {
        "status": "INITIALIZED",
        "version": VERSION,
        "mode": "LIVE_PAPER_FORWARD",
        "profiles": list(PROFILE_ORDER),
        "benchmark_instrument_id": benchmark_instrument_id,
        "real_money_at_risk_eur": "0.00",
        "broker_connected": False,
    }


def set_lp_kill_switch(db_path: str | Path, active: bool, reason: str = "") -> dict[str, Any]:
    with connect_lp(db_path) as c:
        if c.execute("SELECT value FROM lp_meta WHERE key='version'").fetchone() is None:
            raise DataError("base paper-trading non initialisée")
        c.execute("UPDATE lp_meta SET value=? WHERE key='kill_switch'", ("1" if active else "0",))
        c.execute("UPDATE lp_meta SET value=? WHERE key='kill_switch_reason'", (reason[:500],))
        c.commit()
    return {"kill_switch": active, "reason": reason, "updated_at": now()}


def load_watchlist(watchlist_path: str | Path) -> dict[str, Any]:
    doc = must_dict(strict_json(Path(watchlist_path).read_bytes()))
    items = doc.get("instruments")
    if not isinstance(items, list) or not items:
        raise DataError("watchlist_shariah.json invalide (liste 'instruments' requise)")
    seen = set()
    for ins in items:
        ins = must_dict(ins)
        iid = ins.get("instrument_id")
        if not isinstance(iid, str) or not iid.strip() or iid in seen:
            raise DataError(f"instrument_id invalide ou dupliqué: {iid}")
        seen.add(iid)
        if ins.get("kind") not in ("STOCK", "ETF"):
            raise DataError(f"type invalide pour {iid}")
        if ins.get("shariah_status") not in ("APPROVED_PAPER", "DOUBTFUL", "BLOCKED"):
            raise DataError(f"shariah_status invalide pour {iid}")
        day(ins.get("verified_on"))
    return doc


def score_real_eod_instrument(ins: dict[str, Any], eod: dict[str, Any], as_of_day: str) -> dict[str, Any]:
    """Transparent deterministic 0-100 multi-horizon score from real EOD adjusted prices + watchlist metadata."""
    bars = eod["bars"]
    latest_session = eod["latest_session"]
    if age(as_of_day, latest_session) > MAX_PRICE_AGE_DAYS:
        raise DataError(f"cours trop ancien ({latest_session}) pour {ins['instrument_id']}")

    adj = [float(b["adj_close"]) for b in bars]
    raw_c = [float(b["close"]) for b in bars]
    vols = [float(b["volume"]) for b in bars]
    n = len(adj)

    mom_s = (adj[-1] / adj[-22] - 1.0) if n > 21 else None
    mom_m = (adj[-1] / adj[-64] - 1.0) if n > 63 else None
    mom_l = (adj[-22] / adj[-253] - 1.0) if n > 252 else (adj[-1] / adj[0] - 1.0 if n > 120 else None)
    vol_63 = stdev([adj[i] / adj[i - 1] - 1.0 for i in range(n - 63, n)]) * sqrt(252) if n > 63 else None
    dd_126 = max_dd(adj[-127:]) if n >= 127 else (max_dd(adj) if n >= 30 else None)
    adv_20 = mean(raw_c[i] * vols[i] for i in range(n - 20, n)) if n >= 20 else None
    ma_50_200 = (mean(adj[-50:]) / mean(adj[-200:]) - 1.0) if n >= 200 else None

    f_ms = factor_score("momentum_short", mom_s)
    f_mm = factor_score("momentum_medium", mom_m)
    f_ml = factor_score("momentum_long", mom_l)
    f_v = factor_score("volatility_63", vol_63)
    f_dd = factor_score("max_drawdown_126", dd_126)
    f_liq = factor_score("average_dollar_volume_20", adv_20)
    stab = mean([f_v, f_dd]) if (f_v is not None and f_dd is not None) else None

    # Optional watchlist ETF cost score (transparency: no fabricated accounting ratios for stocks)
    if ins["kind"] == "ETF":
        exp_r = float(ins.get("expense_ratio", 0.005))
        f_cost = factor_score("expense_ratio", exp_r)
        # Long: 40% stability + 35% cost + 15% mom_l + 10% liquidity
        s_long = round(0.40 * stab + 0.35 * f_cost + 0.15 * f_ml + 0.10 * f_liq, 2) if None not in (stab, f_cost, f_ml, f_liq) else None
        s_med = round(0.30 * stab + 0.20 * f_cost + 0.40 * f_mm + 0.10 * f_liq, 2) if None not in (stab, f_cost, f_mm, f_liq) else None
        s_short = round(0.25 * stab + 0.10 * f_cost + 0.50 * f_ms + 0.15 * f_liq, 2) if None not in (stab, f_cost, f_ms, f_liq) else None
    else:
        # Stock: pure verified market behavior (trend, stability, drawdown, liquidity)
        # No invented financial statement numbers!
        s_long = round(0.55 * stab + 0.30 * f_ml + 0.15 * f_liq, 2) if None not in (stab, f_ml, f_liq) else None
        s_med = round(0.35 * stab + 0.50 * f_mm + 0.15 * f_liq, 2) if None not in (stab, f_mm, f_liq) else None
        s_short = round(0.25 * stab + 0.60 * f_ms + 0.15 * f_liq, 2) if None not in (stab, f_ms, f_liq) else None

    # Check Shariah verification freshness (default 90 days)
    max_age = int(ins.get("max_age_days", DEFAULT_SHARIAH_MAX_AGE_DAYS))
    shariah_age = age(as_of_day, ins["verified_on"])
    raw_status = ins["shariah_status"]
    if raw_status == "BLOCKED":
        eff_status = "BLOCKED"
    elif raw_status == "DOUBTFUL":
        eff_status = "DOUBTFUL"
    elif shariah_age > max_age:
        eff_status = "EXPIRED_REVIEW_REQUIRED"
    else:
        eff_status = "APPROVED_PAPER"

    return {
        "instrument_id": ins["instrument_id"],
        "name": ins.get("name", ins["instrument_id"]),
        "kind": ins["kind"],
        "sector": ins.get("sector", "ETF_BROAD" if ins["kind"] == "ETF" else "GENERAL"),
        "provider": eod["provider"],
        "latest_session": latest_session,
        "latest_close_usd": eod["latest_close"],
        "shariah_raw": raw_status,
        "shariah_effective": eff_status,
        "shariah_verified_on": ins["verified_on"],
        "shariah_age_days": shariah_age,
        "shariah_source": ins.get("source", ""),
        "scores": {"long": s_long, "medium": s_med, "short": s_short},
        "metrics": {
            "mom_21d_pct": None if mom_s is None else round(mom_s * 100.0, 2),
            "mom_63d_pct": None if mom_m is None else round(mom_m * 100.0, 2),
            "mom_252d_pct": None if mom_l is None else round(mom_l * 100.0, 2),
            "vol_63d_pct": None if vol_63 is None else round(vol_63 * 100.0, 2),
            "max_dd_126d_pct": None if dd_126 is None else round(dd_126 * 100.0, 2),
            "ma_50_200_pct": None if ma_50_200 is None else round(ma_50_200 * 100.0, 2),
        },
    }


def _composite(scores: dict[str, float | None], weights: dict[str, int]) -> Decimal | None:
    total = ZERO
    for h, w in weights.items():
        if w == 0:
            continue
        sc = scores.get(h)
        if sc is None:
            return None
        total += Decimal(str(sc)) * Decimal(w) / Decimal("100")
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _load_lp_accounts(c: sqlite3.Connection, cm: CostModel) -> dict[str, Account]:
    out: dict[str, Account] = {}
    for r in c.execute("SELECT * FROM lp_accounts").fetchall():
        pid = r["profile_id"]
        acc = _make_account(pid, cm)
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
        for lr in c.execute("SELECT * FROM lp_lots WHERE profile_id=? ORDER BY id", (pid,)).fetchall():
            iid = lr["instrument_id"]
            if iid not in acc.positions:
                acc.positions[iid] = Position(
                    instrument_id=iid, kind=lr["kind"], sector=lr["sector"],
                    total_cost_eur=Decimal(lr["pos_total_cost_eur"]),
                )
            acc.positions[iid].lots.append(
                Lot(qty=int(lr["qty"]), acquired_on=lr["acquired_on"], settles_on=lr["settles_on"], unit_cost_eur=Decimal(lr["unit_cost_eur"]))
            )
        acc.assert_invariants()
        out[pid] = acc
    return out


def _save_lp_account(c: sqlite3.Connection, acc: Account, run_id: str, run_day: str, as_of: str, snap: dict[str, Any]) -> None:
    acc.assert_invariants()
    c.execute(
        """UPDATE lp_accounts SET
            cash_eur=?, total_contributed_eur=?, total_buy_debits_eur=?,
            total_sell_credits_eur=?, total_commission_eur=?, total_fx_fee_eur=?,
            realized_pnl_eur=?, purification_accrued_eur=?, peak_equity_eur=?,
            max_drawdown_pct=?, seq=?, prev_hash=?
           WHERE profile_id=?""",
        (
            str(acc.cash_eur), str(acc.total_contributed_eur), str(acc.total_buy_debits_eur),
            str(acc.total_sell_credits_eur), str(acc.total_commission_eur), str(acc.total_fx_fee_eur),
            str(acc.realized_pnl_eur), str(acc.purification_accrued_eur), str(acc.peak_equity_eur),
            str(acc.max_drawdown_pct), acc._seq, acc._prev_hash, acc.profile_id,
        ),
    )
    c.execute("DELETE FROM lp_lots WHERE profile_id=?", (acc.profile_id,))
    for iid in sorted(acc.positions):
        pos = acc.positions[iid]
        for lot in pos.lots:
            c.execute(
                "INSERT INTO lp_lots(profile_id,instrument_id,kind,sector,qty,acquired_on,settles_on,unit_cost_eur,pos_total_cost_eur) VALUES(?,?,?,?,?,?,?,?,?)",
                (acc.profile_id, pos.instrument_id, pos.kind, pos.sector, lot.qty, lot.acquired_on, lot.settles_on, str(lot.unit_cost_eur), str(pos.total_cost_eur)),
            )
    for entry in acc.ledger:
        eid = digest([run_id, acc.profile_id, entry["seq"], entry["entry_sha256"]])
        c.execute(
            "INSERT INTO lp_ledger VALUES(?,?,?,?,?,?,?,?)",
            (eid, run_id, acc.profile_id, entry["seq"], entry["type"], entry["as_of"], canonical(entry), entry["entry_sha256"]),
        )
    sid = digest([run_id, acc.profile_id, "SNAP"])
    c.execute(
        "INSERT INTO lp_snapshots VALUES(?,?,?,?,?,?,?,?,?)",
        (sid, run_id, acc.profile_id, run_day, as_of, snap["equity_eur"], snap["cash_eur"], snap["net_equity_after_purification_eur"], canonical(snap)),
    )
    for idx_a, alert in enumerate(acc.alerts):
        aid = digest([run_id, acc.profile_id, "ALERT", idx_a, alert])
        c.execute("INSERT INTO lp_alerts VALUES(?,?,?,?,?,?)", (aid, run_id, acc.profile_id, as_of, alert["code"], canonical(alert)))


def _step_account_forward(
    acc: Account,
    benchmark_id: str,
    scored_map: dict[str, dict[str, Any]],
    prices_usd: dict[str, Decimal],
    eur_usd: Decimal,
    as_of: str,
) -> None:
    step_day = as_of[:10]
    profile = acc.profile

    # 1) Mandatory Shariah compliance exits & reviews
    for iid in sorted(list(acc.positions)):
        pos = acc.positions[iid]
        info = scored_map.get(iid)
        st = "BLOCKED" if info is None else info["shariah_effective"]
        price = prices_usd[iid]
        if st == "BLOCKED":
            settled = pos.settled_qty(step_day)
            unsettled = pos.unsettled_qty(step_day)
            if settled > 0:
                acc.sell(
                    instrument_id=iid, qty=settled, price_usd=price, eur_usd=eur_usd,
                    as_of=as_of, entry_type="SELL_COMPLIANCE_EXIT",
                    reason="SORTIE_OBLIGATOIRE_NON_CONFORME_HALAL",
                )
            if unsettled > 0:
                acc.alerts.append({"as_of": as_of, "code": "TX03_SORTIE_HALAL_ATTENTE_REGLEMENT", "instrument_id": iid, "qty": unsettled})
            continue
        if st in ("DOUBTFUL", "EXPIRED_REVIEW_REQUIRED"):
            acc.alerts.append({"as_of": as_of, "code": f"REVUE_HALAL_REQUISE:{st}", "instrument_id": iid, "qty": pos.qty})
            continue
        stop_pct = profile.get("stop_review_pct")
        if stop_pct is not None and pos.total_cost_eur > ZERO:
            val = pos.market_value_eur(price, eur_usd)
            pnl_pct = (val - pos.total_cost_eur) / pos.total_cost_eur
            if pnl_pct <= stop_pct:
                acc.alerts.append({"as_of": as_of, "code": "ALERTE_BAISSE_POSITION", "instrument_id": iid, "pnl_pct": fmt_dec(pnl_pct * Decimal("100"))})

    # 2) Passive benchmark deployment
    if profile["kind"] == "PASSIVE_BENCHMARK":
        info = scored_map.get(benchmark_id)
        if info and info["shariah_effective"] == "APPROVED_PAPER" and benchmark_id in prices_usd:
            qty = max_affordable_whole_shares(acc.cash_eur, prices_usd[benchmark_id], eur_usd, acc.costs)
            if qty > 0:
                acc.buy(
                    instrument_id=benchmark_id, kind="ETF", sector=info["sector"], qty=qty,
                    price_usd=prices_usd[benchmark_id], eur_usd=eur_usd, as_of=as_of,
                    reason="REPERE_PASSIF_DEPLOIEMENT_MENSUEL",
                )
        elif info:
            acc.alerts.append({"as_of": as_of, "code": f"BENCHMARK_BLOQUE_HALAL:{info['shariah_effective']}", "instrument_id": benchmark_id})
        return

    # 3) Active portfolio overweight trim (rebalancing)
    eq = acc.equity_eur(prices_usd, eur_usd)
    if eq <= ZERO:
        return
    drift = profile.get("rebalance_drift_pct")
    if drift is not None:
        for iid in sorted(list(acc.positions)):
            pos = acc.positions[iid]
            info = scored_map.get(iid)
            if not info or info["shariah_effective"] != "APPROVED_PAPER":
                continue
            cap_pct = profile["max_position_pct_etf"] if pos.kind == "ETF" else profile["max_position_pct_stock"]
            price = prices_usd[iid]
            val = pos.market_value_eur(price, eur_usd)
            if val / eq <= cap_pct + drift:
                continue
            desired_sell = int((val - cap_pct * eq) / (price / eur_usd))
            sell_qty = min(desired_sell, pos.settled_qty(step_day))
            if sell_qty > 0 and sell_proceeds_eur(sell_qty, price, eur_usd, acc.costs)["net_credit_eur"] > ZERO:
                acc.sell(instrument_id=iid, qty=sell_qty, price_usd=price, eur_usd=eur_usd, as_of=as_of, entry_type="SELL", reason="REEQUILIBRAGE_PLAFOND_LIGNE")

    # 4) Active score-based allocation (strictly APPROVED_PAPER only!)
    eq = acc.equity_eur(prices_usd, eur_usd)
    dd = acc.update_drawdown(eq)
    stock_paused = profile.get("drawdown_pause_pct") is not None and dd >= profile["drawdown_pause_pct"]
    if stock_paused:
        acc.alerts.append({"as_of": as_of, "code": "PAUSE_ACHAT_ACTIONS_DRAWDOWN", "drawdown_pct": fmt_dec(dd * Decimal("100"))})

    if acc.cash_eur - q_fee(eq * profile["min_cash_reserve_pct"]) <= ZERO:
        return

    candidates: dict[str, list[tuple[Decimal, str]]] = {"ETF": [], "STOCK": []}
    for iid, info in scored_map.items():
        if info["shariah_effective"] != "APPROVED_PAPER" or iid not in prices_usd:
            continue
        sc = _composite(info["scores"], profile["horizon_weights_pct"])
        if sc is None or sc < profile["min_score_to_buy"]:
            continue
        candidates[info["kind"]].append((sc, iid))
    for k in candidates:
        candidates[k].sort(key=lambda x: (-x[0], x[1]))

    inv_target = eq * (ONE - profile["min_cash_reserve_pct"])
    bucket_targets = {"ETF": inv_target * profile["target_etf_pct"], "STOCK": inv_target * profile["target_stock_pct"]}

    for bucket in ("ETF", "STOCK"):
        if bucket == "STOCK" and stock_paused:
            continue
        max_n = profile["max_etf_positions"] if bucket == "ETF" else profile["max_stock_positions"]
        cap_pct = profile["max_position_pct_etf"] if bucket == "ETF" else profile["max_position_pct_stock"]
        held = {iid for iid, p in acc.positions.items() if p.kind == bucket}
        selected = []
        for sc, iid in candidates[bucket]:
            if iid in held or len(held | {x[1] for x in selected}) < max_n:
                selected.append((sc, iid))
            if len(selected) >= max_n:
                break
        if not selected:
            continue
        score_sum = sum((sc for sc, _ in selected), ZERO)
        for sc, iid in selected:
            eq_now = acc.equity_eur(prices_usd, eur_usd)
            avail = acc.cash_eur - q_fee(eq_now * profile["min_cash_reserve_pct"])
            if avail <= ZERO:
                break
            price = prices_usd[iid]
            sector = scored_map[iid]["sector"]
            cur_val = acc.positions[iid].market_value_eur(price, eur_usd) if iid in acc.positions else ZERO
            pos_room = q_eur(eq_now * cap_pct) - cur_val
            if pos_room <= ZERO:
                continue
            sec_room = pos_room
            if bucket == "STOCK":
                sec_room = q_eur(eq_now * profile["max_sector_pct"]) - acc.sector_value_eur(sector, prices_usd, eur_usd)
                if sec_room <= ZERO:
                    continue
            gap = bucket_targets[bucket] * (sc / score_sum) - cur_val
            cur_b = sum((p.market_value_eur(prices_usd[k], eur_usd) for k, p in acc.positions.items() if p.kind == bucket), ZERO)
            rem_b = bucket_targets[bucket] - cur_b
            budget = min(avail, pos_room, sec_room, gap, rem_b)
            if budget <= ZERO:
                continue
            qty = max_affordable_whole_shares(budget, price, eur_usd, acc.costs)
            while qty > 0:
                q = buy_cost_eur(qty, price, eur_usd, acc.costs)
                add_val = q_eur((price * Decimal(qty)) / eur_usd)
                post_eq = eq_now - (q["total_debit_eur"] - add_val)
                post_cash = acc.cash_eur - q["total_debit_eur"]
                ok_cash = post_cash >= q_fee(post_eq * profile["min_cash_reserve_pct"])
                ok_pos = post_eq > ZERO and ((cur_val + add_val) / post_eq) <= cap_pct
                ok_sec = True if bucket == "ETF" else (post_eq > ZERO and ((acc.sector_value_eur(sector, prices_usd, eur_usd) + add_val) / post_eq) <= profile["max_sector_pct"])
                if ok_cash and ok_pos and ok_sec:
                    break
                qty -= 1
            if qty <= 0:
                continue
            if buy_cost_eur(qty, price, eur_usd, acc.costs)["notional_eur"] < acc.costs.min_order_notional_eur:
                continue
            acc.buy(
                instrument_id=iid, kind=bucket, sector=sector, qty=qty,
                price_usd=price, eur_usd=eur_usd, as_of=as_of,
                reason=f"ACHAT_SCORE_{fmt_dec(sc)}",
            )


def _offline_demo_quotes(watchlist: dict[str, Any], as_of_day: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Deterministic offline EOD generator for zero-internet smoke-testing only (explicitly tagged)."""
    end_d = date.fromisoformat(as_of_day) - timedelta(days=1)
    sessions = []
    d = end_d
    while len(sessions) < 270:
        if d.weekday() < 5:
            sessions.append(d.isoformat())
        d -= timedelta(days=1)
    sessions.reverse()
    fx = {"pair": "EUR/USD", "session": sessions[-1], "rate": "1.088000", "provider": "OFFLINE_DEMO_FX"}
    quotes = {}
    for idx, ins in enumerate(watchlist["instruments"]):
        p0 = float(ins.get("demo_base_price", 42.0 + idx * 6.5))
        drift = 0.00035 + (idx % 4) * 0.00012
        noise = 0.006 + (idx % 3) * 0.003
        val = p0
        bars = []
        for j, s in enumerate(sessions):
            val *= exp(drift + noise * sin(j * 1.13 + idx * 0.9))
            bars.append({"session": s, "close": format(val, ".6f"), "adj_close": format(val, ".6f"), "volume": 650000 + idx * 50000})
        quotes[ins["instrument_id"]] = {
            "symbol": ins["yahoo_symbol"],
            "provider": "OFFLINE_DEMO_EOD",
            "currency": "USD",
            "bars": bars,
            "latest_session": sessions[-1],
            "latest_close": bars[-1]["close"],
        }
    return fx, quotes


def run_daily_paper_cycle(
    db_path: str | Path,
    watchlist_path: str | Path,
    *,
    as_of_day: str | None = None,
    offline_demo: bool = False,
    http_get: Callable[[str], bytes] = default_http_get,
) -> dict[str, Any]:
    """Execute one daily forward paper-trading cycle on real EOD prices (idempotent per day)."""
    watchlist = load_watchlist(watchlist_path)
    run_day = day(as_of_day) if as_of_day else datetime.now(timezone.utc).date().isoformat()
    as_of = run_day + "T21:30:00+00:00"
    source_mode = "OFFLINE_DEMO_TEST" if offline_demo else "REAL_MARKET_EOD_PAPER"

    # Auto-initialize DB if it does not exist yet
    if not Path(db_path).exists():
        init_live_paper(db_path, benchmark_instrument_id=watchlist.get("benchmark_instrument_id", "ETF:SPUS"))

    with connect_lp(db_path) as c:
        meta = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM lp_meta").fetchall()}
        existing = c.execute("SELECT run_id, status FROM lp_runs WHERE run_day=?", (run_day,)).fetchone()
        if existing is not None:
            return {
                "status": "ALREADY_UPDATED_TODAY",
                "run_day": run_day,
                "run_id": existing["run_id"],
                "previous_status": existing["status"],
                "real_money_at_risk_eur": "0.00",
            }
        if meta["last_run_day"] and run_day <= meta["last_run_day"]:
            raise DataError(f"date non croissante: {run_day} <= {meta['last_run_day']}")

        next_num = int(meta["runs_completed"]) + 1
        run_id = digest([run_day, next_num, source_mode])
        ts = now()

        if meta["kill_switch"] == "1":
            reason = meta["kill_switch_reason"] or "kill_switch_actif"
            c.execute(
                "INSERT INTO lp_runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, next_num, run_day, as_of, source_mode, "PAUSED_KILL_SWITCH", "0.00", None, None, None, reason, ts),
            )
            c.execute("UPDATE lp_meta SET value=? WHERE key='last_run_day'", (run_day,))
            c.execute("UPDATE lp_meta SET value=? WHERE key='runs_completed'", (str(next_num),))
            c.commit()
            return {"status": "PAUSED_KILL_SWITCH", "run_day": run_day, "reason": reason, "trades_executed": 0}

        # 1) Fetch real FX & real EOD prices (or offline demo)
        if offline_demo:
            fx_info, eod_map = _offline_demo_quotes(watchlist, run_day)
            fetch_errors = []
        else:
            fx_info = fetch_eur_usd_fx(as_of_day=run_day, http_get=http_get)
            eod_map = {}
            fetch_errors = []
            for ins in watchlist["instruments"]:
                try:
                    eod_map[ins["instrument_id"]] = fetch_instrument_eod(
                        yahoo_symbol=ins["yahoo_symbol"],
                        stooq_symbol=ins.get("stooq_symbol"),
                        expected_currency=ins.get("currency", "USD"),
                        as_of_day=run_day,
                        http_get=http_get,
                    )
                except DataError as exc:
                    fetch_errors.append({"instrument_id": ins["instrument_id"], "error": str(exc)})

        eur_usd = dec(fx_info["rate"])
        scored_map: dict[str, dict[str, Any]] = {}
        prices_usd: dict[str, Decimal] = {}
        for ins in watchlist["instruments"]:
            iid = ins["instrument_id"]
            if iid not in eod_map:
                continue
            try:
                sc = score_real_eod_instrument(ins, eod_map[iid], run_day)
                scored_map[iid] = sc
                prices_usd[iid] = dec(sc["latest_close_usd"])
            except DataError as exc:
                fetch_errors.append({"instrument_id": iid, "error": str(exc)})

        if not prices_usd:
            raise DataError(f"aucun cours réel exploitable récupéré le {run_day} ({fetch_errors[:3]})")

        cm = CostModel.from_dict(json.loads(meta["cost_model_json"]))
        accounts = _load_lp_accounts(c, cm)

        # Ensure every currently held position has a valid valuation price (carry-over check fails closed!)
        for acc in accounts.values():
            for held_id in acc.positions:
                if held_id not in prices_usd:
                    raise DataError(f"cours du jour manquant pour une position détenue ({held_id}) : cycle annulé par sécurité")

        # Automated virtual DCA: 1 000 EUR on Day 1, then 250 EUR once per new YYYY-MM month
        ym = run_day[:7]
        last_m = meta["last_contribution_month"]
        if not last_m:
            contrib = INITIAL_CAPITAL_EUR
            contrib_reason = "CAPITAL_INITIAL_FICTIF"
        elif ym > last_m:
            contrib = MONTHLY_CONTRIBUTION_EUR
            contrib_reason = "APPORT_MENSUEL_FICTIF"
        else:
            contrib = ZERO
            contrib_reason = "SANS_APPORT"

        c.execute(
            "INSERT INTO lp_runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, next_num, run_day, as_of, source_mode, "EXECUTED", fmt_dec(contrib), fx_info["rate"], fx_info["session"], fx_info["provider"], f"quotes={len(scored_map)}, errors={len(fetch_errors)}", ts),
        )
        for iid, info in scored_map.items():
            qid = digest([run_id, iid])
            c.execute(
                "INSERT INTO lp_market_quotes VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (qid, run_id, iid, info["provider"], info["latest_session"], info["latest_close_usd"], info["shariah_effective"], info["scores"]["long"], info["scores"]["medium"], info["scores"]["short"], canonical(info)),
            )

        benchmark_id = meta["benchmark_instrument_id"]
        total_trades = 0
        snaps = {}
        for pid in PROFILE_ORDER:
            acc = accounts[pid]
            if contrib > ZERO:
                acc.deposit(contrib, as_of, contrib_reason)
            _step_account_forward(acc, benchmark_id, scored_map, prices_usd, eur_usd, as_of)
            snap = acc.snapshot(prices_usd, eur_usd, as_of)
            snaps[pid] = snap
            total_trades += sum(1 for e in acc.ledger if e["type"] in ("BUY", "SELL", "SELL_COMPLIANCE_EXIT"))
            _save_lp_account(c, acc, run_id, run_day, as_of, snap)

        if contrib > ZERO:
            c.execute("UPDATE lp_meta SET value=? WHERE key='last_contribution_month'", (ym,))
        c.execute("UPDATE lp_meta SET value=? WHERE key='last_run_day'", (run_day,))
        c.execute("UPDATE lp_meta SET value=? WHERE key='runs_completed'", (str(next_num),))
        c.commit()

    return {
        "status": "EXECUTED",
        "run_id": run_id,
        "run_num": next_num,
        "run_day": run_day,
        "data_source_mode": source_mode,
        "eur_usd": fx_info["rate"],
        "fx_provider": fx_info["provider"],
        "contribution_eur": fmt_dec(contrib),
        "quotes_fetched": len(scored_map),
        "fetch_errors": fetch_errors,
        "trades_executed": total_trades,
        "snapshots": {pid: {"net_eur": s["net_equity_after_purification_eur"], "cash_eur": s["cash_eur"], "pnl_eur": s["total_pnl_eur"]} for pid, s in snaps.items()},
        "real_money_at_risk_eur": "0.00",
        "broker_connected": False,
    }


def build_report_data(db_path: str | Path) -> dict[str, Any]:
    """Extract complete dashboard & 2029 reliability scorecard state from SQLite."""
    with connect_lp(db_path) as c:
        meta = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM lp_meta").fetchall()}
        if not meta:
            raise DataError("base paper-trading vide")
        runs = [dict(r) for r in c.execute("SELECT * FROM lp_runs ORDER BY run_num ASC").fetchall()]
        exec_runs = [r for r in runs if r["status"] == "EXECUTED"]
        real_runs = [r for r in exec_runs if r["data_source_mode"] == "REAL_MARKET_EOD_PAPER"]

        # Series by day
        series = []
        for r in exec_runs:
            row = {"run_num": r["run_num"], "date": r["run_day"], "contrib": float(Decimal(r["contribution_eur"])), "fx": float(Decimal(r["eur_usd"])) if r["eur_usd"] else None, "mode": r["data_source_mode"]}
            for s in c.execute("SELECT profile_id, net_equity_after_purif_eur, cash_eur FROM lp_snapshots WHERE run_id=?", (r["run_id"],)).fetchall():
                row[s["profile_id"]] = float(Decimal(s["net_equity_after_purif_eur"]))
                row["cash_" + s["profile_id"]] = float(Decimal(s["cash_eur"]))
            series.append(row)

        # Latest snapshots per profile
        accounts = {}
        for pid in PROFILE_ORDER:
            srow = c.execute("SELECT snapshot_json FROM lp_snapshots WHERE profile_id=? ORDER BY run_day DESC LIMIT 1", (pid,)).fetchone()
            trades_cnt = c.execute("SELECT COUNT(*) FROM lp_ledger WHERE profile_id=? AND entry_type IN ('BUY','SELL','SELL_COMPLIANCE_EXIT')", (pid,)).fetchone()[0]
            exits_cnt = c.execute("SELECT COUNT(*) FROM lp_ledger WHERE profile_id=? AND entry_type='SELL_COMPLIANCE_EXIT'", (pid,)).fetchone()[0]
            accounts[pid] = {
                "profile_id": pid,
                "name": LAB_PROFILES[pid]["name"],
                "description": LAB_PROFILES[pid]["description"],
                "trades_count": trades_cnt,
                "compliance_exits_count": exits_cnt,
                "snapshot": json.loads(srow["snapshot_json"]) if srow else None,
            }

        # Latest quotes
        latest_quotes = []
        if exec_runs:
            last_rid = exec_runs[-1]["run_id"]
            for qr in c.execute("SELECT detail_json FROM lp_market_quotes WHERE run_id=? ORDER BY instrument_id", (last_rid,)).fetchall():
                latest_quotes.append(json.loads(qr["detail_json"]))

        # Recent ledger events (last 60)
        recent_events = []
        for er in c.execute("SELECT profile_id, entry_type, as_of, entry_json FROM lp_ledger ORDER BY rowid DESC LIMIT 60").fetchall():
            rec = json.loads(er["entry_json"])
            recent_events.append(rec)

        recent_alerts = []
        for ar in c.execute("SELECT profile_id, as_of, code, alert_json FROM lp_alerts ORDER BY rowid DESC LIMIT 40").fetchall():
            recent_alerts.append({"profile_id": ar["profile_id"], "as_of": ar["as_of"], "code": ar["code"], "detail": json.loads(ar["alert_json"])})

        # 2029 reliability scorecard
        months_observed = len({r["run_day"][:7] for r in real_runs})
        bench_snap = accounts["BENCHMARK_PASSIF"]["snapshot"]
        bench_net = Decimal(bench_snap["net_equity_after_purification_eur"]) if bench_snap else ZERO
        best_active = None
        for pid in PROFILE_ORDER:
            if pid == "BENCHMARK_PASSIF" or accounts[pid]["snapshot"] is None:
                continue
            net = Decimal(accounts[pid]["snapshot"]["net_equity_after_purification_eur"])
            if best_active is None or net > best_active[1]:
                best_active = (pid, net)

        scorecard_2029 = {
            "target_year": 2029,
            "target_months_min": TARGET_VALIDATION_MONTHS,
            "real_market_days_observed": len(real_runs),
            "real_market_months_observed": months_observed,
            "demo_days_observed": len(exec_runs) - len(real_runs),
            "progress_pct": min(100.0, round(100.0 * months_observed / TARGET_VALIDATION_MONTHS, 1)),
            "best_active_profile": best_active[0] if best_active else None,
            "best_active_vs_benchmark_eur": fmt_dec(best_active[1] - bench_net) if (best_active and bench_snap) else "0.00",
            "ready_for_real_money": False,
            "verdict": "EN COURS D'OBSERVATION SUR L'INCONNU (0 € réel — ne pas investir avant bilan 2028/2029)",
        }

        return {
            "version": VERSION,
            "generated_at": now(),
            "meta": meta,
            "kill_switch": meta.get("kill_switch") == "1",
            "runs_count": len(exec_runs),
            "last_run": exec_runs[-1] if exec_runs else None,
            "scorecard_2029": scorecard_2029,
            "series": series,
            "accounts": accounts,
            "latest_quotes": latest_quotes,
            "recent_events": recent_events,
            "recent_alerts": recent_alerts,
            "real_money_at_risk_eur": "0.00",
            "broker_connected": False,
        }
