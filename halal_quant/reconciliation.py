"""Ephemeral personal-evaluation comparison, separate from the durable trade gate.
Never persists third-party verdicts, never writes to the prospective registry.
"""
from __future__ import annotations
import sqlite3
from pathlib import Path
from datetime import date,datetime,timezone
from .shariah_probe import (TICKERS,TARGETS,Result,ProbeError,secret,run_provider,
                             show_summary,confirm,today)

Z_MAP={"COMPLIANT":"CONFORME_DECLARE","NON_COMPLIANT":"NON_CONFORME_DECLARE","DOUBTFUL":"DOUTEUX_DECLARE"}
CONCLUSIVE=frozenset(Z_MAP.values())
PILOT_NOT_BEFORE="2026-12-23" # explicit no re-test of the live 22 Dec batch
RESERVATIONS_NAME="reservations_api_test.sqlite"

def verified_ledger(path):
    """Require the original live probe's quota reservations, no blank reset.
    Read only; the same ledger subsequently reserves requests before sending them.
    """
    p=Path(path).resolve()
    if not p.is_file():raise ProbeError("REGISTRE_TEST_MANQUANT")
    with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=10) as c:
        if c.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ProbeError("REGISTRE_TEST_INVALIDE")
        for table,cols in (("batches",["provider","utc_day"]),("reservations",["provider","ticker","utc_day"])):
            if [r[1] for r in c.execute("PRAGMA table_info("+table+")")]!=cols:raise ProbeError("REGISTRE_TEST_INVALIDE")
        batches=set(c.execute("SELECT provider,utc_day FROM batches"))
        # This handover is specifically for the user's successful 22 Dec live probe.
        for provider in TARGETS:
            if (provider,"2026-12-22") not in batches:raise ProbeError("REGISTRE_TEST_INITIAL_ABSENT")
        for provider,day in batches:
            if provider not in TARGETS or date.fromisoformat(day).isoformat()!=day:raise ProbeError("REGISTRE_TEST_INVALIDE")
        reservations=set(c.execute("SELECT provider,ticker,utc_day FROM reservations"))
        for provider,ticker,day in reservations:
            if ticker not in TICKERS or (provider,day) not in batches:raise ProbeError("REGISTRE_TEST_INVALIDE")
        for provider in TARGETS:
            if any((provider,t,"2026-12-22") not in reservations for t in TICKERS):raise ProbeError("REGISTRE_TEST_INITIAL_ABSENT")
    return batches
def fresh_label(r):
    if r is None:return "ABSENT"
    if r.stale=="OUI":return "PERIME_DECLARE"
    if r.date!="PRESENTE" or r.age_days is None:return "FRAICHEUR_NON_ETABLIE"
    if r.age_days>7:return "DATE_ANCIENNE"
    return "DATE_LISIBLE_RECENTE" # observation, not verified market or filing freshness
def zoya_for(asset,snapshot_time):
    try:
        m=asset["manual_status"];captured=asset["manual_captured_at"]
        if not captured:return "ABSENT"
        t=datetime.fromisoformat(captured);now=datetime.fromisoformat(snapshot_time)
        if t.tzinfo is None or now.tzinfo is None or t>now or (now-t).total_seconds()>=7*86400:return "PERIME_OU_INVALIDE"
        return Z_MAP.get(m,"INCONNU")
    except (TypeError,ValueError,KeyError):return "INCONNU"
def reconcile(results,audit):
    by_id={x["instrument_id"]:x for x in audit["assets"]}
    output=[]
    for t in TICKERS:
        ak=results.get("AKINDA",{}).get(t);ht=results.get("HALAL_TERMINAL",{}).get(t)
        z=zoya_for(by_id.get("XNAS:"+t,{}),audit["as_of"])
        statuses=(ak.status if ak else "ABSENT",ht.status if ht else "ABSENT",z)
        known=[x for x in statuses if x in CONCLUSIVE]
        if len(set(known))>1:comparison="DIVERGENCE"
        elif len(known)<3:comparison="COMPARAISON_INCOMPLETE"
        elif known[0]=="CONFORME_DECLARE":comparison="ACCORD_INDICATIF_FAVORABLE"
        else:comparison="ACCORD_INDICATIF_NON_FAVORABLE"
        output.append({"ticker":t,"akinda":statuses[0],"halal_terminal":statuses[1],"zoya":z,
                       "akinda_date":fresh_label(ak),"ht_date":fresh_label(ht),
                       "ht_basis":ht.basis if ht else "ABSENT","ht_alternate_disagrees":bool(ht and ht.alternate),
                       "comparison":comparison,"eligible":False,"decision":"BLOQUE"})
    return output
