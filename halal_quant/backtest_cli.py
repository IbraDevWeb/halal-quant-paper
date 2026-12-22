"""Read-only Phase 6 research commands."""
import argparse
import json
from pathlib import Path
from .data import strict_json, DataError
from .backtest import annual_diagnostic, audit_readiness, verify_protocol, prefix_invariance

def read(path):return strict_json(Path(path).read_bytes())
def main():
    parser=argparse.ArgumentParser(description="Phase 6: diagnostic et audit, aucun ordre")
    subs=parser.add_subparsers(dest="cmd",required=True)
    a=subs.add_parser("annual");a.add_argument("file")
    a=subs.add_parser("audit-real");a.add_argument("--db",required=True);a.add_argument("--as-of",required=True);a.add_argument("--evidence")
    a=subs.add_parser("verify-protocol");a.add_argument("file")
    a=subs.add_parser("prefix");a.add_argument("scenario");a.add_argument("result");a.add_argument("--cut",type=int,required=True)
    args=parser.parse_args()
    try:
        if args.cmd=="annual":result=annual_diagnostic(read(args.file))
        elif args.cmd=="audit-real":result=audit_readiness(args.db,args.as_of,read(args.evidence) if args.evidence else None)
        elif args.cmd=="verify-protocol":result={"verified":verify_protocol(read(args.file),Path(__file__).resolve().parents[1])}
        else:result=prefix_invariance(read(args.scenario),read(args.result),args.cut)
    except (DataError,KeyError,TypeError,OSError) as exc:parser.exit(2,f"Audit refusé: {exc}\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
