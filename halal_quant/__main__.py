import argparse
import json
from .compliance import screen, purification, load_json, Invalid

parser = argparse.ArgumentParser(description="HALAL QUANT AI — cas fictifs uniquement.")
parser.add_argument("command", choices=["screen", "purification"])
parser.add_argument("file")
args = parser.parse_args()
try:
    dossier = load_json(args.file)
    result = (screen if args.command == "screen" else purification)(dossier)
    print(json.dumps(result, indent=2, ensure_ascii=False))
except (Invalid, OSError, ValueError) as exc:
    parser.exit(2, f"Dossier rejeté : {exc}\n")
