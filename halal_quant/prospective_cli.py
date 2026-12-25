"""Interactive, optional data collection on the user's own machine."""
import argparse,getpass,json,time,warnings,sys,importlib.util
from pathlib import Path
from datetime import datetime,timezone,timedelta
from .prospective import ProspectiveStore,Transport,PILOT,STATUSES,ROOT,DataError

def ask_yes(s):return input(s+" [oui/N] : ").strip().lower()=="oui"
def options():
    print("\nLes collectes ne déclenchent aucune transaction. Les données restent sur ce poste.")
    sec=None;key=None;rights=False;price_window=100
    ecb_format="xml" if ask_yes("BCE : utiliser le flux XML officiel plutôt que SDMX CSV pour cette collecte ?") else "csv"
    ecb_native_tls=False
    if sys.platform=="win32":
        if importlib.util.find_spec("truststore") is not None:
            ecb_native_tls=ask_yes("BCE : utiliser la validation native des certificats Windows (Truststore, TLS strict) ?")
        else:
            print("En cas d'erreur TLS BCE, utiliser Installer_CORRECTIF_BCE.bat avant un prochain cycle.")
    if ask_yes("Activer la collecte SEC (gratuite, avec contact exigé par la SEC) ?"):
        sec=input("User-Agent SEC (nom ou projet + adresse e-mail de contact) : ").strip()
    if ask_yes("Activer Twelve Data Basic (abonnement 0 $, droits à confirmer) ?"):
        print("Vérifiez votre compte : usage personnel/interne, stockage local, échange Nasdaq et analyse automatisée non-display autorisée, aucun add-on payant.")
        if ask_yes("Avez-vous vérifié que ces usages sont autorisés et qu'aucune facturation ne sera engagée ?"):
            if ask_yes("Demander 270 lignes historiques brutes au lieu de 100 (si votre offre gratuite et vos droits de stockage le permettent) ?"):
                price_window=270
            with warnings.catch_warnings():
                warnings.simplefilter("error",getpass.GetPassWarning)
                try:key=getpass.getpass("Clé API personnelle (non affichée, non enregistrée) : ").strip()
                except getpass.GetPassWarning:raise DataError("Saisie masquée indisponible") from None
            rights=True
        else:print("Collecte des prix désactivée.")
    return Transport(key=key,sec_contact=sec,rights=rights,ecb_format=ecb_format,ecb_native_tls=ecb_native_tls,price_window=price_window),bool(sec),bool(key)
def public_summary(store):
    a=store.audit();print("Mode : observation uniquement ; paper trading BLOQUÉ.")
    print("Source BCE : ",a["fx_api_status"],"; extraits publiés : ",len(a["public_extract"]["filings"]) if a["public_extract"] else 0)
    if a.get("fx_endpoint"):print("Format BCE :",a["fx_endpoint"])
    if a["fx_api_status"]=="FAILED":print("Diagnostic BCE :",a.get("fx_failure_reason") or "INCONNU")
    for x in a["assets"]:
        c=x["calendar_check"]
        print(x["instrument_id"],"|",x["sec_api_status"],"|",x["raw_price_status"],"|",x["manual_status"],"|",c["status"],"| BLOQUÉ")
    return a
def cycle_once(store,t,sec,prices):
    # Avoid exposing provider response values or credentials in terminal output.
    r=store.cycle(t,include_sec=sec,include_prices=prices)
    print("Tentatives :",[(x["attempt_id"][:10],x["status"]) for x in r["attempts"]])
    public_summary(store)
def watch(store,t,sec,prices):
    # User explicitly opts in; no service, no OS scheduling and no background persistence.
    print("Mode veille locale : un cycle maintenant, puis à 07:00 UTC chaque jour tant que cette fenêtre reste ouverte. Ctrl+C pour arrêter.")
    while True:
        cycle_once(store,t,sec,prices)
        n=datetime.now(timezone.utc);next_run=n.replace(hour=7,minute=0,second=0,microsecond=0)
        if next_run<=n:next_run+=timedelta(days=1)
        print("Prochain cycle prévu :",next_run.isoformat(),flush=True)
        while True:
            left=(next_run-datetime.now(timezone.utc)).total_seconds()
            if left<=0:break
            time.sleep(min(left,60))
def review(store):
    print("Observation manuelle du statut AAOIFI affiché dans Zoya (pas une certification ni autorisation).")
    print("Valeurs autorisées :",", ".join(sorted(STATUSES)))
    for i in PILOT:print(i)
    i=input("Identifiant : ").strip().upper()
    status=input("Statut affiché (UNKNOWN si absent) : ").strip().upper()
    r=store.add_review(i,status);print("Observation sauvegardée ; éligibilité toujours bloquée.",r["id"][:12])
