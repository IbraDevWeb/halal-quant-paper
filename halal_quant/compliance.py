"""Fail-closed screening of synthetic dossiers; not a religious certification.

The caller supplies fictional, already-classified facts. There is deliberately no
network access, no broker, no real-data trust adapter and no order execution.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
import json
import re

VERSION = "0.2.0"
PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
ELIGIBLE, REJECT, INDETERMINATE = "ELIGIBLE_SIMULATION", "NON_CONFORME", "INDETERMINE"
LIMIT_30 = Fraction(3, 10)
LIMIT_5 = Fraction(1, 20)
# Internal research freshness requirements, not AAOIFI-prescribed deadlines.
AGE_FIN = 180
AGE_MARKET = 7
AGE_BUSINESS = 365
AGE_ETF = 90
AMOUNT = re.compile(r"^(0|[1-9][0-9]{0,29})(\.[0-9]{1,12})?$")
CURRENCY = re.compile(r"^[A-Z]{3}$")
IDENTITY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:_.-]{0,95}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$")

class Invalid(ValueError):
    """Missing, inconsistent, unverified, or invalid evidentiary input."""

def _required_str(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 1024:
        raise Invalid(f"{name}: texte absent/invalide")
    return value

def _ident(value, name):
    if not isinstance(value, str) or not IDENTITY.fullmatch(value):
        raise Invalid(f"{name}: identifiant absent/invalide")
    return value

def _time(value):
    if not isinstance(value, str) or not DAY.fullmatch(value):
        raise Invalid("horodatage ISO 8601 avec fuseau requis")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError()
        return dt
    except (ValueError, OverflowError) as exc:
        raise Invalid("horodatage invalide") from exc

def _number(value):
    # Decimal strings only; no floats, negative amounts, bools, NaN or infinity.
    if not isinstance(value, str) or not AMOUNT.fullmatch(value):
        raise Invalid("montant décimal non négatif, représenté en texte, requis")
    return Fraction(Decimal(value))

def _decimal_display(value, places=8):
    # Truncate *only* for display. Comparisons use exact rational numbers.
    sign = "-" if value < 0 else ""
    n = abs(value)
    scale = 10 ** places
    q = n.numerator * scale // n.denominator
    return f"{sign}{q // scale}.{q % scale:0{places}d}".rstrip("0").rstrip(".") or "0"

def _check(rule, result, detail, **extra):
    return {"rule": rule, "result": result, "detail": detail, **extra}

def _fact(facts, key, *, entity, as_of, age, unit, kind=None, currency=None):
    if not isinstance(facts, dict) or not isinstance(facts.get(key), dict):
        raise Invalid(f"{key}: preuve absente")
    f = facts[key]
    if f.get("entity_id") != entity:
        raise Invalid(f"{key}: entité incohérente")
    if f.get("verified") is not True or f.get("conflict") is not False:
        raise Invalid(f"{key}: preuve non vérifiée ou contradictoire")
    if f.get("unit") != unit:
        raise Invalid(f"{key}: unité incohérente")
    if currency is not None and f.get("currency") != currency:
        raise Invalid(f"{key}: devise incohérente")
    observed = _time(f.get("observed_at"))
    published = _time(f.get("available_at"))
    if observed > published or published > as_of:
        raise Invalid(f"{key}: preuve future ou chronologie incohérente")
    if age is not None and as_of - observed > timedelta(days=age):
        raise Invalid(f"{key}: donnée périmée")
    source = _required_str(f.get("source"), key + ".source")
    ref = _required_str(f.get("reference"), key + ".reference")
    value = f.get("value")
    if kind == "boolean":
        if type(value) is not bool:
            raise Invalid(f"{key}: booléen explicite requis")
    elif kind == "amount":
        value = _number(value)
    elif kind == "category":
        value = _required_str(value, key + ".value")
    return {"value": value, "observed": observed, "published": published, "raw": f,
            "evidence": {"field": key, "entity_id": entity, "source": source, "reference": ref,
                         "observed_at": f["observed_at"], "available_at": f["available_at"],
                         "raw_value": f["value"], "unit": unit,
                         **({"currency": currency} if currency is not None else {})}}

def _same_date(a, b):
    if a["observed"] != b["observed"]:
        raise Invalid("numérateur et dénominateur de même date/période requis")

def _same_report(a, b):
    _same_date(a, b)
    if a["raw"].get("report_id") != b["raw"].get("report_id"):
        raise Invalid("références de rapport incohérentes")
    _required_str(a["raw"].get("report_id"), "report_id")

def _income_period(a, b):
    _same_report(a, b)
    sa, sb = _time(a["raw"].get("period_start")), _time(b["raw"].get("period_start"))
    if sa != sb or sa >= a["observed"]:
        raise Invalid("périodes de revenu non concordantes ou invalides")
    if (a["raw"].get("period_kind"), b["raw"].get("period_kind")) != ("DISCRETE", "DISCRETE"):
        raise Invalid("revenus d'une même période non cumulative requis dans ce prototype")

def _ratio(rule, numerator, denominator, limit, *, lower=False):
    a, b = numerator["value"], denominator["value"]
    if b <= 0:
        raise Invalid("dénominateur strictement positif requis")
    value = a / b
    okay = value >= limit if lower else value <= limit
    op = ">=" if lower else "<="
    return _check(rule, PASS if okay else FAIL,
                  f"Valeur exacte comparée au seuil {op} {_decimal_display(limit * 100)} %.",
                  ratio_exact=f"{value.numerator}/{value.denominator}",
                  ratio_pct_display=_decimal_display(value * 100),
                  comparison=op, threshold_pct=_decimal_display(limit * 100),
                  evidence=[numerator["evidence"], denominator["evidence"]])

def _resolve(checks):
    if any(c["result"] == FAIL for c in checks):
        return REJECT
    if not checks or any(c["result"] == UNKNOWN for c in checks):
        return INDETERMINATE
    return ELIGIBLE

def _report(snapshot, checks, *, as_of=None):
    status = _resolve(checks)
    s = snapshot if isinstance(snapshot, dict) else {}
    return {"rules_version": VERSION, "mode": "SYNTHETIC_OFFLINE",
            "instrument_id": s.get("instrument_id") if isinstance(s.get("instrument_id"),str) else None,
            "decision_at": as_of.isoformat() if as_of else None,
            "status": status, "purchase_gate_simulated": status == ELIGIBLE,
            "purchase_gate_real": False,
            "existing_position_action": ("CONTINUER_RECONTROLES" if status == ELIGIBLE
                else "BLOQUER_RENFORCEMENT_EXAMINER_SORTIE_SANS_ORDRE_AUTOMATIQUE"),
            "checks": checks}

def screen(snapshot, decision_at=None):
    """Evaluate offline TEST data. A PASS is conditional, never an actual mandate.

    Every simulated purchase must call this with its current decision timestamp;
    a previously saved PASS must not be used as approval for a later order.
    """
    checks = []
    try:
        if not isinstance(snapshot, dict):
            raise Invalid("dossier objet requis")
        if snapshot.get("dataset") != "SYNTHETIC":
            raise Invalid("données non fictives interdites avant qualification des sources")
        entity = _ident(snapshot.get("issuer_id"), "issuer_id")
        instrument = _ident(snapshot.get("instrument_id"), "instrument_id")
        venue = _ident(snapshot.get("venue"), "venue")
        currency = snapshot.get("currency")
        if not isinstance(currency, str) or not CURRENCY.fullmatch(currency):
            raise Invalid("code devise trois lettres requis")
        as_of = _time(decision_at if decision_at is not None else snapshot.get("decision_at"))
        if _time(snapshot.get("decision_at")) > as_of:
            raise Invalid("dossier constitué ultérieurement à la décision")
        kind = _required_str(snapshot.get("instrument_type"), "instrument_type")
        facts = snapshot.get("facts")
        if not isinstance(facts, dict):
            raise Invalid("dossier de preuves absent")
    except Invalid as exc:
        return _report(snapshot, [_check("DATA-001", UNKNOWN, str(exc))])

    checks.append(_check("DATA-001", PASS, "Dossier fictif identifiable et horodaté ; provenance déclarée, non authentifiée."))
    def get(key, age=AGE_FIN, *, unit=None, typ="amount", subject=entity):
        u = unit if unit is not None else ("BOOLEAN" if typ == "boolean" else "CATEGORY" if typ == "category" else "MONEY")
        return _fact(facts, key, entity=subject, as_of=as_of, age=age, unit=u, kind=typ,
                     currency=currency if u == "MONEY" else None)

    def evaluate(rule, fn):
        try:
            checks.append(fn())
        except Invalid as exc:
            checks.append(_check(rule, UNKNOWN, str(exc)))

    def boolean(rule, field, age=AGE_BUSINESS, subject=entity):
        f = get(field, age, typ="boolean", subject=subject)
        return _check(rule, PASS if f["value"] else FAIL,
                      f"{field}: {'satisfait' if f['value'] else 'non satisfait'}.", evidence=[f["evidence"]])

    # The type is an admission restriction of the MVP, not a universal fatwa.
    if kind not in {"COMMON_STOCK", "ETF"}:
        checks.append(_check("SCOPE-001", FAIL, "Instrument exclu du périmètre du prototype (politique interne)."))
        return _report(snapshot, checks, as_of=as_of)
    checks.append(_check("SCOPE-001", PASS, "Type dans le périmètre d'examen."))
    if kind == "ETF":
        fields = [
            ("ETF-01", "fund_structure_documented"),
            ("ETF-02", "physical_replication"),
            ("ETF-03", "ownership_and_holdings_verified"),
            ("ETF-04", "holdings_sharia_review_verified"),
            ("ETF-05", "no_prohibited_derivatives"),
            ("ETF-06", "no_securities_lending"),
            ("ETF-07", "cash_handling_compliant"),
            ("ETF-08", "purification_process_verified"),
            ("ETF-09", "share_class_terms_verified"),
        ]
        for rid, key in fields:
            # Evidence of incompleteness is UNKNOWN, not a judgement of impermissibility;
            # negative substantive controls (replication/derivatives/lending/cash) fail policy.
            def etfcheck(rid=rid, key=key):
                f = get(key, AGE_ETF, typ="boolean", subject=instrument)
                if f["value"]:
                    result = PASS
                elif rid in {"ETF-02", "ETF-05", "ETF-06", "ETF-07"}:
                    result = FAIL
                else:
                    result = UNKNOWN
                return _check(rid, result, f"{key}: {result}", evidence=[f["evidence"]])
            evaluate(rid, etfcheck)
        checks.append(_check("ETF-10", UNKNOWN,
            "Méthodologie des fonds et modalités de détention non validées : aucun ETF éligible en V0.2."))
        return _report(snapshot, checks, as_of=as_of)

    evaluate("SH-01", lambda: boolean("SH-01", "ordinary_share_rights", subject=instrument))
    evaluate("SH-02", lambda: boolean("SH-02", "primary_activity_permissible"))
    evaluate("SH-03", lambda: boolean("SH-03", "corporate_objectives_permissible"))

    def debt_or_deposit(rule, field):
        a = get(field)
        b = get("equity_market_cap", AGE_MARKET)
        _required_str(a["raw"].get("report_id"), field + ".report_id")
        return _ratio(rule, a, b, LIMIT_30)

    evaluate("SH-04", lambda: debt_or_deposit("SH-04", "interest_bearing_debt"))
    evaluate("SH-05", lambda: debt_or_deposit("SH-05", "interest_bearing_deposits"))
    def income():
        a = get("prohibited_income")
        b = get("total_income")
        _income_period(a, b)
        if a["value"] > b["value"]:
            raise Invalid("revenu non conforme supérieur au revenu total : incohérence")
        return _ratio("SH-06", a, b, LIMIT_5)
    evaluate("SH-06", income)

    def activity():
        a = get("asset_activity_category", AGE_BUSINESS, typ="category")
        if a["value"] != "TANGIBLES_BENEFITS_RIGHTS":
            return _check("SH-07", UNKNOWN,
                "Catégorie d'actifs hors cas ordinaire §3/19 (cash/dettes/or/change/autre) : revue spécialisée requise.",
                evidence=[a["evidence"]])
        return _check("SH-07", PASS, "Catégorie opérationnelle ordinaire documentée.", evidence=[a["evidence"]])
    evaluate("SH-07", activity)

    def assets():
        a = get("tangible_benefit_rights_market_value")
        b = get("all_assets_value")
        _same_report(a, b)
        if a["raw"].get("basis") != "MARKET_VALUE" or b["raw"].get("basis") != "MARKET_VALUE":
            raise Invalid("valorisations de marché documentées requises ; valeur comptable non substituable")
        if a["value"] > b["value"]:
            raise Invalid("valeur de l'ensemble des actifs incohérente")
        category = get("asset_activity_category", AGE_BUSINESS, typ="category")
        if category["value"] != "TANGIBLES_BENEFITS_RIGHTS":
            raise Invalid("cas §3/19 ordinaire non établi")
        return _ratio("SH-08", a, b, LIMIT_30, lower=True)
    evaluate("SH-08", assets)

    def period_coherence():
        # Latest financial snapshot must be coherent. Receipts/checks may come
        # from different documents so references, period endpoints and provenance
        # are explicitly validated rather than assuming totals are interchangeable.
        d = get("interest_bearing_debt")
        p = get("interest_bearing_deposits")
        i = get("total_income")
        _same_report(d, p)
        _same_date(d, i)
        return _check("SH-09", PASS, "Postes d'endettement, dépôts et fin de période de revenu concordants.",
                      evidence=[d["evidence"], p["evidence"], i["evidence"]])
    evaluate("SH-09", period_coherence)
    def latest():
        f = get("latest_report_checked", AGE_MARKET, typ="boolean")
        d = get("interest_bearing_debt")
        if f["value"] is not True:
            raise Invalid("dernier rapport disponible non établi")
        if _required_str(f["raw"].get("report_id"), "latest_report_checked.report_id") != d["raw"].get("report_id"):
            raise Invalid("dernier rapport vérifié différent du rapport utilisé")
        return _check("SH-10", PASS, "Contrôle de la dernière publication déclaré pour le rapport utilisé.",
                      evidence=[f["evidence"], d["evidence"]])
    evaluate("SH-10", latest)
    # A validated order-control/possession model is a separate component; this
    # only opens a hypothetical pre-buy screening gate in a synthetic experiment.
    return _report(snapshot, checks, as_of=as_of)

def purchase_guard(snapshot, *, instrument_id, decision_at, mode):
    """A fresh screening is mandatory. Deliberately cannot send an order."""
    if mode != "SIMULATION" or not isinstance(snapshot, dict) or snapshot.get("instrument_id") != instrument_id:
        return {"screening_gate": False, "broker_order_sent": False, "reason": "Mode/identité incompatible."}
    try:
        _time(decision_at)
    except Invalid:
        return {"screening_gate": False, "broker_order_sent": False, "reason": "Horodatage de l'ordre obligatoire."}
    report = screen(snapshot, decision_at)
    return {"screening_gate": report["purchase_gate_simulated"], "broker_order_sent": False,
            "reason": "Filtre fictif uniquement ; risque, détention et exécution à contrôler en aval.",
            "report": report}

def purification(dossier):
    """Estimate a hypothetical single discrete-period obligation, never payment."""
    base = {"rules_version": VERSION, "mode": "SYNTHETIC_OFFLINE", "payment_sent": False}
    try:
        if not isinstance(dossier, dict) or dossier.get("dataset") != "SYNTHETIC":
            raise Invalid("dossier de purification fictif requis")
        entity = _ident(dossier.get("issuer_id"), "issuer_id")
        instrument = _ident(dossier.get("instrument_id"), "instrument_id")
        account = _ident(dossier.get("account_id"), "account_id")
        currency = dossier.get("currency")
        if not isinstance(currency, str) or not CURRENCY.fullmatch(currency):
            raise Invalid("devise invalide")
        start = _time(dossier.get("period_start"))
        end = _time(dossier.get("period_end"))
        as_of = _time(dossier.get("as_of"))
        if not start < end <= as_of:
            raise Invalid("période financière invalide ou non terminée")
        if dossier.get("period_kind") != "DISCRETE":
            raise Invalid("période non cumulative requise ; éviter le double comptage")
        key = "|".join([account, entity, instrument, start.isoformat(), end.isoformat(), currency])
        base.update({"obligation_key": key, "currency": currency,
                     "period_start": start.isoformat(), "period_end": end.isoformat()})
        facts = dossier.get("facts")
        def fetch(name, subject, unit):
            return _fact(facts, name, entity=subject, as_of=as_of, age=None, unit=unit,
                         kind="amount", currency=currency if unit == "MONEY" else None)
        # Proven end-of-period holdings; account and instrument are explicit.
        h = fetch("held_quantity_end", instrument, "SHARES")
        if h["observed"] != end or h["raw"].get("account_id") != account:
            raise Invalid("détention de fin de période ou compte non concordant")
        base["evidence"] = [h["evidence"]]
        if h["value"] == 0:
            return {**base, "status": "CALCULABLE", "amount_exact": "0/1", "amount_display": "0",
                    "reason": "Absence de détention de fin de période établie sur le cas fictif (§3/4/6/1)."}
        income = fetch("prohibited_income", entity, "MONEY")
        shares = fetch("shares_outstanding_end", entity, "SHARES")
        _same_report(income, shares)
        if income["observed"] != end or _time(income["raw"].get("period_start")) != start:
            raise Invalid("revenu non conforme hors période financière")
        if income["raw"].get("period_kind") != "DISCRETE":
            raise Invalid("revenu cumulé ou période non confirmée")
        if shares["raw"].get("share_basis") != "SAME_ENTITLEMENT_AS_HELD":
            raise Invalid("base actionnariale et droits non comparables")
        if shares["value"] <= 0 or h["value"] > shares["value"]:
            raise Invalid("nombre d'actions incohérent")
        amount = income["value"] * h["value"] / shares["value"]
        return {**base, "status": "CALCULABLE", "amount_exact": f"{amount.numerator}/{amount.denominator}",
                "amount_display": _decimal_display(amount),
                "reason": "Revenu non conforme / nombre total d'actions comparables × actions détenues à la clôture.",
                "evidence": base["evidence"] + [income["evidence"], shares["evidence"]]}
    except Invalid as exc:
        return {**base, "status": "NON_CHIFFRABLE", "amount_exact": None, "amount_display": None, "reason": str(exc)}

def load_json(path):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise Invalid("clé JSON dupliquée")
            d[k] = v
        return d
    def reject_constant(value):
        raise Invalid(f"constante JSON non valide : {value}")
    with open(path, encoding="utf-8") as file:
        return json.load(file, object_pairs_hook=unique, parse_constant=reject_constant)
