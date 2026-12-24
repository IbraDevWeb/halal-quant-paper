"""Private offline adjustment-factor diagnostic. No price or event is qualified.

The vendor documents backward adjustment for cash dividends and splits.
Compare local adjacent-session factors, not returns, with an explicit project
screening threshold; no substitution, conversion or reconstruction of prices.
"""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone, timedelta
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
import json
from pathlib import Path
import sqlite3

from .data import DataError
from .etf_history import DB as HISTORY_DB, TARGETS, MAX_BYTES
from .etf_events import DB as EVENT_DB, KINDS
from .etf_history_audit import audit_snapshot
from .etf_event_audit import DECLARATIONS, inspect

# A project screening threshold, not an asserted vendor error bound.
TOL = Decimal("0.0001")  # 1 basis point in the relative factor comparison

# Public daily reference rates in USD per EUR, not execution rates.
# The two alternative dates are pre-specified, not fitted to private results.
# Sources: CHANTIER_13_HYPOTHESE_FX_WORLD.md.
WORLD = "IE00B27YCN58"
WORLD_FX = {
    "2026-05-21": ("2026-05-20", Decimal("1.1600"), Decimal("1.1599")),
    "2026-11-19": ("2026-11-18", Decimal("1.0968"), Decimal("1.0992")),
}


def counts():
    return dict.fromkeys((
        "transitions", "quiet", "unexplained", "div_match", "div_mismatch",
        "div_currency", "div_small", "div_invalid", "split_match", "split_mismatch",
        "split_small", "complex_events", "first_session_event",
    ), 0)


def decimal(v):
    return v if isinstance(v, Decimal) else Decimal(str(v))


def compare_factors(bars, dividends, splits, currency):
    """Only call with previously validated, complete and aligned archives."""
    result = counts()
    by_div, by_split = defaultdict(list), defaultdict(list)
    for row in dividends:
        by_div[row["date"]].append(row)
    for row in splits:
        by_split[row["date"]].append(row)
    if bars and (bars[0]["date"] in by_div or bars[0]["date"] in by_split):
        result["first_session_event"] = 1  # Cannot see the preceding close.
    with localcontext() as ctx:
        ctx.prec = 40
        for prev, cur in zip(bars, bars[1:]):
            result["transitions"] += 1
            prev_close = decimal(prev["close"])
            # Backward factor jump F_prev/F_cur, F=adjusted_close/close.
            observed = ((decimal(prev["adjusted_close"])/prev_close) /
                        (decimal(cur["adjusted_close"])/decimal(cur["close"])))
            div, split = by_div.get(cur["date"], []), by_split.get(cur["date"], [])
            if len(div)+len(split)>1:
                result["complex_events"] += 1  # No netting or order assumptions.
                continue
            if div:
                row = div[0]
                if row["currency"] != currency:
                    result["div_currency"] += 1
                    continue
                cash=decimal(row["unadjustedValue"])
                if not 0 <= cash < prev_close:
                    result["div_invalid"] += 1
                    continue
                expected = (prev_close-cash)/prev_close
                prefix = "div"
            elif split:
                new, old = map(Decimal,split[0]["split"].split("/"))
                expected = old/new
                prefix = "split"
            else:
                result["quiet" if abs(observed-1)<=TOL else "unexplained"] += 1
                continue
            # For very small expected adjustments the tolerance around the
            # target may overlap the tolerance around 1 (no adjustment).
            close_to_target = abs(observed/expected-1)<=TOL
            overlap = expected*(1-TOL)<=1+TOL and expected*(1+TOL)>=1-TOL
            if close_to_target and overlap:
                result[prefix+"_small"] += 1
            elif close_to_target:
                result[prefix+"_match"] += 1
            else:
                result[prefix+"_mismatch"] += 1
    return result



def _fx_factor_result(observed, close, candidates):
    """Match at least one pre-specified hypothesis, without certifying a rate."""
    results = set()
    for cash in candidates:
        if not 0 < cash < close:
            continue
        target = 1 - cash/close
        if abs(observed/target-1)>TOL:
            results.add("mismatch")
        elif target*(1+TOL)>=1-TOL:
            results.add("weak")
        else:
            results.add("match")
    if "match" in results:
        return "match"
    if "weak" in results:
        return "weak"
    return "mismatch" if results else "invalid"


