"""Unified CLI for HALAL QUANT AI v0.8.0 (Phases 2 through 8)."""
import argparse, json
from pathlib import Path
from . import __version__
from .data import DataError, strict_json
from .backtest import real_backtest_audit, run_backtest
from .execution import evaluate_readiness
from .simulator import get_status, init_simulator, run_autonomous_feed, set_kill_switch
from .strategy import real_strategy_audit, simulate_scenario

ROADMAP = [
    {"phase": 1, "name": "Cadrage", "status": "TERMINÉ"},
    {"phase": 2, "name": "Conformité islamique", "status": "LIVRÉ (v0.2.0 — dossiers fictifs)"},
    {"phase": 3, "name": "Infrastructure et données", "status": "LIVRÉ (v0.3.0 — pilote documentaire)"},
    {"phase": 4, "name": "Analyse financière", "status": "LIVRÉ (v0.4.0 — fixtures + audit réel)"},
    {"phase": 5, "name": "Stratégies d'investissement", "status": "LIVRÉ (v0.5.0 — 4 comptes EUR indépendants)"},
    {"phase": 6, "name": "Backtesting historique", "status": "LIVRÉ (v0.6.0 — TWRR/XIRR/OOS/stress coûts)"},
    {"phase": 7, "name": "Simulation autonome", "status": "LIVRÉ (v0.7.0 — runtime SQLite + kill-switch)"},
    {"phase": 8, "name": "Investissement réel automatisé", "status": "ARCHITECTURE LIVRÉE — VERROUILLÉE FAIL-CLOSED (v0.8.0)"},
]


def main(argv=None):
    p = argparse.ArgumentParser(description=f"HALAL QUANT AI v{__version__} — CLI unifiée du bot")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("roadmap")
    s5 = sub.add_parser("phase5-simulate"); s5.add_argument("file")
    s6 = sub.add_parser("phase6-backtest"); s6.add_argument("file")
    s7i = sub.add_parser("phase7-init"); s7i.add_argument("--db", required=True); s7i.add_argument("--benchmark", default="FICT:ETF_CORE")
    s7r = sub.add_parser("phase7-run"); s7r.add_argument("--db", required=True); s7r.add_argument("file")
    s7s = sub.add_parser("phase7-status"); s7s.add_argument("--db", required=True)
    s7k = sub.add_parser("phase7-kill"); s7k.add_argument("--db", required=True); s7k.add_argument("state", choices=["on", "off"]); s7k.add_argument("--reason", default="")
    s8 = sub.add_parser("phase8-readiness"); s8.add_argument("checklist_file", nargs="?")
    aud = sub.add_parser("audit-real"); aud.add_argument("--db", required=True); aud.add_argument("--as-of", required=True)
    args = p.parse_args(argv)
    try:
        if args.cmd == "roadmap":
            r = {"version": __version__, "roadmap": ROADMAP, "live_trading_locked": True}
        elif args.cmd == "phase5-simulate":
            r = simulate_scenario(strict_json(Path(args.file).read_bytes()))
        elif args.cmd == "phase6-backtest":
            r = run_backtest(strict_json(Path(args.file).read_bytes()))
        elif args.cmd == "phase7-init":
            r = init_simulator(args.db, benchmark_instrument_id=args.benchmark)
        elif args.cmd == "phase7-run":
            r = run_autonomous_feed(args.db, strict_json(Path(args.file).read_bytes()))
        elif args.cmd == "phase7-status":
            r = get_status(args.db)
        elif args.cmd == "phase7-kill":
            r = set_kill_switch(args.db, args.state == "on", args.reason)
        elif args.cmd == "phase8-readiness":
            doc = strict_json(Path(args.checklist_file).read_bytes()) if args.checklist_file else {}
            r = evaluate_readiness(doc)
        else:
            r = {
                "phase5_real_audit": real_strategy_audit(args.db, args.as_of),
                "phase6_real_audit": real_backtest_audit(args.db, args.as_of),
                "phase8_readiness": evaluate_readiness({}),
            }
        print(json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False))
    except (DataError, KeyError, TypeError, OSError) as exc:
        p.exit(2, f"Bloqué : {exc}\n")


if __name__ == "__main__":
    main()
