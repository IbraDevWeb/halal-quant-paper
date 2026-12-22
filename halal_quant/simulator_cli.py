"""Phase 7 CLI: persistent autonomous paper-trading simulator."""
import argparse, json, sqlite3
from pathlib import Path
from .data import DataError, strict_json
from .simulator import get_status, init_simulator, run_autonomous_feed, run_cycle, set_kill_switch


def main(argv=None):
    p = argparse.ArgumentParser(description="HALAL QUANT AI 0.7 — simulation autonome (hors ordre réel)")
    p.add_argument("--db", required=True)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("init")
    a.add_argument("--benchmark", default="FICT:ETF_CORE")
    b = sub.add_parser("run-feed")
    b.add_argument("file")
    b.add_argument("--max-cycles", type=int, default=None)
    c = sub.add_parser("run-step")
    c.add_argument("file")
    sub.add_parser("status")
    k = sub.add_parser("kill-switch")
    k.add_argument("state", choices=["on", "off"])
    k.add_argument("--reason", default="")
    args = p.parse_args(argv)
    try:
        if args.cmd == "init":
            r = init_simulator(args.db, benchmark_instrument_id=args.benchmark)
        elif args.cmd == "run-feed":
            r = run_autonomous_feed(args.db, strict_json(Path(args.file).read_bytes()), max_cycles=args.max_cycles)
        elif args.cmd == "run-step":
            r = run_cycle(args.db, strict_json(Path(args.file).read_bytes()))
        elif args.cmd == "status":
            r = get_status(args.db)
        else:
            r = set_kill_switch(args.db, args.state == "on", args.reason)
        print(json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False))
    except (DataError, KeyError, TypeError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, f"Bloqué : {exc}\n")


if __name__ == "__main__":
    main()