def review_guided(store):
    print("Ouvrez Zoya sur votre compte gratuit ; recherchez le symbole exact sur Nasdaq et vérifiez le statut AAOIFI.")
    print("1 = COMPLIANT ; 2 = DOUBTFUL ; 3 = NON_COMPLIANT ; 4 = UNKNOWN ; Entrée = ignorer ; 0 = arrêter.")
    choices={"1":"COMPLIANT","2":"DOUBTFUL","3":"NON_COMPLIANT","4":"UNKNOWN"}
    for i in PILOT:
        while True:
            c=input(i+" : ").strip()
            if c=="0":return
            if c=="":break
            if c in choices:
                store.add_review(i,choices[c])
                print("Observation uniquement ; aucune autorisation.")
                break
            print("Choix invalide.")
    store.record_assessment()
    print("Revue terminée. Ne transmettez ni capture Zoya ni rapport sous licence.")

def main():
    parser=argparse.ArgumentParser(description="HALAL QUANT AI 0.7.3 — observation prospective locale")
    parser.add_argument("--db",type=Path,default=ROOT/"runtime"/"prospective.sqlite")
    parser.add_argument("--audit",action="store_true",help="Audit local sans accès réseau")
    parser.add_argument("--json",action="store_true",help="Sortie JSON des métadonnées et extraits publics (aucun prix privé)")
    args=parser.parse_args();store=ProspectiveStore(args.db)
    try:
        if args.audit:
            if args.json:print(json.dumps(store.audit(),ensure_ascii=False,indent=2))
            else:public_summary(store)
            return
        while True:
            print("\n1. Afficher l'état des données (hors ligne)\n2. Collecter une fois (réseau, opt-in)\n3. Collecter chaque jour tant que ce programme reste ouvert\n4. Archiver un statut gratuit Zoya vérifié manuellement\n5. Revue Zoya guidée des quatre actions\n6. Contrôle croisé AAOIFI (Akinda + Halal Terminal + Zoya ; évaluation locale)\n7. Plan de qualification (hors ligne)\n8. Tester les identités ETF avec EODHD (3 recherches, opt-in)\n9. Collecter les historiques ETF EODHD (3 appels, stockage privé, opt-in)\n10. Auditer les historiques ETF (hors ligne, sans clé)\n11. Collecter les événements ETF EODHD (6 appels, stockage privé, opt-in)\n12. Rapprocher les événements ETF (hors ligne, sans clé)\n13. Contre-tester le World à Londres (2 appels max, opt-in)\n14. Auditer les facteurs d’ajustement ETF (hors ligne)\n15. Auditer les historiques actions et leur stabilité (hors ligne)\n16. Collecter les événements actions EODHD (16 appels max, stockage privé, opt-in)\n17. Tester ID Mapping actions EODHD (4 appels max, identifiants seuls, opt-in)\n18. Rapprocher annonces actions et faits SEC (hors ligne, sans clé)\n0. Quitter")
            choice=input("Choix : ").strip()
            if choice=="0":return
            if choice=="1":public_summary(store)
            elif choice=="4":review(store)
            elif choice=="5":review_guided(store)
            elif choice=="6":
                from .reconciliation import interactive
                interactive(store)
            elif choice=="7":
                from .research_plan import next_steps
                for item in next_steps(store.audit())["tasks"]:
                    print(item["title"],"|",item["status"],"|",item["detail"])
            elif choice=="8":
                from .etf_probe import interactive
                interactive(store)
            elif choice=="9":
                from .etf_history import interactive
                interactive(store)
            elif choice=="10":
                from .etf_history_audit import interactive
                interactive(store)
            elif choice=="11":
                from .etf_events import interactive
                interactive(store)
            elif choice=="12":
                from .etf_event_audit import interactive
                interactive(store)
            elif choice=="13":
                from .etf_world_crosscheck import interactive
                interactive(store)
            elif choice=="14":
                from .etf_adjustment_audit import interactive
                interactive(store)
            elif choice=="15":
                from .stock_history_audit import interactive
                interactive(store)
            elif choice=="16":
                from .stock_events import interactive
                interactive(store)
            elif choice=="17":
                from .stock_events import interactive_mapping
                interactive_mapping(store)
            elif choice=="18":
                from .stock_document_audit import interactive
                interactive(store)
            elif choice in ("2","3"):
                if not ask_yes("Autoriser les requêtes vers les sources publiques officielles et celles expressément activées ?"):continue
                try:t,sec,prices=options()
                except DataError:
                    print("Configuration refusée ; vérifier les paramètres et le guide BCE. Aucune requête effectuée.")
                    continue
                if choice=="2":cycle_once(store,t,sec,prices)
                else:watch(store,t,sec,prices)
            else:print("Choix inconnu.")
    except KeyboardInterrupt:print("\nArrêt demandé. Aucun ordre réel.")
    except (DataError,EOFError,OSError) as exc:print("Collecte interrompue ; vérifier les données/configuration. Aucun ordre réel.")
if __name__=="__main__":main()
