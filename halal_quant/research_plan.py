"""Offline next-step checklist. No signals, no recommendations, no order interface."""
from .market_quality import price_quality, fx_quality, WARMUP
from .etf_catalog import catalog

def next_steps(audit):
    stamp=audit["as_of"]
    assets=audit["assets"]
    stock=[x for x in assets if x["kind"]=="STOCK"]
    qualities=[price_quality(x,stamp) for x in stock]
    fx=fx_quality(audit["fx_api_status"],audit.get("fx_api_reference"),stamp)
    def task(key,title,status,detail):
        return {"id":key,"title":title,"status":status,"detail":detail}
    funds=catalog()["funds"]
    documented=sum(f["documentary_status"]=="SIGNED_OPINION_LOCATED" for f in funds)
    tasks=[
        task("ETF","ETF : pièces du fonds","TO_VALIDATE",
             f'{documented}/{len(funds)} fonds couverts par un avis signé retrouvé (exercice 2025) ; AAOIFI, purification effective, pratiques et données à qualifier. Aucun ETF autorisé.'),
        task("FX","BCE : taux indicatif","OBSERVED" if fx["status"]=="RECENT_REFERENCE" else "TO_VALIDATE",
             "Référence indicative récente, jamais un taux d'exécution." if fx["status"]=="RECENT_REFERENCE" else "Tester un format officiel lors du prochain cycle local autorisé."),
        task("HISTORY","Historique brut","TO_VALIDATE",
             f'{sum(q["history_length_met"] for q in qualities)}/{len(stock)} actions au seuil brut de {WARMUP} séances ; aucune séance qualifiée.'),
        task("CONFORMITY","Contrôle AAOIFI et purification","TO_VALIDATE",
             "Comparer les sources autorisées, vérifier dates, méthodologie et preuve indépendante ; un statut ne vaut pas certificat."),
        task("RIGHTS","Droits de calcul et opérations sur titres","TO_VALIDATE",
             "Vérifier couverture, calendrier, ajustements, stockage et droits locaux/distants avant qualification."),
        task("PAPER","Paper trading prospectif","BLOCKED",
             "Aucun ordre de marché ; attendre qualification et approbation explicite."),
    ]
    return {"mode":"OFFLINE_RESEARCH_CHECKLIST","as_of":stamp,"tasks":tasks,
            "eligible_count":0,"prospective_orders":0,"real_orders":0}