def world_fx_hypothesis(bars, dividends, splits):
    """Sensitivity check on two public World declarations, after archive checks.

    No dates, prices, monetary amounts, factors or inferred FX returned.
    USD-tagged raw amount is tested *as if* already EUR, and also as tagged.
    Neither interpretation is adopted; no accounting or archive mutation.
    """
    result = dict.fromkeys((
        "references", "tested", "not_comparable", "amount_round_match",
        "factor_official_fx_match", "factor_as_eur_match", "factor_as_usd_match",
        "factor_weak_or_invalid", "factor_both_vendor_hypotheses",
    ), 0)
    if not bars:
        return result
    by_date = {row["date"]: n for n,row in enumerate(bars)}
    with localcontext() as ctx:
        ctx.prec = 40
        for ex,currency,rate,*_ in DECLARATIONS[WORLD]:
            if not bars[0]["date"] <= ex <= bars[-1]["date"]:
                continue
            result["references"] += 1
            n = by_date.get(ex, 0)
            refs = WORLD_FX.get(ex)
            events = [row for row in dividends if row["date"]==ex]
            if (not n or refs is None or bars[n-1]["date"]!=refs[0] or
                len(events)!=1 or any(row["date"]==ex for row in splits) or
                currency!="USD" or events[0]["currency"]!="USD"):
                result["not_comparable"] += 1
                continue
            prev,cur=bars[n-1],bars[n]
            close=decimal(prev["close"])
            observed=(decimal(prev["adjusted_close"])/close)/(decimal(cur["adjusted_close"])/decimal(cur["close"]))
            nominal=decimal(events[0]["unadjustedValue"])
            if not nominal>0:
                result["not_comparable"] += 1
                continue
            rates=refs[1:]
            official_eur=[decimal(rate)/fx for fx in rates]
            # Exact equality at any specified rounding precision; no broad
            # price or money tolerance and no search for a fitting date.
            round_match=any(nominal==cash.quantize(Decimal(step),rounding=ROUND_HALF_UP)
                            for cash in official_eur for step in ("0.01","0.001","0.0001"))
            # Three independent checks, not a vote: both vendor hypotheses can
            # fit the same observed factor within the diagnostic threshold.
            official=_fx_factor_result(observed,close,official_eur)
            as_eur=_fx_factor_result(observed,close,[nominal])
            as_usd=_fx_factor_result(observed,close,[nominal/fx for fx in rates])
            result["tested"] += 1
            result["amount_round_match"] += int(round_match)
            result["factor_official_fx_match"] += int(official=="match")
            result["factor_as_eur_match"] += int(as_eur=="match")
            result["factor_as_usd_match"] += int(as_usd=="match")
            result["factor_weak_or_invalid"] += int(any(v in ("weak","invalid") for v in (official,as_eur,as_usd)))
            result["factor_both_vendor_hypotheses"] += int(as_eur==as_usd=="match")
    return result


def base(isin, status):
    return {"isin":isin,"status":status,"qualified":False}


def _latest(conn, table, selector, args, fields):
    # All SQL identifiers/selectors passed below are fixed internal literals.
    rows=conn.execute(f"""SELECT {fields},CASE WHEN length(body)<=? THEN body ELSE NULL END AS body
                          FROM {table} WHERE {selector} ORDER BY utc_day DESC LIMIT 2""",
                      (MAX_BYTES,*args)).fetchall()
    if not rows or (len(rows)>1 and rows[0]["utc_day"]==rows[1]["utc_day"]):
        return None
    return rows[0]


def _audit_one(hc, ec, isin, as_of):
    r = base(isin,"HISTORIQUE_NON_RAPPROCHABLE")
    history = _latest(hc,"snapshots","isin=?",(isin,),
                     "utc_day,isin,symbol,currency,requested_from,requested_to,captured_at,body_sha256")
    if history is None:
        return r
    h = audit_snapshot(history,isin,as_of)
    if h["integrity"]!="COHERENT" or h["calendar"]!="CONCORDANT" or h["row_threshold"]!="ATTEINT":
        return r
    records={}
    for kind in KINDS:
        row=_latest(ec,"event_snapshots","isin=? AND kind=?",(isin,kind),
                    "utc_day,isin,symbol,kind,requested_from,requested_to,captured_at,body_sha256")
        if row is None:
            return base(isin,"EVENEMENTS_NON_RAPPROCHABLES")
        e=inspect(row,isin,kind,h,as_of)
        if e["archive"]!="COHERENT" or e.get("snapshot_day")!=h["snapshot_day"] or e["comparison"]=="NON_ETABLI":
            return base(isin,"EVENEMENTS_NON_RAPPROCHABLES")
        records[kind]=json.loads(row["body"],parse_float=Decimal)
    try:
        bars=json.loads(history["body"],parse_float=Decimal)
        stats=compare_factors(bars,records["DIVIDENDS"],records["SPLITS"],TARGETS[isin][2])
        result={**base(isin,"DIAGNOSTIC_EFFECTUE"),"counts":stats}
        if isin==WORLD and TARGETS[isin][2]=="EUR":
            result["world_fx"]=world_fx_hypothesis(bars,records["DIVIDENDS"],records["SPLITS"])
    except (ValueError,TypeError,KeyError,IndexError,DecimalException,OverflowError,RecursionError):
        return base(isin,"CALCUL_NON_ETABLI")
    return result


