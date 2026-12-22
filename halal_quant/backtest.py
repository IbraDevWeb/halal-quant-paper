"""Phase 6: deterministic historical backtesting & evaluation engine.

Computes cashflow-adjusted TWRR, MWRR/XIRR, zero-risk-free-rate Sharpe/Sortino
(no interest-bearing benchmark rate), Calmar, drawdown duration, turnover,
cost drag, purification drag, walk-forward In-Sample / Out-of-Sample splits,
and cost-sensitivity stress tests.

Strictly restricted to isolated FIXTURE datasets until licensed point-in-time
real market series, FX, corporate actions, and Shariah histories are qualified.
"""
from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean, stdev
from typing import Any

from .analysis import must_dict
from .data import DataError, digest, iso_time
from .strategy import (
    POLICY_ID as STRATEGY_POLICY_ID,
    CostModel,
    fmt_dec,
    real_strategy_audit,
    simulate_scenario,
)

VERSION = "0.6.0"
POLICY_ID = "HQ-BACKTEST-0.6.0"
PERIODS_PER_YEAR = 12  # Monthly evaluation cadence for standard DCA schedule


def _xirr(cashflows: list[tuple[date, float]]) -> float | None:
    """Annualized money-weighted internal rate of return via deterministic bisection."""
    if len(cashflows) < 2:
        return None
    if not (any(cf < 0 for _, cf in cashflows) and any(cf > 0 for _, cf in cashflows)):
        return None
    t0 = cashflows[0][0]
    days = [(d - t0).days / 365.25 for d, _ in cashflows]
    if max(days) <= 0:
        return None

    def npv(rate: float) -> float:
        total = 0.0
        for t, cf in zip(days, (c for _, c in cashflows)):
            total += cf / ((1.0 + rate) ** t)
        return total

    lo, hi = -0.95, 5.0
    f_lo, f_hi = npv(lo), npv(hi)
    if not (isfinite(f_lo) and isfinite(f_hi)) or f_lo * f_hi > 0:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < 1e-9 or (hi - lo) < 1e-9:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2.0


def _period_twrr_returns(history: list[dict[str, Any]], steps_summary: list[dict[str, Any]], *, net_of_purification: bool = False, initial_equity: float = 0.0) -> list[float]:
    """Compute cashflow-adjusted periodic returns r_t = E_t / (E_{t-1} + C_t) - 1."""
    if not history:
        return []
    key = "net_equity_after_purification_eur" if net_of_purification else "equity_eur"
    returns: list[float] = []
    prev_eq = initial_equity
    for idx, snap in enumerate(history):
        c_t = float(Decimal(steps_summary[idx]["contribution_eur"]))
        eq_t = float(Decimal(snap[key]))
        denom = prev_eq + c_t
        if denom > 0:
            returns.append(eq_t / denom - 1.0)
        prev_eq = eq_t
    return returns


def _twrr_metrics(returns: list[float], total_days: int) -> dict[str, float | None]:
    if not returns:
        return {"cumulative_twrr_pct": None, "cagr_twrr_pct": None, "annualized_vol_pct": None, "sharpe_rf0": None, "sortino_rf0": None, "win_rate_pct": None}
    nav = 1.0
    for r in returns:
        nav *= (1.0 + r)
    cum = nav - 1.0
    years = total_days / 365.25 if total_days > 0 else len(returns) / PERIODS_PER_YEAR
    cagr = (nav ** (1.0 / years) - 1.0) if (years > 0 and nav > 0) else None
    ann_vol = stdev(returns) * sqrt(PERIODS_PER_YEAR) if len(returns) >= 2 else None
    # Rf = 0.0 explicitly (no interest-bearing risk-free rate in Islamic quantitative finance)
    sharpe = (mean(returns) * PERIODS_PER_YEAR) / ann_vol if (ann_vol is not None and ann_vol > 0) else None
    neg = [r for r in returns if r < 0]
    down_dev = sqrt(sum(r * r for r in neg) / len(returns)) * sqrt(PERIODS_PER_YEAR) if returns else 0.0
    sortino = (mean(returns) * PERIODS_PER_YEAR) / down_dev if down_dev > 0 else None
    win_rate = 100.0 * sum(1 for r in returns if r > 0) / len(returns)
    return {
        "cumulative_twrr_pct": round(cum * 100.0, 2),
        "cagr_twrr_pct": None if cagr is None else round(cagr * 100.0, 2),
        "annualized_vol_pct": None if ann_vol is None else round(ann_vol * 100.0, 2),
        "sharpe_rf0": None if sharpe is None else round(sharpe, 3),
        "sortino_rf0": None if sortino is None else round(sortino, 3),
        "win_rate_pct": round(win_rate, 2),
    }


