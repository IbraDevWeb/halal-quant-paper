"""Phase 8: fail-closed live automated investment gateway & readiness architecture.

Implements:
- 12-point pre-live ReadinessGate (Shariah sign-off, licensed point-in-time data,
  ETF-01..10 resolution, TX-01..TX-07 broker contract attestations, OOS backtest,
  autonomous paper-simulation burn-in, kill-switch, and operator risk caps).
- BrokerAdapter interface with a deterministic DryRunBrokerAdapter and a
  hard-locked LiveBrokerAdapter stub (no real credentials, no outbound live HTTP
  order transmitter shipped in this offline package).
- ExecutionGateway with fresh pre-trade compliance check, TX-01/02/03/04/07
  hard guards, daily notional/count caps, client_order_id idempotency, and an
  append-only SHA-256 chained SQLite audit log.
- Ledger-vs-Broker reconciliation engine that auto-arms the kill-switch on any
  cash or whole-share mismatch.
"""
from __future__ import annotations

import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from .data import DataError, canonical, dec, digest, iso_time, now
from .strategy import (
    ZERO,
    CostModel,
    buy_cost_eur,
    fmt_dec,
    q_eur,
    sell_proceeds_eur,
)

VERSION = "0.8.0"
POLICY_ID = "HQ-EXECUTION-0.8.0"
MIN_PAPER_CYCLES_REQUIRED = 6


class LiveExecutionLockedError(DataError):
    """Raised whenever live order execution is attempted while any safety gate is closed."""


@dataclass(frozen=True)
class RiskLimits:
    max_single_order_eur: Decimal = Decimal("500.00")
    max_daily_notional_eur: Decimal = Decimal("1000.00")
    max_daily_orders: int = 5
    max_price_age_days: int = 7

    def __post_init__(self) -> None:
        if self.max_single_order_eur <= ZERO or self.max_daily_notional_eur <= ZERO:
            raise DataError("limites notionnelles strictement positives requises")
        if type(self.max_daily_orders) is not int or self.max_daily_orders <= 0:
            raise DataError("max_daily_orders entier positif requis")


@dataclass(frozen=True)
class BrokerAccountState:
    account_id: str
    currency: str
    cash_eur: Decimal
    margin_enabled: bool
    short_selling_enabled: bool
    securities_lending_enabled: bool
    cash_interest_rate: Decimal
    positions: dict[str, int]           # instrument_id -> total whole shares
    settled_positions: dict[str, int]   # instrument_id -> settled whole shares (TX-03)

    def assert_shariah_contract(self) -> None:
        if self.currency != "EUR":
            raise DataError("compte courtier EUR requis")
        if self.margin_enabled:
            raise DataError("TX-01: compte sur marge strictement interdit")
        if self.short_selling_enabled:
            raise DataError("TX-02: vente à découvert activée sur le compte courtier interdite")
        if self.securities_lending_enabled:
            raise DataError("TX-04: prêt de titres activé sur le compte courtier interdit")
        if self.cash_interest_rate != ZERO:
            raise DataError("TX-07: rémunération des espèces à intérêt interdite")
        if self.cash_eur < ZERO:
            raise DataError("TX-01: solde espèces négatif chez le courtier")
        for iid, qty in self.positions.items():
            if type(qty) is not int or qty < 0:
                raise DataError(f"TX-02/entier: position courtier invalide pour {iid}")


@dataclass(frozen=True)
class OrderIntent:
    client_order_id: str
    account_id: str
    instrument_id: str
    side: str                       # BUY | SELL | SELL_COMPLIANCE_EXIT
    qty: int
    reference_price_usd: Decimal
    eur_usd: Decimal
    as_of: str
    compliance_status: str          # Must be freshly evaluated at as_of!
    compliance_checked_at: str
    is_derivative: bool = False
    uses_leverage: bool = False
    securities_lending: bool = False
    reason: str = ""


