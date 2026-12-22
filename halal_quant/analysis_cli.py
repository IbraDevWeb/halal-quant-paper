"""Read-only real audit or isolated synthetic score evaluation."""
import argparse, json, sqlite3
from pathlib import Path
from .data import DataError, strict_json
from .analysis import analyze_bundle, real_audit, read_only_db
def main(argv=None):
    p=argparse.ArgumentParser(description="HALAL QUANT AI 0.4 — analyse hors ordre")
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("fixtures");a.add_argument("file");a.add_argument("--as-of",required=True)
    a=sub.add_parser("audit-real");a.add_argument("--db",required=True);a.add_argument("--as-of",required=True)
    args=p.parse_args(argv)
    try:
        if args.cmd=="fixtures":
            r=analyze_bundle(strict_json(Path(args.file).read_bytes()),args.as_of)
        else:
            c=read_only_db(args.db)
            try:r=real_audit(c,args.as_of)
            finally:c.close()
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    except (DataError,KeyError,TypeError,OSError,sqlite3.Error,OverflowError) as e:
        p.exit(2,f"Bloqué : {e}\n")
if __name__=="__main__":main()