def _drawdown_stats(returns: list[float]) -> dict[str, Any]:
    """Max drawdown and longest underwater streak on the cashflow-adjusted TWRR NAV curve."""
    nav = 1.0
    peak = 1.0
    max_dd = 0.0
    underwater = 0
    max_underwater = 0
    for r in returns:
        nav *= (1.0 + r)
        if nav >= peak:
            peak = nav
            underwater = 0
        else:
            dd = 1.0 - nav / peak
            max_dd = max(max_dd, dd)
            underwater += 1
            max_underwater = max(max_underwater, underwater)
    return {
        "twrr_max_drawdown_pct": round(max_dd * 100.0, 2),
        "max_underwater_periods": max_underwater,
    }


def _account_analytics(
    account_report: dict[str, Any],
    steps_summary: list[dict[str, Any]],
    bench_returns: list[float],
) -> dict[str, Any]:
    history = account_report["history"]
    ledger = account_report["ledger"]
    final_snap = account_report["final_snapshot"]
    dates = [date.fromisoformat(s["as_of"][:10]) for s in steps_summary]
    total_days = (dates[-1] - dates[0]).days if len(dates) >= 2 else 30

    gross_rets = _period_twrr_returns(history, steps_summary, net_of_purification=False)
    net_rets = _period_twrr_returns(history, steps_summary, net_of_purification=True)
    m_gross = _twrr_metrics(gross_rets, total_days)
    m_net = _twrr_metrics(net_rets, total_days)
    dd_stats = _drawdown_stats(net_rets)

    # XIRR / MWRR on exact EUR cashflows (contributions negative, terminal net equity positive)
    cfs = [(date.fromisoformat(s["as_of"][:10]), -float(Decimal(s["contribution_eur"]))) for s in steps_summary if Decimal(s["contribution_eur"]) > 0]
    cfs.append((dates[-1], float(Decimal(final_snap["net_equity_after_purification_eur"]))))
    mwrr = _xirr(cfs)

    # Turnover: sum(|buys| + |sells|) / (2 * average equity)
    traded_eur = sum(
        Decimal(e["notional_eur"]) if e["type"] == "BUY" else Decimal(e["gross_eur"])
        for e in ledger
        if e["type"] in ("BUY", "SELL", "SELL_COMPLIANCE_EXIT")
    )
    avg_eq = sum((Decimal(h["equity_eur"]) for h in history), Decimal("0")) / Decimal(len(history))
    turnover_pct = float((traded_eur / (Decimal("2") * avg_eq)) * Decimal("100")) if avg_eq > 0 else 0.0

    # Tracking error & information ratio vs passive benchmark (net of purification)
    te_ann = None
    ir = None
    if len(net_rets) == len(bench_returns) and len(net_rets) >= 2:
        diffs = [a - b for a, b in zip(net_rets, bench_returns)]
        sd = stdev(diffs)
        if sd > 0:
            te_ann = round(sd * sqrt(PERIODS_PER_YEAR) * 100.0, 2)
            ir = round((mean(diffs) * PERIODS_PER_YEAR) / (sd * sqrt(PERIODS_PER_YEAR)), 3)

    calmar = None
    if m_net["cagr_twrr_pct"] is not None and dd_stats["twrr_max_drawdown_pct"] > 0:
        calmar = round(m_net["cagr_twrr_pct"] / dd_stats["twrr_max_drawdown_pct"], 3)

    total_contrib = Decimal(final_snap["total_contributed_eur"])
    total_costs = Decimal(final_snap["total_commission_eur"]) + Decimal(final_snap["total_fx_fee_eur"])
    purif = Decimal(final_snap["purification_accrued_eur"])
    cost_drag_pct = float((total_costs / total_contrib) * Decimal("100")) if total_contrib > 0 else 0.0
    purif_drag_pct = float((purif / total_contrib) * Decimal("100")) if total_contrib > 0 else 0.0

    return {
        "final_equity_eur": final_snap["equity_eur"],
        "net_equity_after_purification_eur": final_snap["net_equity_after_purification_eur"],
        "total_contributed_eur": final_snap["total_contributed_eur"],
        "gross_twrr": m_gross,
        "net_twrr": m_net,
        "mwrr_xirr_net_pct": None if mwrr is None else round(mwrr * 100.0, 2),
        "drawdown": dd_stats,
        "calmar_net": calmar,
        "turnover_pct": round(turnover_pct, 2),
        "total_explicit_costs_eur": fmt_dec(total_costs),
        "cost_drag_on_contributed_pct": round(cost_drag_pct, 2),
        "purification_accrued_eur": fmt_dec(purif),
        "purification_drag_on_contributed_pct": round(purif_drag_pct, 2),
        "tracking_error_vs_benchmark_pct": te_ann,
        "information_ratio_vs_benchmark": ir,
        "trades_count": sum(1 for e in ledger if e["type"] in ("BUY", "SELL", "SELL_COMPLIANCE_EXIT")),
        "compliance_exits_count": sum(1 for e in ledger if e["type"] == "SELL_COMPLIANCE_EXIT"),
    }