@dataclass(frozen=True)
class ExecutionReceipt:
    broker_order_id: str
    client_order_id: str
    mode: str                       # DRY_RUN | LIVE_BLOCKED
    status: str                     # FILLED_DRY_RUN | REJECTED
    instrument_id: str
    side: str
    qty: int
    exec_price_usd: Decimal
    notional_eur: Decimal
    commission_eur: Decimal
    fx_fee_eur: Decimal
    net_cash_delta_eur: Decimal
    executed_at: str
    real_order_sent: bool = False


class BrokerAdapter(ABC):
    """Abstract interface for any future licensed, Shariah-compliant cash-only broker plugin."""

    @property
    @abstractmethod
    def adapter_mode(self) -> str:
        ...

    @abstractmethod
    def get_account_state(self, account_id: str) -> BrokerAccountState:
        ...

    @abstractmethod
    def submit_order(self, intent: OrderIntent) -> ExecutionReceipt:
        ...


class DryRunBrokerAdapter(BrokerAdapter):
    """Offline deterministic dry-run broker for Phase 8 end-to-end integration testing."""

    def __init__(self, initial_state: BrokerAccountState, costs: CostModel | None = None) -> None:
        initial_state.assert_shariah_contract()
        self._costs = costs or CostModel()
        self._cash = initial_state.cash_eur
        self._positions = dict(initial_state.positions)
        self._settled = dict(initial_state.settled_positions)
        self._account_id = initial_state.account_id
        self._orders: dict[str, ExecutionReceipt] = {}

    @property
    def adapter_mode(self) -> str:
        return "DRY_RUN"

    def get_account_state(self, account_id: str) -> BrokerAccountState:
        if account_id != self._account_id:
            raise DataError(f"compte dry-run inconnu: {account_id}")
        return BrokerAccountState(
            account_id=self._account_id,
            currency="EUR",
            cash_eur=self._cash,
            margin_enabled=False,
            short_selling_enabled=False,
            securities_lending_enabled=False,
            cash_interest_rate=ZERO,
            positions=dict(self._positions),
            settled_positions=dict(self._settled),
        )

    def submit_order(self, intent: OrderIntent) -> ExecutionReceipt:
        if intent.client_order_id in self._orders:
            return self._orders[intent.client_order_id]
        if not intent.instrument_id.startswith("FICT:"):
            raise DataError("DryRunBrokerAdapter limité aux instruments FICT:*")
        if intent.side == "BUY":
            q = buy_cost_eur(intent.qty, intent.reference_price_usd, intent.eur_usd, self._costs)
            debit = q["total_debit_eur"]
            if debit > self._cash:
                raise DataError("TX-01: trésorerie dry-run insuffisante")
            self._cash -= debit
            self._positions[intent.instrument_id] = self._positions.get(intent.instrument_id, 0) + intent.qty
            receipt = ExecutionReceipt(
                broker_order_id="DRY-" + digest([intent.client_order_id, "BUY"])[:16],
                client_order_id=intent.client_order_id,
                mode="DRY_RUN",
                status="FILLED_DRY_RUN",
                instrument_id=intent.instrument_id,
                side="BUY",
                qty=intent.qty,
                exec_price_usd=q["exec_price_usd"],
                notional_eur=q["notional_eur"],
                commission_eur=q["commission_eur"],
                fx_fee_eur=q["fx_fee_eur"],
                net_cash_delta_eur=-debit,
                executed_at=intent.as_of,
                real_order_sent=False,
            )
        elif intent.side in ("SELL", "SELL_COMPLIANCE_EXIT"):
            held = self._positions.get(intent.instrument_id, 0)
            settled = self._settled.get(intent.instrument_id, 0)
            if intent.qty > held:
                raise DataError("TX-02: vente à découvert refusée par DryRunBrokerAdapter")
            if intent.qty > settled:
                raise DataError("TX-03: titres non réglés refusés par DryRunBrokerAdapter")
            q = sell_proceeds_eur(intent.qty, intent.reference_price_usd, intent.eur_usd, self._costs)
            credit = q["net_credit_eur"]
            self._cash += credit
            new_held = held - intent.qty
            new_settled = settled - intent.qty
            if new_held == 0:
                self._positions.pop(intent.instrument_id, None)
                self._settled.pop(intent.instrument_id, None)
            else:
                self._positions[intent.instrument_id] = new_held
                self._settled[intent.instrument_id] = new_settled
            receipt = ExecutionReceipt(
                broker_order_id="DRY-" + digest([intent.client_order_id, "SELL"])[:16],
                client_order_id=intent.client_order_id,
                mode="DRY_RUN",
                status="FILLED_DRY_RUN",
                instrument_id=intent.instrument_id,
                side=intent.side,
                qty=intent.qty,
                exec_price_usd=q["exec_price_usd"],
                notional_eur=q["gross_eur"],
                commission_eur=q["commission_eur"],
                fx_fee_eur=q["fx_fee_eur"],
                net_cash_delta_eur=credit,
                executed_at=intent.as_of,
                real_order_sent=False,
            )
        else:
            raise DataError(f"sens d'ordre inconnu: {intent.side}")
        self._orders[intent.client_order_id] = receipt
        return receipt


