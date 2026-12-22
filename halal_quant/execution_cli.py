"""Phase 8 CLI: live readiness gate & dry-run execution audit."""
import argparse, json
from pathlib import Path
from .data import DataError, strict_json
from .execution import evaluate_readiness


def main(argv=None):
    p = argparse.ArgumentParser(description="HALAL QUANT AI 0.8 — passerelle d'exécution et contrôle de préparation réel")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("check-readiness")
    a.add_argument("checklist_file", nargs="?")
    args = p.parse_args(argv)
    try:
        if args.checklist_file:
            doc = strict_json(Path(args.checklist_file).read_bytes())
        else:
            doc = {}
        print(json.dumps(evaluate_readiness(doc), ensure_ascii=False, indent=2, allow_nan=False))
    except (DataError, KeyError, TypeError, OSError) as exc:
        p.exit(2, f"Bloqué : {exc}\n")


if __name__ == "__main__":
    main()