def _slice_analytics(sim_result: dict[str, Any], start_idx: int, end_idx: int) -> dict[str, Any]:
    steps_sub = sim_result["steps_summary"][start_idx:end_idx]
    if not steps_sub:
        return {}
    full_bench = sim_result["accounts"]["BENCHMARK_PASSIF"]["history"]
    bench_init = 0.0 if start_idx == 0 else float(Decimal(full_bench[start_idx - 1]["net_equity_after_purification_eur"]))
    bench_hist = full_bench[start_idx:end_idx]
    bench_rets = _period_twrr_returns(bench_hist, steps_sub, net_of_purification=True, initial_equity=bench_init)
    dates = [date.fromisoformat(s["as_of"][:10]) for s in steps_sub]
    span_days = max(30, (dates[-1] - dates[0]).days)
    out = {}
    for pid, acc in sim_result["accounts"].items():
        full_hist = acc["history"]
        init_eq = 0.0 if start_idx == 0 else float(Decimal(full_hist[start_idx - 1]["net_equity_after_purification_eur"]))
        hist_sub = full_hist[start_idx:end_idx]
        rets = _period_twrr_returns(hist_sub, steps_sub, net_of_purification=True, initial_equity=init_eq)
        m = _twrr_metrics(rets, span_days)
        dd = _drawdown_stats(rets)
        out[pid] = {
            "cumulative_twrr_net_pct": m["cumulative_twrr_pct"],
            "sharpe_rf0": m["sharpe_rf0"],
            "twrr_max_drawdown_pct": dd["twrr_max_drawdown_pct"],
            "excess_vs_benchmark_pct": None if (m["cumulative_twrr_pct"] is None or not bench_rets) else round(
                m["cumulative_twrr_pct"] - _twrr_metrics(bench_rets, span_days)["cumulative_twrr_pct"], 2
            ),
        }
    return {
        "from_as_of": steps_sub[0]["as_of"],
        "to_as_of": steps_sub[-1]["as_of"],
        "periods": len(steps_sub),
        "accounts": out,
    }