def local_detail(rows):
    # Explicit, private-only view in the user's terminal. No export or storage.
    print("\nCOMPARAISON PRIVEE LOCALE - NE PAS PARTAGER")
    for x in rows:
        print(x["ticker"],"| Akinda:",x["akinda"],"| Halal Terminal:",x["halal_terminal"],"| Zoya:",x["zoya"])
        print("  Dates:",x["akinda_date"],"/",x["ht_date"],"|",x["comparison"],"| BLOQUE")
        print("  Base HT declaree:",x["ht_basis"],"| divergence entre bases HT :", "oui" if x["ht_alternate_disagrees"] else "non observee")
    print("Ne transmettez PAS cette section. Aucun verdict ne qualifie une transaction.")
def show_cross_summary(rows):
    print("\nCONTROLE CROISE - RESUME TECHNIQUE A PARTAGER")
    for k in ("DIVERGENCE","COMPARAISON_INCOMPLETE","ACCORD_INDICATIF_FAVORABLE","ACCORD_INDICATIF_NON_FAVORABLE"):
        # An agreement's direction is retained privately; public summary reports agreement count only.
        if k.startswith("ACCORD"):continue
        print(k+":",sum(x["comparison"]==k for x in rows),"/4")
    print("ACCORDS INDICATIFS SUR TROIS SOURCES :",sum(x["comparison"].startswith("ACCORD") for x in rows),"/4")
    print("Etats techniques uniquement, tous les actifs restent BLOQUES.")
def interactive(store):
    print("\nCONTROLE CROISE AAOIFI - EVALUATION EPHEMERE LOCALE")
    print("Les clefs, verdicts API et rapports ne sont ni archives ni exportes.")
    print("Aucune autorisation de marche. Les API restent hors veille automatique.")
    if today()<PILOT_NOT_BEFORE:
        print("Le lot reel du 22/12/2026 est deja termine. Attendez le 23/12/2026 UTC (01 h a Paris).")
        return
    db=store.path.parent/RESERVATIONS_NAME
    try:batches=verified_ledger(db)
    except (ProbeError,sqlite3.Error,OSError,ValueError):
        print("Registre du test initial manquant ou invalide. Copiez le fichier "+RESERVATIONS_NAME+" du dossier Test API initial dans runtime, applications fermees.")
        return
    providers=[p for p in TARGETS if (p,today()) not in batches]
    if not providers:
        print("Les deux lots du jour sont deja reserves. Aucun nouvel appel.")
        return
    # Ensure a verified local audit before network.
    audit=store.audit()
    if not confirm("Confirmez l'autorisation reseau pour une evaluation personnelle non commerciale, sans archivage des reponses"):return
    results={};states={}
    for p in providers:
        description=("AKINDA : compte Basic gratuit ; 4 appels disponibles ; usage d'evaluation personnelle autorise" if p=="AKINDA" else "HALAL TERMINAL : API Free ; 4 tokens disponibles ; aucune facturation ; evaluation personnelle autorisee")
        if not confirm(description+" ; confirmer et tester"):continue
        try:key=secret(p)
        except ProbeError:
            print("Saisie masquee ou format de cle indisponible. Aucun appel pour cette source.")
            continue
        try:results[p],states[p]=run_provider(p,key,db)
        finally:del key
    rows=reconcile(results,audit)
    if results and confirm("Afficher les statuts compares sur cet ordinateur uniquement (ne pas partager la capture)"):local_detail(rows)
    show_summary(results,states)
    show_cross_summary(rows)
