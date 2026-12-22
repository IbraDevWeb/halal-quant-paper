"""Phase 5: deterministic, fail-closed portfolio strategies & accounting engine.

Operates exclusively on isolated synthetic fixtures (mode='FIXTURE', FICT:*).
Real Phase 3/4 data are audited read-only and remain strictly blocked from any
simulated or real allocation until qualified point-in-time series, FX, corporate
actions, and Shariah compliance evidence exist.
No broker connection, no real order, no investment advice, no religious fatwa.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from .analysis import (
    VERSION as ANALYSIS_VERSION,
    age,
    analyze_bundle,
    must_dict,
    read_only_db,
    real_audit,
)
from .data import DataError, day, dec, digest, iso_time

VERSION = "0.5.0"
POLICY_ID = "HQ-STRATEGY-0.5.0"
BASE_CURRENCY = "EUR"
INSTRUMENT_CURRENCY = "USD"
INITIAL_CAPITAL_EUR = Decimal("1000.00")
MONTHLY_CONTRIBUTION_EUR = Decimal("250.00")
MAX_FX_AGE_DAYS = 7
CENT = Decimal("0.01")
BPS = Decimal("10000")
ZERO = Decimal("0")
ONE = Decimal("1")

# Pre-test engineering hypotheses (not empirically calibrated or religiously mandated).
PROFILES: dict[str, dict[str, Any]] = {
    "PRUDENT": {
        "name": "Prudent",
        "kind": "ACTIVE",
        "horizon_weights_pct": {"long": 70, "medium": 30, "short": 0},
        "min_cash_reserve_pct": Decimal("0.20"),
        "target_etf_pct": Decimal("0.70"),
        "target_stock_pct": Decimal("0.30"),
        "max_position_pct_stock": Decimal("0.20"),
        "max_position_pct_etf": Decimal("0.45"),
        "max_sector_pct": Decimal("0.25"),
        "min_score_to_buy": Decimal("70.00"),
        "max_etf_positions": 2,
        "max_stock_positions": 4,
        "rebalance_drift_pct": Decimal("0.08"),
        "drawdown_pause_pct": Decimal("0.10"),
        "stop_review_pct": Decimal("-0.12"),
    },
    "EQUILIBRE": {
        "name": "Équilibré",
        "kind": "ACTIVE",
        "horizon_weights_pct": {"long": 40, "medium": 40, "short": 20},
        "min_cash_reserve_pct": Decimal("0.10"),
        "target_etf_pct": Decimal("0.45"),
        "target_stock_pct": Decimal("0.55"),
        "max_position_pct_stock": Decimal("0.20"),
        "max_position_pct_etf": Decimal("0.40"),
        "max_sector_pct": Decimal("0.35"),
        "min_score_to_buy": Decimal("65.00"),
        "max_etf_positions": 2,
        "max_stock_positions": 6,
        "rebalance_drift_pct": Decimal("0.07"),
        "drawdown_pause_pct": Decimal("0.15"),
        "stop_review_pct": Decimal("-0.18"),
    },
    "DYNAMIQUE": {
        "name": "Dynamique",
        "kind": "ACTIVE",
        "horizon_weights_pct": {"long": 20, "medium": 35, "short": 45},
        "min_cash_reserve_pct": Decimal("0.05"),
        "target_etf_pct": Decimal("0.20"),
        "target_stock_pct": Decimal("0.80"),
        "max_position_pct_stock": Decimal("0.25"),
        "max_position_pct_etf": Decimal("0.30"),
        "max_sector_pct": Decimal("0.45"),
        "min_score_to_buy": Decimal("60.00"),
        "max_etf_positions": 2,
        "max_stock_positions": 8,
        "rebalance_drift_pct": Decimal("0.06"),
        "drawdown_pause_pct": Decimal("0.22"),
        "stop_review_pct": Decimal("-0.25"),
    },
    "BENCHMARK_PASSIF": {
        "name": "Benchmark passif",
        "kind": "PASSIVE_BENCHMARK",
        "horizon_weights_pct": None,
        "min_cash_reserve_pct": Decimal("0.00"),
        "target_etf_pct": Decimal("1.00"),
        "target_stock_pct": Decimal("0.00"),
        "max_position_pct_stock": Decimal("0.00"),
        "max_position_pct_etf": Decimal("1.00"),
        "max_sector_pct": Decimal("1.00"),
        "min_score_to_buy": None,
        "max_etf_positions": 1,
        "max_stock_positions": 0,
        "rebalance_drift_pct": None,
        "drawdown_pause_pct": None,
        "stop_review_pct": None,
    },
}


def q_eur(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def q_fee(value: Decimal) -> Decimal:
    if value < ZERO:
        raise DataError("frais négatif interdit")
    return value.quantize(CENT, rounding=ROUND_CEILING)


def fmt_dec(value: Decimal, places: int = 2) -> str:
    q = Decimal("1").scaleb(-places)
    return format(value.quantize(q, rounding=ROUND_HALF_UP), f".{places}f")


def _dec_nonneg(value: Any, label: str) -> Decimal:
    d = dec(value)
    if d < ZERO:
        raise DataError(f"{label}: valeur négative interdite")
    return d


def _dec_pos(value: Any, label: str) -> Decimal:
    d = dec(value)
    if d <= ZERO:
        raise DataError(f"{label}: valeur strictement positive requise")
    return d


@dataclass(frozen=True)
class CostModel:
    """Explicit synthetic transaction & FX cost model (no hidden rebates/interest)."""
    commission_bps: Decimal = Decimal("10")
    min_commission_eur: Decimal = Decimal("1.00")
    fx_fee_bps: Decimal = Decimal("25")
    slippage_bps: Decimal = Decimal("5")
    settlement_days: int = 2
    min_order_notional_eur: Decimal = Decimal("80.00")

    def __post_init__(self) -> None:
        if self.commission_bps < ZERO or self.commission_bps > Decimal("500"):
            raise DataError("commission_bps hors domaine [0, 500]")
        if self.min_commission_eur < ZERO or self.min_commission_eur > Decimal("100"):
            raise DataError("min_commission_eur hors domaine [0, 100]")
        if self.fx_fee_bps < ZERO or self.fx_fee_bps > Decimal("500"):
            raise DataError("fx_fee_bps hors domaine [0, 500]")
        if self.slippage_bps < ZERO or self.slippage_bps > Decimal("500"):
            raise DataError("slippage_bps hors domaine [0, 500]")
        if type(self.settlement_days) is not int or self.settlement_days < 1 or self.settlement_days > 10:
            raise DataError("settlement_days entier dans [1, 10] requis (TX-03)")
        if self.min_order_notional_eur < ZERO or self.min_order_notional_eur > Decimal("5000"):
            raise DataError("min_order_notional_eur hors domaine [0, 5000]")

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "CostModel":
        if raw is None:
            return cls()
        raw = must_dict(raw)
        sd = raw.get("settlement_days", 2)
        if type(sd) is not int:
            raise DataError("settlement_days entier strict requis")
        return cls(
            commission_bps=_dec_nonneg(raw.get("commission_bps", "10"), "commission_bps"),
            min_commission_eur=_dec_nonneg(raw.get("min_commission_eur", "1.00"), "min_commission_eur"),
            fx_fee_bps=_dec_nonneg(raw.get("fx_fee_bps", "25"), "fx_fee_bps"),
            slippage_bps=_dec_nonneg(raw.get("slippage_bps", "5"), "slippage_bps"),
            settlement_days=sd,
            min_order_notional_eur=_dec_nonneg(raw.get("min_order_notional_eur", "80.00"), "min_order_notional_eur"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "commission_bps": str(self.commission_bps),
            "min_commission_eur": fmt_dec(self.min_commission_eur),
            "fx_fee_bps": str(self.fx_fee_bps),
            "slippage_bps": str(self.slippage_bps),
            "settlement_days": self.settlement_days,
            "min_order_notional_eur": fmt_dec(self.min_order_notional_eur),
        }


def buy_cost_eur(qty: int, price_usd: Decimal, eur_usd: Decimal, costs: CostModel) -> dict[str, Decimal]:
    if type(qty) is not int or qty <= 0:
        raise DataError("quantité entière positive requise")
    if price_usd <= ZERO or eur_usd <= ZERO:
        raise DataError("prix et taux de change strictement positifs requis")
    exec_price_usd = price_usd * (ONE + costs.slippage_bps / BPS)
    notional_usd = exec_price_usd * Decimal(qty)
    notional_eur = q_eur(notional_usd / eur_usd)
    fx_fee_eur = q_fee(notional_eur * costs.fx_fee_bps / BPS)
    raw_comm = q_fee(notional_eur * costs.commission_bps / BPS)
    commission_eur = max(costs.min_commission_eur, raw_comm) if (costs.commission_bps > ZERO or costs.min_commission_eur > ZERO) else ZERO
    total_debit_eur = notional_eur + fx_fee_eur + commission_eur
    return {
        "exec_price_usd": exec_price_usd.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        "notional_usd": notional_usd.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        "notional_eur": notional_eur,
        "fx_fee_eur": fx_fee_eur,
        "commission_eur": commission_eur,
        "total_debit_eur": total_debit_eur,
    }


def sell_proceeds_eur(qty: int, price_usd: Decimal, eur_usd: Decimal, costs: CostModel) -> dict[str, Decimal]:
    if type(qty) is not int or qty <= 0:
        raise DataError("quantité entière positive requise")
    if price_usd <= ZERO or eur_usd <= ZERO:
        raise DataError("prix et taux de change strictement positifs requis")
    exec_price_usd = price_usd * (ONE - costs.slippage_bps / BPS)
    if exec_price_usd <= ZERO:
        raise DataError("prix d'exécution vendeur non positif")
    notional_usd = exec_price_usd * Decimal(qty)
    gross_eur = q_eur(notional_usd / eur_usd)
    fx_fee_eur = q_fee(gross_eur * costs.fx_fee_bps / BPS)
    raw_comm = q_fee(gross_eur * costs.commission_bps / BPS)
    commission_eur = max(costs.min_commission_eur, raw_comm) if (costs.commission_bps > ZERO or costs.min_commission_eur > ZERO) else ZERO
    net_credit_eur = gross_eur - fx_fee_eur - commission_eur
    return {
        "exec_price_usd": exec_price_usd.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        "notional_usd": notional_usd.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        "gross_eur": gross_eur,
        "fx_fee_eur": fx_fee_eur,
        "commission_eur": commission_eur,
        "net_credit_eur": net_credit_eur,
    }


def max_affordable_whole_shares(budget_eur: Decimal, price_usd: Decimal, eur_usd: Decimal, costs: CostModel) -> int:
    if budget_eur <= ZERO:
        return 0
    approx_unit = (price_usd * (ONE + costs.slippage_bps / BPS)) / eur_usd
    if approx_unit <= ZERO:
        return 0
    hi = int(budget_eur / approx_unit) + 1
    lo = 0
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if buy_cost_eur(mid, price_usd, eur_usd, costs)["total_debit_eur"] <= budget_eur:
            lo = mid
        else:
            hi = mid - 1
    return lo


def add_synthetic_sessions(start_day: str, n_sessions: int) -> str:
    d = date.fromisoformat(day(start_day))
    added = 0
    while added < n_sessions:
        d += timedelta(days=1)
        if d.weekday() < 5:
            added += 1
    return d.isoformat()


@dataclass
class Lot:
    qty: int
    acquired_on: str
    settles_on: str
    unit_cost_eur: Decimal


@dataclass
class Position:
    instrument_id: str
    kind: str
    sector: str
    lots: list[Lot] = field(default_factory=list)
    total_cost_eur: Decimal = ZERO

    @property
    def qty(self) -> int:
        return sum(lot.qty for lot in self.lots)

    def settled_qty(self, on_day: str) -> int:
        return sum(lot.qty for lot in self.lots if lot.settles_on <= on_day)

    def unsettled_qty(self, on_day: str) -> int:
        return sum(lot.qty for lot in self.lots if lot.settles_on > on_day)

    @property
    def avg_cost_eur(self) -> Decimal:
        if self.qty <= 0:
            return ZERO
        return self.total_cost_eur / Decimal(self.qty)

    def market_value_eur(self, price_usd: Decimal, eur_usd: Decimal) -> Decimal:
        if self.qty <= 0:
            return ZERO
        return q_eur((price_usd * Decimal(self.qty)) / eur_usd)

    def add_lot(self, qty: int, acquired_on: str, settles_on: str, total_debit_eur: Decimal) -> None:
        if type(qty) is not int or qty <= 0:
            raise DataError("lot d'achat invalide")
        self.lots.append(Lot(qty=qty, acquired_on=acquired_on, settles_on=settles_on, unit_cost_eur=total_debit_eur / Decimal(qty)))
        self.total_cost_eur += total_debit_eur

    def remove_settled_fifo(self, qty: int, on_day: str) -> Decimal:
        if type(qty) is not int or qty <= 0:
            raise DataError("quantité vendue invalide")
        if qty > self.qty:
            raise DataError("TX-02: vente à découvert interdite (quantité > position)")
        if qty > self.settled_qty(on_day):
            raise DataError("TX-03: vente d'actions non réglées interdite (possession non établie)")
        old_qty = self.qty
        cost_removed = self.total_cost_eur if qty == old_qty else q_eur(self.total_cost_eur * Decimal(qty) / Decimal(old_qty))
        remaining = qty
        new_lots: list[Lot] = []
        for lot in self.lots:
            if remaining > 0 and lot.settles_on <= on_day:
                take = min(lot.qty, remaining)
                left = lot.qty - take
                remaining -= take
                if left > 0:
                    new_lots.append(Lot(qty=left, acquired_on=lot.acquired_on, settles_on=lot.settles_on, unit_cost_eur=lot.unit_cost_eur))
            else:
                new_lots.append(lot)
        if remaining != 0:
            raise DataError("erreur interne de déstockage des lots réglés")
        self.lots = new_lots
        self.total_cost_eur -= cost_removed
        if self.qty == 0:
            self.total_cost_eur = ZERO
        return cost_removed


class Account:
    """Strictly isolated EUR portfolio account with exact Decimal ledger & Shariah guards."""

    def __init__(self, profile_id: str, costs: CostModel) -> None:
        if profile_id not in PROFILES:
            raise DataError(f"profil inconnu: {profile_id}")
        self.profile_id = profile_id
        self.profile = PROFILES[profile_id]
        self.costs = costs
        self.cash_eur: Decimal = ZERO
        self.total_contributed_eur: Decimal = ZERO
        self.total_buy_debits_eur: Decimal = ZERO
        self.total_sell_credits_eur: Decimal = ZERO
        self.total_commission_eur: Decimal = ZERO
        self.total_fx_fee_eur: Decimal = ZERO
        self.realized_pnl_eur: Decimal = ZERO
        self.purification_accrued_eur: Decimal = ZERO
        self.purification_obligations: set[str] = set()
        self.peak_equity_eur: Decimal = ZERO
        self.max_drawdown_pct: Decimal = ZERO
        self.positions: dict[str, Position] = {}
        self.ledger: list[dict[str, Any]] = []
        self.blocked_orders: list[dict[str, Any]] = []
        self.alerts: list[dict[str, Any]] = []
        self._seq: int = 0
        self._prev_hash: str = "GENESIS:" + profile_id

    def _append_ledger(self, entry: dict[str, Any]) -> dict[str, Any]:
        self._seq += 1
        rec = {"seq": self._seq, "account": self.profile_id, "prev_sha256": self._prev_hash, **entry}
        rec["entry_sha256"] = digest(rec)
        self._prev_hash = rec["entry_sha256"]
        self.ledger.append(rec)
        return rec

    def deposit(self, amount_eur: Decimal, as_of: str, reason: str) -> None:
        if amount_eur <= ZERO:
            raise DataError("apport strictement positif requis")
        amt = q_eur(amount_eur)
        self.cash_eur += amt
        self.total_contributed_eur += amt
        self._append_ledger({
            "type": "CONTRIBUTION",
            "as_of": as_of,
            "reason": reason,
            "amount_eur": fmt_dec(amt),
            "cash_after_eur": fmt_dec(self.cash_eur),
        })
        self.assert_invariants()

    def buy(
        self,
        *,
        instrument_id: str,
        kind: str,
        sector: str,
        qty: int,
        price_usd: Decimal,
        eur_usd: Decimal,
        as_of: str,
        reason: str,
    ) -> dict[str, Any]:
        if type(qty) is not int or qty <= 0:
            raise DataError("achat: quantité entière positive requise")
        quote = buy_cost_eur(qty, price_usd, eur_usd, self.costs)
        debit = quote["total_debit_eur"]
        if debit > self.cash_eur:
            raise DataError("TX-01: trésorerie insuffisante (levier et découvert interdits)")
        step_day = as_of[:10]
        settles_on = add_synthetic_sessions(step_day, self.costs.settlement_days)
        self.cash_eur -= debit
        self.total_buy_debits_eur += debit
        self.total_commission_eur += quote["commission_eur"]
        self.total_fx_fee_eur += quote["fx_fee_eur"]
        pos = self.positions.get(instrument_id)
        if pos is None:
            pos = Position(instrument_id=instrument_id, kind=kind, sector=sector)
            self.positions[instrument_id] = pos
        pos.add_lot(qty=qty, acquired_on=step_day, settles_on=settles_on, total_debit_eur=debit)
        entry = self._append_ledger({
            "type": "BUY",
            "as_of": as_of,
            "instrument_id": instrument_id,
            "kind": kind,
            "sector": sector,
            "qty": qty,
            "price_usd": fmt_dec(price_usd, 6),
            "exec_price_usd": fmt_dec(quote["exec_price_usd"], 6),
            "eur_usd": fmt_dec(eur_usd, 6),
            "notional_eur": fmt_dec(quote["notional_eur"]),
            "fx_fee_eur": fmt_dec(quote["fx_fee_eur"]),
            "commission_eur": fmt_dec(quote["commission_eur"]),
            "total_debit_eur": fmt_dec(debit),
            "settles_on": settles_on,
            "reason": reason,
            "cash_after_eur": fmt_dec(self.cash_eur),
        })
        self.assert_invariants()
        return entry

    def sell(
        self,
        *,
        instrument_id: str,
        qty: int,
        price_usd: Decimal,
        eur_usd: Decimal,
        as_of: str,
        entry_type: str,
        reason: str,
    ) -> dict[str, Any]:
        if entry_type not in ("SELL", "SELL_COMPLIANCE_EXIT"):
            raise DataError("type de vente invalide")
        pos = self.positions.get(instrument_id)
        if pos is None or qty > pos.qty:
            raise DataError("TX-02: vente à découvert interdite")
        step_day = as_of[:10]
        if qty > pos.settled_qty(step_day):
            raise DataError("TX-03: possession/règlement non établi avant vente")
        quote = sell_proceeds_eur(qty, price_usd, eur_usd, self.costs)
        net_credit = quote["net_credit_eur"]
        if net_credit < ZERO:
            raise DataError("vente à produit net négatif bloquée")
        cost_basis = pos.remove_settled_fifo(qty, step_day)
        realized = net_credit - cost_basis
        self.cash_eur += net_credit
        self.total_sell_credits_eur += net_credit
        self.total_commission_eur += quote["commission_eur"]
        self.total_fx_fee_eur += quote["fx_fee_eur"]
        self.realized_pnl_eur += realized
        if pos.qty == 0:
            del self.positions[instrument_id]
        entry = self._append_ledger({
            "type": entry_type,
            "as_of": as_of,
            "instrument_id": instrument_id,
            "qty": qty,
            "price_usd": fmt_dec(price_usd, 6),
            "exec_price_usd": fmt_dec(quote["exec_price_usd"], 6),
            "eur_usd": fmt_dec(eur_usd, 6),
            "gross_eur": fmt_dec(quote["gross_eur"]),
            "fx_fee_eur": fmt_dec(quote["fx_fee_eur"]),
            "commission_eur": fmt_dec(quote["commission_eur"]),
            "net_credit_eur": fmt_dec(net_credit),
            "cost_basis_eur": fmt_dec(cost_basis),
            "realized_pnl_eur": fmt_dec(realized),
            "reason": reason,
            "cash_after_eur": fmt_dec(self.cash_eur),
        })
        self.assert_invariants()
        return entry

    def accrue_purification(
        self,
        *,
        obligation_id: str,
        instrument_id: str,
        period_end: str,
        per_share_usd: Decimal,
        eur_usd: Decimal,
        as_of: str,
    ) -> dict[str, Any] | None:
        key = f"{self.profile_id}:{obligation_id}"
        if key in self.purification_obligations:
            self.alerts.append({
                "as_of": as_of,
                "code": "PURIFICATION_DUPLICATE_IGNORED",
                "instrument_id": instrument_id,
                "obligation_id": obligation_id,
            })
            return None
        pos = self.positions.get(instrument_id)
        if pos is None or pos.qty <= 0:
            return None
        amount_eur = q_fee((per_share_usd * Decimal(pos.qty)) / eur_usd)
        self.purification_obligations.add(key)
        self.purification_accrued_eur += amount_eur
        entry = self._append_ledger({
            "type": "PURIFICATION_ACCRUAL",
            "as_of": as_of,
            "obligation_id": obligation_id,
            "instrument_id": instrument_id,
            "period_end": period_end,
            "shares_held": pos.qty,
            "per_share_usd": fmt_dec(per_share_usd, 6),
            "eur_usd": fmt_dec(eur_usd, 6),
            "accrued_eur": fmt_dec(amount_eur),
            "cumulative_purification_eur": fmt_dec(self.purification_accrued_eur),
            "cash_after_eur": fmt_dec(self.cash_eur),
        })
        self.assert_invariants()
        return entry

    def market_value_eur(self, prices_usd: dict[str, Decimal], eur_usd: Decimal) -> Decimal:
        total = ZERO
        for iid, pos in self.positions.items():
            if iid not in prices_usd:
                raise DataError(f"prix de valorisation absent pour position détenue: {iid}")
            total += pos.market_value_eur(prices_usd[iid], eur_usd)
        return total

    def equity_eur(self, prices_usd: dict[str, Decimal], eur_usd: Decimal) -> Decimal:
        return self.cash_eur + self.market_value_eur(prices_usd, eur_usd)

    def sector_value_eur(self, sector: str, prices_usd: dict[str, Decimal], eur_usd: Decimal) -> Decimal:
        total = ZERO
        for iid, pos in self.positions.items():
            if pos.kind == "STOCK" and pos.sector == sector:
                total += pos.market_value_eur(prices_usd[iid], eur_usd)
        return total

    def update_drawdown(self, equity: Decimal) -> Decimal:
        if equity > self.peak_equity_eur:
            self.peak_equity_eur = equity
        dd = ZERO if self.peak_equity_eur <= ZERO else (self.peak_equity_eur - equity) / self.peak_equity_eur
        if dd > self.max_drawdown_pct:
            self.max_drawdown_pct = dd
        return dd

    def assert_invariants(self) -> None:
        expected_cash = self.total_contributed_eur - self.total_buy_debits_eur + self.total_sell_credits_eur
        if self.cash_eur != expected_cash:
            raise DataError(f"invariant comptable rompu: cash={self.cash_eur} != attendu={expected_cash}")
        if self.cash_eur < ZERO:
            raise DataError("TX-01: solde espèces négatif détecté")
        for iid, pos in self.positions.items():
            if pos.qty <= 0 or type(pos.qty) is not int:
                raise DataError(f"TX-02/entier: position invalide pour {iid}")
            if pos.total_cost_eur < ZERO:
                raise DataError(f"coût comptable négatif pour {iid}")

    def snapshot(self, prices_usd: dict[str, Decimal], eur_usd: Decimal, as_of: str) -> dict[str, Any]:
        self.assert_invariants()
        mv = self.market_value_eur(prices_usd, eur_usd)
        eq = self.cash_eur + mv
        dd = self.update_drawdown(eq)
        step_day = as_of[:10]
        cost_held = sum((p.total_cost_eur for p in self.positions.values()), ZERO)
        unrealized = mv - cost_held
        total_pnl = eq - self.total_contributed_eur
        net_after_purif = eq - self.purification_accrued_eur
        pos_view = []
        for iid in sorted(self.positions):
            p = self.positions[iid]
            val = p.market_value_eur(prices_usd[iid], eur_usd)
            weight = ZERO if eq <= ZERO else val / eq
            pos_view.append({
                "instrument_id": iid,
                "kind": p.kind,
                "sector": p.sector,
                "qty": p.qty,
                "settled_qty": p.settled_qty(step_day),
                "unsettled_qty": p.unsettled_qty(step_day),
                "avg_cost_eur": fmt_dec(p.avg_cost_eur, 4),
                "cost_basis_eur": fmt_dec(p.total_cost_eur),
                "market_value_eur": fmt_dec(val),
                "weight_pct": fmt_dec(weight * Decimal("100")),
                "unrealized_pnl_eur": fmt_dec(val - p.total_cost_eur),
            })
        return {
            "as_of": as_of,
            "account": self.profile_id,
            "cash_eur": fmt_dec(self.cash_eur),
            "cash_interest_eur": "0.00",
            "market_value_eur": fmt_dec(mv),
            "equity_eur": fmt_dec(eq),
            "total_contributed_eur": fmt_dec(self.total_contributed_eur),
            "realized_pnl_eur": fmt_dec(self.realized_pnl_eur),
            "unrealized_pnl_eur": fmt_dec(unrealized),
            "total_pnl_eur": fmt_dec(total_pnl),
            "total_return_on_contributed_pct": fmt_dec(ZERO if self.total_contributed_eur <= ZERO else (total_pnl / self.total_contributed_eur) * Decimal("100")),
            "total_commission_eur": fmt_dec(self.total_commission_eur),
            "total_fx_fee_eur": fmt_dec(self.total_fx_fee_eur),
            "purification_accrued_eur": fmt_dec(self.purification_accrued_eur),
            "net_equity_after_purification_eur": fmt_dec(net_after_purif),
            "cash_weight_pct": fmt_dec(ZERO if eq <= ZERO else (self.cash_eur / eq) * Decimal("100")),
            "current_drawdown_pct": fmt_dec(dd * Decimal("100")),
            "max_drawdown_pct": fmt_dec(self.max_drawdown_pct * Decimal("100")),
            "leverage_ratio": "0.00",
            "short_positions_count": 0,
            "fractional_positions_count": 0,
            "positions": pos_view,
        }


def validate_fx(fx_doc: Any, as_of: str) -> Decimal:
    fx = must_dict(fx_doc)
    if fx.get("fx_basis") != "FX_FIXTURE":
        raise DataError("taux de change non qualifié (FX_FIXTURE requis)")
    if fx.get("pair") != "EUR/USD":
        raise DataError("paire EUR/USD requise")
    sess = day(fx.get("session"))
    known = iso_time(fx.get("known_at"))
    if sess >= known[:10]:
        raise DataError("taux FX: clôture non antérieure à la date de connaissance")
    if known > as_of or sess >= as_of[:10]:
        raise DataError("taux FX futur interdit (anti-lookahead)")
    if age(as_of[:10], sess) > MAX_FX_AGE_DAYS:
        raise DataError("taux FX périmé")
    return _dec_pos(fx.get("rate"), "fx.rate")


def composite_score(analysis_item: dict[str, Any], horizon_weights_pct: dict[str, int]) -> Decimal | None:
    if sum(horizon_weights_pct.values()) != 100:
        raise DataError("poids d'horizons de profil invalides")
    total = ZERO
    for h, w in horizon_weights_pct.items():
        if w == 0:
            continue
        sc = analysis_item["horizons"][h]["score"]
        if sc is None:
            return None
        total += Decimal(str(sc)) * Decimal(w) / Decimal("100")
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def validate_instrument_meta(raw_doc: dict[str, Any]) -> tuple[str, str]:
    iid = raw_doc.get("instrument_id")
    if not isinstance(iid, str) or not iid.startswith("FICT:"):
        raise DataError("stratégie limitée aux fixtures FICT:*")
    if raw_doc.get("mode") != "FIXTURE":
        raise DataError("mode FIXTURE obligatoire")
    if raw_doc.get("is_derivative") is True or raw_doc.get("uses_leverage") is True or raw_doc.get("securities_lending") is True:
        raise DataError(f"TX-04: instrument interdit ({iid})")
    if raw_doc.get("kind") == "ETF" and raw_doc.get("replication") == "SYNTHETIC":
        raise DataError(f"ETF-02/TX-04: ETF synthétique interdit ({iid})")
    sector = raw_doc.get("sector", "ETF_BROAD" if raw_doc.get("kind") == "ETF" else None)
    if not isinstance(sector, str) or not sector.strip():
        raise DataError(f"secteur requis pour {iid}")
    return iid, sector


def process_compliance_and_reviews(
    account: Account,
    analysis_map: dict[str, dict[str, Any]],
    prices_usd: dict[str, Decimal],
    eur_usd: Decimal,
    as_of: str,
) -> None:
    step_day = as_of[:10]
    for iid in sorted(list(account.positions)):
        pos = account.positions[iid]
        item = analysis_map.get(iid)
        state = "SYNTHETIC_UNKNOWN" if item is None else item["fixture_compliance"]
        price = prices_usd[iid]

        if state == "SYNTHETIC_BLOCK":
            settled = pos.settled_qty(step_day)
            unsettled = pos.unsettled_qty(step_day)
            if settled > 0:
                account.sell(
                    instrument_id=iid,
                    qty=settled,
                    price_usd=price,
                    eur_usd=eur_usd,
                    as_of=as_of,
                    entry_type="SELL_COMPLIANCE_EXIT",
                    reason="SH_COMPLIANCE_DOWNGRADE_TO_BLOCK",
                )
            if unsettled > 0:
                account.blocked_orders.append({
                    "as_of": as_of,
                    "side": "SELL_COMPLIANCE_EXIT",
                    "instrument_id": iid,
                    "requested_qty": unsettled,
                    "reason": "TX03_UNSETTLED_COMPLIANCE_EXIT_DEFERRED",
                })
                account.alerts.append({
                    "as_of": as_of,
                    "code": "TX03_COMPLIANCE_EXIT_WAITING_SETTLEMENT",
                    "instrument_id": iid,
                    "unsettled_qty": unsettled,
                })
            continue

        if state == "SYNTHETIC_UNKNOWN":
            account.alerts.append({
                "as_of": as_of,
                "code": "COMPLIANCE_UNKNOWN_HOLD_REVIEW",
                "instrument_id": iid,
                "qty": pos.qty,
            })
            continue

        stop_pct = account.profile["stop_review_pct"]
        if stop_pct is not None and pos.total_cost_eur > ZERO:
            val = pos.market_value_eur(price, eur_usd)
            pnl_pct = (val - pos.total_cost_eur) / pos.total_cost_eur
            if pnl_pct <= stop_pct:
                account.alerts.append({
                    "as_of": as_of,
                    "code": "POSITION_STOP_REVIEW_TRIGGERED",
                    "instrument_id": iid,
                    "pnl_pct": fmt_dec(pnl_pct * Decimal("100")),
                    "threshold_pct": fmt_dec(stop_pct * Decimal("100")),
                })


def allocate_passive_benchmark(
    account: Account,
    benchmark_id: str,
    analysis_map: dict[str, dict[str, Any]],
    meta_map: dict[str, dict[str, Any]],
    prices_usd: dict[str, Decimal],
    eur_usd: Decimal,
    as_of: str,
) -> None:
    item = analysis_map.get(benchmark_id)
    if item is None or item["kind"] != "ETF":
        account.blocked_orders.append({"as_of": as_of, "side": "BUY", "instrument_id": benchmark_id, "reason": "BENCHMARK_ETF_UNAVAILABLE"})
        return
    if item["fixture_compliance"] != "SYNTHETIC_PASS":
        account.blocked_orders.append({"as_of": as_of, "side": "BUY", "instrument_id": benchmark_id, "reason": f"COMPLIANCE_GATE_BLOCKED:{item['fixture_compliance']}"})
        return
    price = prices_usd.get(benchmark_id)
    if price is None:
        account.blocked_orders.append({"as_of": as_of, "side": "BUY", "instrument_id": benchmark_id, "reason": "PRICE_UNAVAILABLE"})
        return
    qty = max_affordable_whole_shares(account.cash_eur, price, eur_usd, account.costs)
    if qty <= 0:
        account.blocked_orders.append({"as_of": as_of, "side": "BUY", "instrument_id": benchmark_id, "reason": "WHOLE_SHARE_EXCEEDS_AVAILABLE_CASH"})
        return
    account.buy(
        instrument_id=benchmark_id,
        kind="ETF",
        sector=meta_map[benchmark_id]["sector"],
        qty=qty,
        price_usd=price,
        eur_usd=eur_usd,
        as_of=as_of,
        reason="BENCHMARK_PASSIVE_CONTRIBUTION_DEPLOY",
    )


def rebalance_overweight_positions(
    account: Account,
    analysis_map: dict[str, dict[str, Any]],
    prices_usd: dict[str, Decimal],
    eur_usd: Decimal,
    as_of: str,
) -> None:
    drift = account.profile["rebalance_drift_pct"]
    if drift is None:
        return
    step_day = as_of[:10]
    eq = account.equity_eur(prices_usd, eur_usd)
    if eq <= ZERO:
        return
    for iid in sorted(list(account.positions)):
        pos = account.positions[iid]
        item = analysis_map.get(iid)
        if item is not None and item["fixture_compliance"] != "SYNTHETIC_PASS":
            continue
        cap_pct = account.profile["max_position_pct_etf"] if pos.kind == "ETF" else account.profile["max_position_pct_stock"]
        price = prices_usd[iid]
        val = pos.market_value_eur(price, eur_usd)
        if val / eq <= cap_pct + drift:
            continue
        excess_eur = val - (cap_pct * eq)
        desired_sell = int(excess_eur / (price / eur_usd))
        if desired_sell <= 0:
            continue
        sell_qty = min(desired_sell, pos.settled_qty(step_day))
        if sell_qty <= 0:
            account.blocked_orders.append({
                "as_of": as_of,
                "side": "SELL",
                "instrument_id": iid,
                "requested_qty": desired_sell,
                "reason": "TX03_UNSETTLED_REBALANCE_DEFERRED",
            })
            continue
        quote = sell_proceeds_eur(sell_qty, price, eur_usd, account.costs)
        if quote["net_credit_eur"] <= ZERO:
            continue
        account.sell(
            instrument_id=iid,
            qty=sell_qty,
            price_usd=price,
            eur_usd=eur_usd,
            as_of=as_of,
            entry_type="SELL",
            reason="REBALANCE_CAP_DRIFT_TRIM",
        )


def allocate_active_profile(
    account: Account,
    analysis_map: dict[str, dict[str, Any]],
    meta_map: dict[str, dict[str, Any]],
    prices_usd: dict[str, Decimal],
    eur_usd: Decimal,
    as_of: str,
) -> None:
    profile = account.profile
    eq = account.equity_eur(prices_usd, eur_usd)
    if eq <= ZERO:
        return
    dd = account.update_drawdown(eq)
    stock_buys_paused = profile["drawdown_pause_pct"] is not None and dd >= profile["drawdown_pause_pct"]
    if stock_buys_paused:
        account.alerts.append({
            "as_of": as_of,
            "code": "PORTFOLIO_DRAWDOWN_STOCK_BUY_PAUSE",
            "drawdown_pct": fmt_dec(dd * Decimal("100")),
            "threshold_pct": fmt_dec(profile["drawdown_pause_pct"] * Decimal("100")),
        })

    if account.cash_eur - q_fee(eq * profile["min_cash_reserve_pct"]) <= ZERO:
        return

    candidates: dict[str, list[tuple[Decimal, str]]] = {"ETF": [], "STOCK": []}
    min_score = profile["min_score_to_buy"]
    for iid, item in analysis_map.items():
        if item["fixture_compliance"] != "SYNTHETIC_PASS" or iid not in prices_usd:
            continue
        sc = composite_score(item, profile["horizon_weights_pct"])
        if sc is None or sc < min_score:
            continue
        candidates[item["kind"]].append((sc, iid))
    for k in candidates:
        candidates[k].sort(key=lambda pair: (-pair[0], pair[1]))

    investable_target_eur = eq * (ONE - profile["min_cash_reserve_pct"])
    target_bucket_eur = {
        "ETF": investable_target_eur * profile["target_etf_pct"],
        "STOCK": investable_target_eur * profile["target_stock_pct"],
    }

    for bucket in ("ETF", "STOCK"):
        if bucket == "STOCK" and stock_buys_paused:
            continue
        max_pos_count = profile["max_etf_positions"] if bucket == "ETF" else profile["max_stock_positions"]
        cap_pct = profile["max_position_pct_etf"] if bucket == "ETF" else profile["max_position_pct_stock"]
        cur_bucket_eur = sum((p.market_value_eur(prices_usd[iid], eur_usd) for iid, p in account.positions.items() if p.kind == bucket), ZERO)
        if target_bucket_eur[bucket] - cur_bucket_eur <= ZERO:
            continue
        held_bucket = {iid for iid, p in account.positions.items() if p.kind == bucket}
        eligible_list = candidates[bucket]
        if not eligible_list:
            continue
        selected: list[tuple[Decimal, str]] = []
        for sc, iid in eligible_list:
            if iid in held_bucket or len(held_bucket | {x[1] for x in selected}) < max_pos_count:
                selected.append((sc, iid))
            if len(selected) >= max_pos_count:
                break
        if not selected:
            continue
        score_sum = sum((sc for sc, _ in selected), ZERO)
        for sc, iid in selected:
            eq_now = account.equity_eur(prices_usd, eur_usd)
            avail_cash = account.cash_eur - q_fee(eq_now * profile["min_cash_reserve_pct"])
            if avail_cash <= ZERO:
                break
            price = prices_usd[iid]
            sector = meta_map[iid]["sector"]
            cur_pos_val = account.positions[iid].market_value_eur(price, eur_usd) if iid in account.positions else ZERO
            pos_room_eur = q_eur(eq_now * cap_pct) - cur_pos_val
            if pos_room_eur <= ZERO:
                continue
            sector_room_eur = pos_room_eur
            if bucket == "STOCK":
                cur_sec_val = account.sector_value_eur(sector, prices_usd, eur_usd)
                sector_room_eur = q_eur(eq_now * profile["max_sector_pct"]) - cur_sec_val
                if sector_room_eur <= ZERO:
                    account.blocked_orders.append({"as_of": as_of, "side": "BUY", "instrument_id": iid, "reason": f"SECTOR_CAP_REACHED:{sector}"})
                    continue
            target_gap_eur = target_bucket_eur[bucket] * (sc / score_sum) - cur_pos_val
            if target_gap_eur <= ZERO:
                continue
            cur_bucket_now = sum((p.market_value_eur(prices_usd[k], eur_usd) for k, p in account.positions.items() if p.kind == bucket), ZERO)
            rem_bucket = target_bucket_eur[bucket] - cur_bucket_now
            if rem_bucket <= ZERO:
                break
            budget_eur = min(avail_cash, pos_room_eur, sector_room_eur, target_gap_eur, rem_bucket)
            if budget_eur <= ZERO:
                continue
            qty = max_affordable_whole_shares(budget_eur, price, eur_usd, account.costs)
            while qty > 0:
                quote = buy_cost_eur(qty, price, eur_usd, account.costs)
                add_val = q_eur((price * Decimal(qty)) / eur_usd)
                fee_drag = quote["total_debit_eur"] - add_val
                post_eq = eq_now - fee_drag
                post_cash = account.cash_eur - quote["total_debit_eur"]
                post_min_cash = q_fee(post_eq * profile["min_cash_reserve_pct"])
                post_pos_ok = post_eq > ZERO and ((cur_pos_val + add_val) / post_eq) <= cap_pct
                post_sec_ok = True
                if bucket == "STOCK":
                    new_sec_val = account.sector_value_eur(sector, prices_usd, eur_usd) + add_val
                    post_sec_ok = post_eq > ZERO and (new_sec_val / post_eq) <= profile["max_sector_pct"]
                if post_cash >= post_min_cash and post_pos_ok and post_sec_ok:
                    break
                qty -= 1
            if qty <= 0:
                account.blocked_orders.append({"as_of": as_of, "side": "BUY", "instrument_id": iid, "reason": "WHOLE_SHARE_EXCEEDS_CAP_OR_BUDGET"})
                continue
            check_quote = buy_cost_eur(qty, price, eur_usd, account.costs)
            if check_quote["notional_eur"] < account.costs.min_order_notional_eur:
                account.blocked_orders.append({
                    "as_of": as_of,
                    "side": "BUY",
                    "instrument_id": iid,
                    "requested_qty": qty,
                    "notional_eur": fmt_dec(check_quote["notional_eur"]),
                    "reason": "ORDER_BELOW_MIN_NOTIONAL",
                })
                continue
            account.buy(
                instrument_id=iid,
                kind=bucket,
                sector=sector,
                qty=qty,
                price_usd=price,
                eur_usd=eur_usd,
                as_of=as_of,
                reason=f"ACTIVE_SCORE_ALLOCATION:{fmt_dec(sc)}",
            )


def simulate_scenario(doc: dict[str, Any]) -> dict[str, Any]:
    doc = must_dict(doc)
    if doc.get("mode") != "FIXTURE":
        raise DataError("simulation de stratégie limitée au mode FIXTURE isolé")
    if doc.get("base_currency") != BASE_CURRENCY:
        raise DataError("devise de compte EUR requise")
    benchmark_id = doc.get("benchmark_instrument_id")
    if not isinstance(benchmark_id, str) or not benchmark_id.startswith("FICT:"):
        raise DataError("benchmark_instrument_id FICT:* requis")
    costs = CostModel.from_dict(doc.get("cost_model"))
    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps or len(steps) > 240:
        raise DataError("liste d'étapes synthétiques (1..240) requise")

    accounts = {pid: Account(pid, costs) for pid in ("PRUDENT", "EQUILIBRE", "DYNAMIQUE", "BENCHMARK_PASSIF")}
    history: dict[str, list[dict[str, Any]]] = {pid: [] for pid in accounts}
    step_summaries: list[dict[str, Any]] = []
    prev_as_of: str | None = None

    for idx, step in enumerate(steps):
        step = must_dict(step)
        as_of = iso_time(step.get("as_of"))
        if prev_as_of is not None and as_of <= prev_as_of:
            raise DataError("chronologie des étapes non strictement croissante")
        prev_as_of = as_of
        contrib = _dec_nonneg(step.get("contribution_eur", "0"), "contribution_eur")
        expected_default = INITIAL_CAPITAL_EUR if idx == 0 else MONTHLY_CONTRIBUTION_EUR
        if step.get("enforce_standard_schedule", True) and contrib != expected_default:
            raise DataError(f"calendrier d'apports non conforme à l'étape {idx}: attendu {expected_default} EUR, reçu {contrib} EUR")
        eur_usd = validate_fx(step.get("fx"), as_of)
        bundle = must_dict(step.get("bundle"))
        raw_instruments = bundle.get("instruments")
        if not isinstance(raw_instruments, list) or not raw_instruments:
            raise DataError("univers d'instruments synthétiques requis")
        meta_map: dict[str, dict[str, Any]] = {}
        for raw_ins in raw_instruments:
            raw_ins = must_dict(raw_ins)
            iid, sector = validate_instrument_meta(raw_ins)
            meta_map[iid] = {"sector": sector, "kind": raw_ins["kind"]}

        analysis_res = analyze_bundle(bundle, as_of)
        analysis_map = {item["instrument_id"]: item for item in analysis_res["instruments"]}
        prices_usd: dict[str, Decimal] = {}
        for iid, item in analysis_map.items():
            lc = item["metrics"]["latest_close"]["value"]
            if lc is not None:
                prices_usd[iid] = Decimal(str(lc))

        purif_events = step.get("purification_events", [])
        if not isinstance(purif_events, list):
            raise DataError("purification_events doit être une liste")
        validated_purif = []
        for ev in purif_events:
            ev = must_dict(ev)
            ev_known = iso_time(ev.get("known_at"))
            ev_end = day(ev.get("period_end"))
            if ev_end > ev_known[:10]:
                raise DataError("purification: fin de période postérieure à la date de connaissance")
            if ev_known > as_of:
                continue
            ev_id = ev.get("obligation_id")
            ev_iid = ev.get("instrument_id")
            if not isinstance(ev_id, str) or not ev_id.strip():
                raise DataError("purification: obligation_id requis")
            if not isinstance(ev_iid, str) or not ev_iid.startswith("FICT:"):
                raise DataError("purification: instrument_id FICT:* requis")
            validated_purif.append({
                "obligation_id": ev_id,
                "instrument_id": ev_iid,
                "period_end": ev_end,
                "per_share_usd": _dec_pos(ev.get("per_share_usd"), "per_share_usd"),
            })

        for pid, account in accounts.items():
            if contrib > ZERO:
                account.deposit(contrib, as_of, "INITIAL_CAPITAL" if idx == 0 else "MONTHLY_CONTRIBUTION")
            for pe in validated_purif:
                account.accrue_purification(
                    obligation_id=pe["obligation_id"],
                    instrument_id=pe["instrument_id"],
                    period_end=pe["period_end"],
                    per_share_usd=pe["per_share_usd"],
                    eur_usd=eur_usd,
                    as_of=as_of,
                )
            process_compliance_and_reviews(account, analysis_map, prices_usd, eur_usd, as_of)
            if account.profile["kind"] == "ACTIVE":
                rebalance_overweight_positions(account, analysis_map, prices_usd, eur_usd, as_of)
                allocate_active_profile(account, analysis_map, meta_map, prices_usd, eur_usd, as_of)
            else:
                allocate_passive_benchmark(account, benchmark_id, analysis_map, meta_map, prices_usd, eur_usd, as_of)
            history[pid].append(account.snapshot(prices_usd, eur_usd, as_of))

        step_summaries.append({
            "step_index": idx,
            "as_of": as_of,
            "contribution_eur": fmt_dec(contrib),
            "eur_usd": fmt_dec(eur_usd, 6),
            "eligible_count": sum(1 for x in analysis_map.values() if x["fixture_compliance"] == "SYNTHETIC_PASS"),
            "blocked_count": sum(1 for x in analysis_map.values() if x["fixture_compliance"] == "SYNTHETIC_BLOCK"),
            "unknown_count": sum(1 for x in analysis_map.values() if x["fixture_compliance"] == "SYNTHETIC_UNKNOWN"),
        })

    bench_final = history["BENCHMARK_PASSIF"][-1]
    bench_eq = Decimal(bench_final["equity_eur"])
    bench_net = Decimal(bench_final["net_equity_after_purification_eur"])
    account_reports: dict[str, Any] = {}
    comparison: list[dict[str, Any]] = []
    for pid, account in accounts.items():
        final_snap = history[pid][-1]
        eq = Decimal(final_snap["equity_eur"])
        net_eq = Decimal(final_snap["net_equity_after_purification_eur"])
        comparison.append({
            "account": pid,
            "name": account.profile["name"],
            "total_contributed_eur": final_snap["total_contributed_eur"],
            "final_equity_eur": final_snap["equity_eur"],
            "final_cash_eur": final_snap["cash_eur"],
            "cash_weight_pct": final_snap["cash_weight_pct"],
            "total_pnl_eur": final_snap["total_pnl_eur"],
            "total_return_on_contributed_pct": final_snap["total_return_on_contributed_pct"],
            "max_drawdown_pct": final_snap["max_drawdown_pct"],
            "total_commission_eur": final_snap["total_commission_eur"],
            "total_fx_fee_eur": final_snap["total_fx_fee_eur"],
            "purification_accrued_eur": final_snap["purification_accrued_eur"],
            "net_equity_after_purification_eur": final_snap["net_equity_after_purification_eur"],
            "vs_benchmark_equity_eur": fmt_dec(eq - bench_eq),
            "vs_benchmark_net_eur": fmt_dec(net_eq - bench_net),
            "trades_count": sum(1 for e in account.ledger if e["type"] in ("BUY", "SELL", "SELL_COMPLIANCE_EXIT")),
            "compliance_exits_count": sum(1 for e in account.ledger if e["type"] == "SELL_COMPLIANCE_EXIT"),
            "blocked_orders_count": len(account.blocked_orders),
            "alerts_count": len(account.alerts),
        })
        account_reports[pid] = {
            "profile": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in account.profile.items()},
            "final_snapshot": final_snap,
            "history": history[pid],
            "ledger": account.ledger,
            "blocked_orders": account.blocked_orders,
            "alerts": account.alerts,
        }

    return {
        "version": VERSION,
        "policy_id": POLICY_ID,
        "analysis_version": ANALYSIS_VERSION,
        "mode": "FIXTURE",
        "simulation_scope": "SYNTHETIC_FIXTURE_ONLY",
        "base_currency": BASE_CURRENCY,
        "benchmark_instrument_id": benchmark_id,
        "input_sha256": digest(doc),
        "cost_model": costs.to_dict(),
        "steps_count": len(steps),
        "steps_summary": step_summaries,
        "comparison": comparison,
        "accounts": account_reports,
        "invariants_verified": {
            "independent_accounts": True,
            "identical_cashflows_across_all_4_accounts": True,
            "zero_leverage_tx01": True,
            "zero_short_selling_tx02": True,
            "settlement_possession_enforced_tx03": True,
            "no_derivatives_or_lending_tx04": True,
            "zero_cash_interest_tx07": True,
            "whole_shares_only": True,
            "exact_decimal_ledger": True,
        },
        "broker_connected": False,
        "purchase_real": False,
        "real_order_execution": False,
    }


def real_strategy_audit(db_path: str | Path, as_of: str) -> dict[str, Any]:
    a = iso_time(as_of)
    c = read_only_db(db_path)
    try:
        p4_audit = real_audit(c, a)
    finally:
        c.close()
    blocking_prerequisites = [
        "qualified_point_in_time_total_return_series_missing",
        "qualified_exchange_calendars_and_corporate_actions_missing",
        "qualified_point_in_time_eur_usd_fx_series_missing",
        "normalized_financial_statements_and_market_cap_missing",
        "shariah_compliance_real_verification_unqualified",
        "etf_screening_etf01_to_etf10_unresolved",
        "settlement_and_custody_tx03_broker_rules_unverified",
        "purification_registry_real_data_missing",
    ]
    accounts_status = {
        pid: {
            "name": prof["name"],
            "initial_capital_eur": fmt_dec(INITIAL_CAPITAL_EUR),
            "monthly_contribution_eur": fmt_dec(MONTHLY_CONTRIBUTION_EUR),
            "status": "BLOCKED_UNQUALIFIED_REAL_DATA",
            "eligible_real_instruments": 0,
            "orders_emitted": 0,
            "purchase_real": False,
            "purchase_simulated": False,
        }
        for pid, prof in PROFILES.items()
    }
    return {
        "version": VERSION,
        "policy_id": POLICY_ID,
        "as_of": a,
        "mode": "RESEARCH",
        "real_instruments_audited": len(p4_audit["instruments"]),
        "real_instruments_scored": sum(1 for ins in p4_audit["instruments"] if any(h["score"] is not None for h in ins["horizons"].values())),
        "real_instruments_strategy_eligible": 0,
        "accounts": accounts_status,
        "blocking_prerequisites": blocking_prerequisites,
        "phase4_audit_summary": [
            {"instrument_id": ins["instrument_id"], "kind": ins["kind"], "compliance_status": ins["compliance_status"], "research_status": ins["research_status"]}
            for ins in p4_audit["instruments"]
        ],
        "broker_connected": False,
        "purchase_real": False,
        "purchase_simulated": False,
        "real_order_execution": False,
    }
