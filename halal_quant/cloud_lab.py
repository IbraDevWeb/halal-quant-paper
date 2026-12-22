"""Ephemeral public synthetic laboratory. No private inputs, API calls or trading."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
from .supervision import Store, CASES, gate
from .data import DataError

def run_lab():
    # Deny Python socket connections during the calculation, including accidental provider calls.
    # This is not a general OS network sandbox; the workflow executes trusted repository code.
    with patch("socket.socket.connect",side_effect=RuntimeError("Laboratoire hors ligne")), \
         patch("socket.socket.connect_ex",side_effect=RuntimeError("Laboratoire hors ligne")), \
         TemporaryDirectory(prefix="hq-fixture-") as directory:
        store=Store(Path(directory)/"lab.sqlite")
        results={}
        for case in CASES:
            result=store.run(case)
            if result["mode"]!="FIXTURE" or result["reused"]:raise DataError("Mode synthétique attendu")
            results[case]={"result_sha256":result["result_sha256"],"mode":"FIXTURE"}
        if not store.verify():raise DataError("Intégrité non vérifiée")
        if gate()["real_execution"] or gate()["prospective_paper_trading"]!="BLOCKED_NOT_QUALIFIED":
            raise DataError("Porte de sécurité ouverte")
        return {"mode":"PUBLIC_SYNTHETIC_LAB","scenarios":results,
                "profiles_per_scenario":4,"real_orders":0,"prospective_orders":0,
                "real_capital_eur":0,"integrity_verified":True}
def main():
    print(json.dumps(run_lab(),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