class LockedLiveBrokerAdapter(BrokerAdapter):
    """Fail-closed live broker placeholder: guarantees zero real network orders in v0.8 offline build."""

    @property
    def adapter_mode(self) -> str:
        return "LIVE"

    def get_account_state(self, account_id: str) -> BrokerAccountState:
        raise LiveExecutionLockedError("aucun connecteur courtier réel certifié n'est branché dans le package hors ligne v0.8")

    def submit_order(self, intent: OrderIntent) -> ExecutionReceipt:
        raise LiveExecutionLockedError("exécution d'ordre réel verrouillée : connecteur courtier réel certifié et clés opérateur absents")


def evaluate_readiness(checklist: dict[str, Any]) -> dict[str, Any]:
    """Evaluate all 12 mandatory fail-closed gates before any real-money activation."""
    if not isinstance(checklist, dict):
        raise DataError("dossier checklist objet requis")
    gates = [
        ("G01_SHARIAH_EXPERT_SIGNOFF", checklist.get("shariah_expert_signoff_verified") is True, "Revue et signature religieuse indépendante du référentiel et des règles requises."),
        ("G02_REAL_DATA_LICENSED_PIT", checklist.get("real_point_in_time_data_licensed") is True, "Flux réels point-in-time (cours TRI, actions corporate, FX EUR/USD, bilans) qualifiés requis."),
        ("G03_ETF_SCREENING_RESOLVED", checklist.get("etf_screening_etf01_etf10_resolved") is True, "Grille ETF-01 à ETF-10 (prêt de titres, cash, purification fonds) non résolue."),
        ("G04_TX01_BROKER_CASH_ONLY", checklist.get("broker_margin_disabled_verified") is True, "Attestation courtier compte comptant sans marge ni découvert (TX-01) requise."),
        ("G05_TX02_BROKER_NO_SHORT", checklist.get("broker_short_selling_disabled_verified") is True, "Blocage technique de la vente à découvert chez le courtier (TX-02) requis."),
        ("G06_TX03_SETTLEMENT_CONFIRMED", checklist.get("broker_settlement_possession_verified") is True, "Convention de règlement/possession (TX-03) validée avec le courtier et l'expert requise."),
        ("G07_TX04_NO_LENDING_DERIVATIVES", checklist.get("broker_securities_lending_disabled_verified") is True, "Désactivation contractuelle du prêt de titres et dérivés (TX-04) requise."),
        ("G08_TX07_ZERO_CASH_INTEREST", checklist.get("broker_zero_cash_interest_verified") is True, "Absence de rémunération à intérêt du solde espèces (TX-07) requise."),
        ("G09_PHASE6_REAL_OOS_BACKTEST", checklist.get("phase6_real_oos_backtest_passed") is True, "Validation backtesting hors échantillon sur données réelles qualifiées requise."),
        ("G10_PHASE7_PAPER_BURNIN", type(checklist.get("phase7_paper_cycles_completed")) is int and checklist["phase7_paper_cycles_completed"] >= MIN_PAPER_CYCLES_REQUIRED and checklist.get("phase7_invariant_errors") == 0, f"Minimum {MIN_PAPER_CYCLES_REQUIRED} cycles de simulation autonome sans erreur d'invariant requis."),
        ("G11_KILL_SWITCH_INACTIVE", checklist.get("kill_switch_active") is False, "Le coupe-circuit d'urgence (kill-switch) est actif ou non vérifié."),
        ("G12_LIVE_BROKER_PLUGIN_CERTIFIED", checklist.get("live_broker_plugin_certified") is True, "Connecteur courtier réel audité et explicitement activé par l'opérateur requis."),
    ]
    passed = [gid for gid, ok, _ in gates if ok]
    failed = [{"gate": gid, "reason": msg} for gid, ok, msg in gates if not ok]
    return {
        "version": VERSION,
        "policy_id": POLICY_ID,
        "evaluated_at": now(),
        "ready_for_live": len(failed) == 0,
        "passed_count": len(passed),
        "total_gates": len(gates),
        "passed_gates": passed,
        "failed_gates": failed,
        "real_orders_enabled": False,
    }