def run_backtest(
    doc: dict[str, Any],
    *,
    oos_split_ratio: float = 0.35,
    run_cost_sensitivity: bool = True,
) -> dict[str, Any]:
    """Execute full Phase 6 deterministic backtest + IS/OOS walk-forward + cost stress tests."""
    doc = must_dict(doc)
    if doc.get("mode") != "FIXTURE":
        raise DataError("backtesting Phase 6 limité au mode FIXTURE isolé tant que les données réelles ne sont pas qualifiées")
    if not (0.1 <= oos_split_ratio <= 0.5):
        raise DataError("oos_split_ratio doit être dans [0.1, 0.5]")

    sim = simulate_scenario(doc)
    steps_summary = sim["steps_summary"]
    n_steps = len(steps_summary)

    bench_rets = _period_twrr_returns(
        sim["accounts"]["BENCHMARK_PASSIF"]["history"],
        steps_summary,
        net_of_purification=True,
    )
    analytics = {
        pid: _account_analytics(acc, steps_summary, bench_rets)
        for pid, acc in sim["accounts"].items()
    }

    # Walk-forward / Out-of-Sample chronological split (frozen parameters, no refit!)
    walk_forward = None
    if n_steps >= 6:
        split_idx = max(3, int(round(n_steps * (1.0 - oos_split_ratio))))
        if split_idx < n_steps:
            walk_forward = {
                "method": "CHRONOLOGICAL_FROZEN_PARAMETERS_NO_OPTIMIZATION",
                "split_index": split_idx,
                "in_sample": _slice_analytics(sim, 0, split_idx),
                "out_of_sample": _slice_analytics(sim, split_idx, n_steps),
            }

    # Optional named market regimes from fixture metadata
    regime_slices = []
    for reg in doc.get("regimes", []):
        reg = must_dict(reg)
        s_idx, e_idx = reg.get("start_index"), reg.get("end_index")
        if type(s_idx) is int and type(e_idx) is int and 0 <= s_idx < e_idx <= n_steps:
            regime_slices.append({
                "name": str(reg.get("name", f"regime_{s_idx}_{e_idx}")),
                **_slice_analytics(sim, s_idx, e_idx),
            })

    # Cost-stress sensitivity grid (base vs 2x costs vs 3x slippage/FX)
    sensitivity = []
    if run_cost_sensitivity:
        base_cm = CostModel.from_dict(doc.get("cost_model"))
        grid = [
            ("BASE", base_cm.to_dict()),
            ("STRESS_2X_COSTS", {
                "commission_bps": str(base_cm.commission_bps * 2),
                "min_commission_eur": fmt_dec(base_cm.min_commission_eur * 2),
                "fx_fee_bps": str(base_cm.fx_fee_bps * 2),
                "slippage_bps": str(base_cm.slippage_bps * 2),
                "settlement_days": base_cm.settlement_days,
                "min_order_notional_eur": fmt_dec(base_cm.min_order_notional_eur),
            }),
            ("STRESS_HIGH_SLIPPAGE_T3", {
                "commission_bps": str(base_cm.commission_bps),
                "min_commission_eur": fmt_dec(base_cm.min_commission_eur),
                "fx_fee_bps": str(base_cm.fx_fee_bps * 2),
                "slippage_bps": str(base_cm.slippage_bps * 5),
                "settlement_days": min(10, base_cm.settlement_days + 1),
                "min_order_notional_eur": fmt_dec(base_cm.min_order_notional_eur),
            }),
        ]
        for label, cm_dict in grid:
            if label == "BASE":
                s_run = sim
            else:
                d_copy = copy.deepcopy(doc)
                d_copy["cost_model"] = cm_dict
                s_run = simulate_scenario(d_copy)
            sensitivity.append({
                "scenario": label,
                "cost_model": cm_dict,
                "net_equity_after_purification_eur": {
                    row["account"]: row["net_equity_after_purification_eur"]
                    for row in s_run["comparison"]
                },
                "vs_benchmark_net_eur": {
                    row["account"]: row["vs_benchmark_net_eur"]
                    for row in s_run["comparison"]
                },
                "total_costs_eur": {
                    row["account"]: fmt_dec(Decimal(row["total_commission_eur"]) + Decimal(row["total_fx_fee_eur"]))
                    for row in s_run["comparison"]
                },
            })

    return {
        "version": VERSION,
        "policy_id": POLICY_ID,
        "strategy_policy_id": STRATEGY_POLICY_ID,
        "mode": "FIXTURE",
        "backtest_scope": "SYNTHETIC_MULTI_REGIME_ONLY",
        "input_sha256": digest(doc),
        "periods": n_steps,
        "date_range": {"start": steps_summary[0]["as_of"], "end": steps_summary[-1]["as_of"]},
        "anti_bias_controls": {
            "point_in_time_known_at_enforced": True,
            "zero_lookahead_prices_fx_fundamentals": True,
            "frozen_parameters_no_overfitting": True,
            "zero_interest_risk_free_rate_rf0": True,
            "survivorship_bias_free_real_data": False,
        },
        "comparison": sim["comparison"],
        "analytics": analytics,
        "walk_forward": walk_forward,
        "regimes": regime_slices,
        "cost_sensitivity": sensitivity,
        "broker_connected": False,
        "purchase_real": False,
        "real_order_execution": False,
    }


def real_backtest_audit(db_path: str | Path, as_of: str) -> dict[str, Any]:
    p5 = real_strategy_audit(db_path, as_of)
    return {
        "version": VERSION,
        "policy_id": POLICY_ID,
        "as_of": iso_time(as_of),
        "mode": "RESEARCH",
        "backtest_status": "BLOCKED_UNQUALIFIED_REAL_HISTORY",
        "real_instruments_audited": p5["real_instruments_audited"],
        "real_backtest_eligible_instruments": 0,
        "blocking_prerequisites": p5["blocking_prerequisites"] + [
            "survivorship_free_historical_constituents_missing",
            "multi_year_point_in_time_shariah_status_history_missing",
        ],
        "broker_connected": False,
        "purchase_real": False,
        "purchase_simulated": False,
    }
