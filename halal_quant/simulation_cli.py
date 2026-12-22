"""Run predeclared synthetic scenario; no live orders."""
import json,argparse
from pathlib import Path
from .data import strict_json,DataError
from .simulation import simulate
from .portfolio import Costs,D
def main(argv=None):
    p=argparse.ArgumentParser(description="HALAL QUANT AI 0.5 — portefeuille fictif")
    p.add_argument("scenario");p.add_argument("--double-cost",action="store_true")
    args=p.parse_args(argv)
    try:
        # Phase-3 parser rejects duplicate object keys and nonfinite numbers.
        data=strict_json(Path(args.scenario).read_bytes())
        c=Costs(fixed=D("1.30"),proportional=D(".002"),spread_half=D(".001"),slippage=D(".001"),fx_markup=D(".002")) if args.double_cost else Costs()
        print(json.dumps(simulate(data,c),ensure_ascii=False,indent=2,allow_nan=False))
    except (DataError,KeyError,TypeError,OSError) as exc:p.exit(2,f"Bloqué : {exc}\n")
if __name__=="__main__":main()
