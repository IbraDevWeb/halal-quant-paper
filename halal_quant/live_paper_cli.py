"""CLI for HALAL QUANT AI v0.9.0 — Forward Paper-Trading on real EOD prices."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from .dashboard_gen import generate_dashboard_html
from .data import DataError
from .live_paper import (
    build_report_data,
    init_live_paper,
    run_daily_paper_cycle,
    set_lp_kill_switch,
)


def main(argv=None):
    p = argparse.ArgumentParser(description="HALAL QUANT AI v0.9 — Bot de simulation quotidienne sur vrais cours (0 € réel)")
    p.add_argument("--db", default="live_paper_bot.sqlite")
    p.add_argument("--watchlist", default="watchlist_shariah.json")
    p.add_argument("--dashboard", default="dashboard.html")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")
    rt = sub.add_parser("run-today")
    rt.add_argument("--as-of-day", default=None, help="Date YYYY-MM-DD (défaut : aujourd'hui UTC)")
    rt.add_argument("--offline-demo", action="store_true", help="Test hors ligne sans internet (explicitement marqué démo)")
    sub.add_parser("status")
    sub.add_parser("dashboard")
    ks = sub.add_parser("kill-switch")
    ks.add_argument("state", choices=["on", "off"])
    ks.add_argument("--reason", default="")

    args = p.parse_args(argv)
    try:
        if args.cmd == "init":
            r = init_live_paper(args.db)
        elif args.cmd == "run-today":
            r = run_daily_paper_cycle(args.db, args.watchlist, as_of_day=args.as_of_day, offline_demo=args.offline_demo)
            if Path(args.db).exists():
                generate_dashboard_html(args.db, args.dashboard)
                r["dashboard_updated"] = str(args.dashboard)
        elif args.cmd == "status":
            r = build_report_data(args.db)
        elif args.cmd == "dashboard":
            out = generate_dashboard_html(args.db, args.dashboard)
            r = {"status": "DASHBOARD_GENERATED", "path": str(out)}
        else:
            r = set_lp_kill_switch(args.db, args.state == "on", args.reason)
            if Path(args.db).exists():
                generate_dashboard_html(args.db, args.dashboard)
        print(json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False))
    except (DataError, KeyError, TypeError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, f"Bloqué : {exc}\n")


if __name__ == "__main__":
    main()
