"""Phase 5 CLI: isolated synthetic strategy simulation or read-only real audit."""
import argparse, json, sqlite3
from pathlib import Path
from .data import DataError, strict_json
from .strategy import real_strategy_audit, simulate_scenario


def main(argv=None):
    p = argparse.ArgumentParser(description="HALAL QUANT AI 0.5 — stratégies (simulation synthétique / audit réel)")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("simulate-fixtures"); a.add_argument("file")
    b = sub.add_parser("audit-real"); b.add_argument("--db", required=True); b.add_argument("--as-of", required=True)
    args = p.parse_args(argv)
    try:
        r = simulate_scenario(strict_json(Path(args.file).read_bytes())) if args.cmd == "simulate-fixtures" else real_strategy_audit(args.db, args.as_of)
        print(json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False))
    except (DataError, KeyError, TypeError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, f"Bloqué : {exc}\n")


if __name__ == "__main__":
    main()
