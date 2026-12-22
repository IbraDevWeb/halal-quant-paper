"""Phase 6 CLI: deterministic historical backtesting on fixtures or real-data audit."""
import argparse, json, sqlite3
from pathlib import Path
from .data import DataError, strict_json
from .backtest import real_backtest_audit, run_backtest


def main(argv=None):
    p = argparse.ArgumentParser(description="HALAL QUANT AI 0.6 — backtesting historique (hors ordre réel)")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("run-fixtures"); a.add_argument("file"); a.add_argument("--no-sensitivity", action="store_true")
    b = sub.add_parser("audit-real"); b.add_argument("--db", required=True); b.add_argument("--as-of", required=True)
    args = p.parse_args(argv)
    try:
        if args.cmd == "run-fixtures":
            r = run_backtest(strict_json(Path(args.file).read_bytes()), run_cost_sensitivity=not args.no_sensitivity)
        else:
            r = real_backtest_audit(args.db, args.as_of)
        print(json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False))
    except (DataError, KeyError, TypeError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, f"Bloqué : {exc}\n")


if __name__ == "__main__":
    main()
