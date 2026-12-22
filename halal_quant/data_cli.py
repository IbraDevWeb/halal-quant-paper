"""Separate infrastructure CLI, preserves phase-2 CLI and gate."""
import argparse, os, json
from pathlib import Path
from .data import connect,import_bundle,strict_json,summary,DataError
from .providers import collect_sec,SECTransport,import_daily
p=argparse.ArgumentParser(description="HALAL QUANT AI 0.3 — preuves, pas d'ordres")
p.add_argument("--db",required=True)
sub=p.add_subparsers(dest="cmd",required=True)
a=sub.add_parser("import-evidence");a.add_argument("file")
a=sub.add_parser("review");a.add_argument("--as-of")
a=sub.add_parser("sec");a.add_argument("instrument")
a=sub.add_parser("import-prices");a.add_argument("instrument");a.add_argument("file");a.add_argument("currency")
a.add_argument("--confirm-personal-data-rights",action="store_true")
args=p.parse_args()
try:
    with connect(args.db) as c:
        if args.cmd=="import-evidence": r=import_bundle(c,strict_json(Path(args.file).read_bytes()))
        elif args.cmd=="review": r=summary(c,args.as_of)
        elif args.cmd=="sec": r=collect_sec(c,args.instrument,SECTransport(os.environ.get("HALAL_QUANT_SEC_USER_AGENT")))
        else: r=import_daily(c,args.instrument,Path(args.file).read_bytes(),source_url_value="https://www.alphavantage.co/documentation/",currency=args.currency,mode="RESEARCH",rights_confirmed=args.confirm_personal_data_rights)
        print(json.dumps(r,ensure_ascii=False,indent=2))
except (DataError,KeyError,OSError) as exc: p.exit(2,f"Bloqué : {exc}\n")