def audit_adjustments(history_path,event_path,*,as_of=None):
    """Read both existing DBs without modifying them, using latest snapshots only."""
    as_of=as_of or datetime.now(timezone.utc)
    if not isinstance(as_of,datetime) or as_of.tzinfo is None or as_of.utcoffset()!=timedelta(0):
        raise DataError("Horodatage UTC requis")
    hp,ep=Path(history_path),Path(event_path)
    def all_status(s):
        return [base(i,s) for i in TARGETS]
    if not hp.is_file() or not ep.is_file():
        return all_status("BASE_ABSENTE")
    try:
        with closing(sqlite3.connect(hp.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as hc, \
             closing(sqlite3.connect(ep.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as ec:
            for c in (hc,ec):
                c.row_factory=sqlite3.Row
                c.execute("PRAGMA query_only=ON")
                c.execute("BEGIN")
            if not hc.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshots'").fetchone() or not ec.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_snapshots'").fetchone():
                return all_status("BASE_ABSENTE")
            if (hc.execute("SELECT 1 FROM snapshots WHERE isin IS NULL OR isin NOT IN (?,?,?) LIMIT 1",tuple(TARGETS)).fetchone()
                or ec.execute("SELECT 1 FROM event_snapshots WHERE isin IS NULL OR kind IS NULL OR isin NOT IN (?,?,?) OR kind NOT IN (?,?) LIMIT 1",(*TARGETS,*KINDS)).fetchone()):
                return all_status("PERIMETRE_INVALIDE")
            return [_audit_one(hc,ec,i,as_of) for i in TARGETS]
    except (sqlite3.Error,OSError,ValueError,DecimalException,OverflowError,RecursionError):
        return all_status("BASE_OU_CALCUL_ILLISIBLE")


def interactive(store):
    path=store.path.parent
    reports=audit_adjustments(path/HISTORY_DB,path/EVENT_DB)
    print("\nETF — AUDIT DES FACTEURS D'AJUSTEMENT HORS LIGNE")
    print("Seuil diagnostique relatif : 1 point de base (0,01 %), non certifié par le fournisseur.")
    for r in reports:
        print(r["isin"],"|",r["status"])
        d=r.get("counts")
        if d is None:
            continue
        print("  Transitions :",d["transitions"],
              "| hors événements reçus, stables / variations non expliquées :",d["quiet"],"/",d["unexplained"])
        print("  Distributions : compatibles / écarts :",d["div_match"],"/",d["div_mismatch"],
              "| devise non comparable :",d["div_currency"],"| trop faibles / non calculables :",d["div_small"],"/",d["div_invalid"])
        print("  Fractionnements : compatibles / écarts :",d["split_match"],"/",d["split_mismatch"],
              "| trop faibles :",d["split_small"],"| événements multiples / première séance :",d["complex_events"],"/",d["first_session_event"])
    print("Diagnostics effectués :",sum(r["status"]=="DIAGNOSTIC_EFFECTUE" for r in reports),"/ 3")
    for r in reports:
        fx=r.get("world_fx")
        if fx is None:
            continue
        print("\nWORLD XETRA — HYPOTHÈSE DE CHANGE (références publiques BCE, hors ligne)")
        print("  Annonces dans la fenêtre / testées / non comparables :",fx["references"],"/",fx["tested"],"/",fx["not_comparable"])
        print("  Montants numériques compatibles avec EUR (arrondi testé) :",fx["amount_round_match"],"/",fx["tested"])
        print("  Facteur compatible avec annonce USD convertie à titre indicatif :",fx["factor_official_fx_match"],"/",fx["tested"])
        print("  Facteur compatible si montant fournisseur supposé EUR / si USD converti :",fx["factor_as_eur_match"],"/",fx["factor_as_usd_match"])
        print("  Deux hypothèses fournisseur compatibles / comparaisons faibles ou invalides :",fx["factor_both_vendor_hypotheses"],"/",fx["factor_weak_or_invalid"])
        print("  Hypothèses arithmétiques sur la veille et le jour du détachement, pas de devise ou taux certifiés.")
    print("Aucun prix, facteur, montant ni date fournisseur affiché ; aucune conversion comptable ni reconstruction.")
    print("Les variations faibles ou une liste vide ne prouvent pas la couverture des événements.")
    print("Aucun écart documentaire des distributions n'est résolu ; aucune qualification ni autorisation de marché.")