EXEC_AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS exec_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exec_audit(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    client_order_id TEXT UNIQUE NOT NULL,
    as_of TEXT NOT NULL,
    mode TEXT NOT NULL,
    account_id TEXT NOT NULL,
    instrument_id TEXT NOT NULL,
    side TEXT NOT NULL,
    qty INTEGER NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    prev_sha256 TEXT NOT NULL,
    entry_sha256 TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS prevent_update_exec_audit BEFORE UPDATE ON exec_audit BEGIN SELECT RAISE(ABORT, 'exec audit append-only'); END;
CREATE TRIGGER IF NOT EXISTS prevent_delete_exec_audit BEFORE DELETE ON exec_audit BEGIN SELECT RAISE(ABORT, 'exec audit append-only'); END;
"""


class ExecutionGateway:
    """Fail-closed order router enforcing Shariah, TX-01..07, risk limits, idempotency & audit."""

    def __init__(
        self,
        audit_db_path: str | Path,
        broker: BrokerAdapter,
        *,
        limits: RiskLimits | None = None,
        readiness_checklist: dict[str, Any] | None = None,
    ) -> None:
        self.db_path = Path(audit_db_path)
        self.broker = broker
        self.limits = limits or RiskLimits()
        self.readiness_checklist = readiness_checklist or {}
        with self._conn() as c:
            c.executescript(EXEC_AUDIT_SCHEMA)
            c.execute("INSERT OR IGNORE INTO exec_meta VALUES('kill_switch', '0')")
            c.execute("INSERT OR IGNORE INTO exec_meta VALUES('kill_switch_reason', '')")
            c.execute("INSERT OR IGNORE INTO exec_meta VALUES('last_hash', 'GENESIS:EXEC')")
            c.commit()

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(str(self.db_path))
        c.row_factory = sqlite3.Row
        return c

    def set_kill_switch(self, active: bool, reason: str = "") -> None:
        with self._conn() as c:
            c.execute("UPDATE exec_meta SET value=? WHERE key='kill_switch'", ("1" if active else "0",))
            c.execute("UPDATE exec_meta SET value=? WHERE key='kill_switch_reason'", (reason[:500],))
            c.commit()

    def is_kill_switch_active(self) -> tuple[bool, str]:
        with self._conn() as c:
            ks = c.execute("SELECT value FROM exec_meta WHERE key='kill_switch'").fetchone()[0]
            rs = c.execute("SELECT value FROM exec_meta WHERE key='kill_switch_reason'").fetchone()[0]
            return ks == "1", rs

    def _record_audit(self, intent: OrderIntent, status: str, detail: str, payload: dict[str, Any]) -> None:
        with self._conn() as c:
            prev = c.execute("SELECT value FROM exec_meta WHERE key='last_hash'").fetchone()[0]
            body = {
                "client_order_id": intent.client_order_id,
                "as_of": intent.as_of,
                "mode": self.broker.adapter_mode,
                "account_id": intent.account_id,
                "instrument_id": intent.instrument_id,
                "side": intent.side,
                "qty": intent.qty,
                "status": status,
                "detail": detail,
                "payload": payload,
                "prev_sha256": prev,
            }
            h = digest(body)
            c.execute(
                "INSERT INTO exec_audit(client_order_id,as_of,mode,account_id,instrument_id,side,qty,status,detail,payload_json,prev_sha256,entry_sha256) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (intent.client_order_id, intent.as_of, self.broker.adapter_mode, intent.account_id, intent.instrument_id, intent.side, intent.qty, status, detail, canonical(payload), prev, h),
            )
            c.execute("UPDATE exec_meta SET value=? WHERE key='last_hash'", (h,))
            c.commit()

    def _reject(self, intent: OrderIntent, reason: str) -> ExecutionReceipt:
        self._record_audit(intent, "REJECTED", reason, {"reason": reason})
        return ExecutionReceipt(
            broker_order_id="",
            client_order_id=intent.client_order_id,
            mode=self.broker.adapter_mode,
            status="REJECTED",
            instrument_id=intent.instrument_id,
            side=intent.side,
            qty=intent.qty,
            exec_price_usd=ZERO,
            notional_eur=ZERO,
            commission_eur=ZERO,
            fx_fee_eur=ZERO,
            net_cash_delta_eur=ZERO,
            executed_at=intent.as_of,
            real_order_sent=False,
        )

    def execute_intent(self, intent: OrderIntent) -> ExecutionReceipt:
        iso_time(intent.as_of)
        iso_time(intent.compliance_checked_at)

        # 0) Idempotency check
        with self._conn() as c:
            prev = c.execute("SELECT status, detail, payload_json FROM exec_audit WHERE client_order_id=?", (intent.client_order_id,)).fetchone()
            if prev is not None:
                raise DataError(f"client_order_id déjà traité (idempotence): {intent.client_order_id}")

        # 1) Kill-switch guard
        ks_on, ks_reason = self.is_kill_switch_active()
        if ks_on:
            return self._reject(intent, f"KILL_SWITCH_ACTIVE:{ks_reason}")

        # 2) Live readiness gate (strictly fail-closed for LIVE mode)
        if self.broker.adapter_mode == "LIVE":
            rd = evaluate_readiness(self.readiness_checklist)
            if not rd["ready_for_live"]:
                return self._reject(intent, f"LIVE_READINESS_LOCKED:{len(rd['failed_gates'])}_gates_failed")

        # 3) Basic order & TX-04 guards
        if type(intent.qty) is not int or intent.qty <= 0:
            return self._reject(intent, "WHOLE_POSITIVE_SHARES_REQUIRED")
        if intent.side not in ("BUY", "SELL", "SELL_COMPLIANCE_EXIT"):
            return self._reject(intent, "INVALID_SIDE")
        if intent.is_derivative or intent.uses_leverage or intent.securities_lending:
            return self._reject(intent, "TX04_PROHIBITED_INSTRUMENT_OR_FEATURE")

        # 4) Fresh compliance re-check before BUY (never stale/cached!)
        if intent.side == "BUY":
            if intent.compliance_checked_at != intent.as_of:
                return self._reject(intent, "COMPLIANCE_RECHECK_NOT_FRESH")
            if intent.compliance_status not in ("SYNTHETIC_PASS", "ELIGIBLE_SIMULATION", "CERTIFIED_HALAL_LIVE"):
                return self._reject(intent, f"COMPLIANCE_GATE_BLOCKED:{intent.compliance_status}")

        # 5) Broker account contract verification (TX-01, TX-02, TX-04, TX-07)
        try:
            bstate = self.broker.get_account_state(intent.account_id)
            bstate.assert_shariah_contract()
        except DataError as exc:
            return self._reject(intent, f"BROKER_CONTRACT_BLOCKED:{exc}")

        # 6) Position & cash guards
        est_notional_eur = q_eur((intent.reference_price_usd * Decimal(intent.qty)) / intent.eur_usd)
        if intent.side == "BUY":
            if est_notional_eur > bstate.cash_eur:
                return self._reject(intent, "TX01_INSUFFICIENT_CASH")
            if est_notional_eur > self.limits.max_single_order_eur:
                return self._reject(intent, "RISK_CAP_MAX_SINGLE_ORDER_EXCEEDED")
        else:
            held = bstate.positions.get(intent.instrument_id, 0)
            settled = bstate.settled_positions.get(intent.instrument_id, 0)
            if intent.qty > held:
                return self._reject(intent, "TX02_SHORT_SELLING_BLOCKED")
            if intent.qty > settled:
                return self._reject(intent, "TX03_UNSETTLED_SELL_BLOCKED")

        # 7) Daily order count & notional caps (compliance exits bypass discretionary buy caps)
        if intent.side != "SELL_COMPLIANCE_EXIT":
            day_prefix = intent.as_of[:10]
            with self._conn() as c:
                rows = c.execute(
                    "SELECT payload_json FROM exec_audit WHERE as_of LIKE ? AND status LIKE 'FILLED%'",
                    (day_prefix + "%",),
                ).fetchall()
            if len(rows) >= self.limits.max_daily_orders:
                return self._reject(intent, "RISK_CAP_MAX_DAILY_ORDERS_EXCEEDED")
            used_notional = ZERO
            import json
            for r in rows:
                p = json.loads(r["payload_json"])
                used_notional += Decimal(p.get("notional_eur", "0"))
            if used_notional + est_notional_eur > self.limits.max_daily_notional_eur:
                return self._reject(intent, "RISK_CAP_MAX_DAILY_NOTIONAL_EXCEEDED")

        # 8) Submit to broker adapter
        try:
            receipt = self.broker.submit_order(intent)
        except DataError as exc:
            return self._reject(intent, f"BROKER_SUBMISSION_BLOCKED:{exc}")

        self._record_audit(
            intent,
            receipt.status,
            intent.reason or "EXECUTED",
            {
                "broker_order_id": receipt.broker_order_id,
                "exec_price_usd": fmt_dec(receipt.exec_price_usd, 6),
                "notional_eur": fmt_dec(receipt.notional_eur),
                "commission_eur": fmt_dec(receipt.commission_eur),
                "fx_fee_eur": fmt_dec(receipt.fx_fee_eur),
                "net_cash_delta_eur": fmt_dec(receipt.net_cash_delta_eur),
                "real_order_sent": receipt.real_order_sent,
            },
        )
        return receipt

    def reconcile(
        self,
        *,
        account_id: str,
        ledger_cash_eur: Decimal,
        ledger_positions: dict[str, int],
        cash_tolerance_eur: Decimal = Decimal("0.01"),
    ) -> dict[str, Any]:
        """Compare internal ledger against broker state; auto-arm kill-switch on mismatch."""
        bstate = self.broker.get_account_state(account_id)
        bstate.assert_shariah_contract()
        mismatches: list[dict[str, Any]] = []
        cash_diff = abs(ledger_cash_eur - bstate.cash_eur)
        if cash_diff > cash_tolerance_eur:
            mismatches.append({
                "type": "CASH_MISMATCH",
                "ledger_cash_eur": fmt_dec(ledger_cash_eur),
                "broker_cash_eur": fmt_dec(bstate.cash_eur),
                "diff_eur": fmt_dec(cash_diff),
            })
        all_ids = sorted(set(ledger_positions) | set(bstate.positions))
        for iid in all_ids:
            lq = ledger_positions.get(iid, 0)
            bq = bstate.positions.get(iid, 0)
            if lq != bq:
                mismatches.append({
                    "type": "POSITION_MISMATCH",
                    "instrument_id": iid,
                    "ledger_qty": lq,
                    "broker_qty": bq,
                })
        ok = len(mismatches) == 0
        if not ok:
            self.set_kill_switch(True, f"AUTO_KILL_RECONCILIATION_MISMATCH:{len(mismatches)}")
        return {
            "account_id": account_id,
            "reconciled": ok,
            "mismatches": mismatches,
            "kill_switch_armed": not ok,
        }
