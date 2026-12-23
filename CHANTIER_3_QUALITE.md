# Chantier 3 — qualité des données
22 décembre 2026.

Le protocole figé Phase 6 demande 253 clôtures utilisables pour l'horizon long (voir examples/phase6_protocol.json, halal_quant/analysis.py). La fenêtre brute historique initiale du pilote était volontairement limitée à 100 lignes par appel. Un retour local de 99 clôtures implique au moins 154 séances supplémentaires pour le calcul long, **pas** 154 séances qualifiées.

Le diagnostic local sépare :
- longueur brute disponible et écart minimal au seuil du protocole ;
- dernière observation et cohérence avec le calendrier Nasdaq publié (initialement 2026–2027) ;
- opérations sur titres, prix d'exécution, droits d'usage distant : non qualifiés ;
- taux BCE : référence indicative, considérée ancienne après cinq jours calendaires (règle interne, pas une règle BCE) ; aucune qualification de prix d'exécution.

Pas de données inventées, pas de remplissage d'un jour manquant, pas de rétroqualification. L'audit reste en mode observation. L'historique ajusté des opérations sur titres doit être distingué du prix brut d'exécution. Toute exploitation future requiert un fournisseur autorisant le stockage et le calcul, la validation de la venue et devise, les données point-in-time et la conformité aux dates concernées. L'utilisateur garde ses réponses API localement ; la vue publique n'en reçoit aucune.

## Extension volontaire du 23 décembre 2026

- La [documentation des prix historiques](https://support.twelvedata.com/en/articles/5656039-how-to-get-historical-prices) décrit `outputsize` jusqu'à 5000. La [tarification](https://twelvedata.com/pricing) indique un crédit par symbole pour `/time_series` ; la [couverture US](https://support.twelvedata.com/en/articles/9935903-us-stock-market-data) inclut les historiques de fin de journée à partir de Basic. La profondeur effective de l'offre utilisateur et les droits de stockage et de calcul restent à confirmer ; aucun surclassement, aucune facturation acceptée.
- Au prochain cycle local autorisé, une option demande 270 lignes brutes au lieu de 100, avec consentement explicite. Une seule requête par titre/jour UTC, sans pagination ni relance automatique. L'ancienne fenêtre et tous les hash d'audit restent valables ; ne pas effacer runtime. Si l'offre ne fournit pas la profondeur, le diagnostic reste insuffisant.
- La fenêtre de 270 permet de viser au moins 253 séances antérieures après exclusion des bougies non finalisées, sans garantie du nombre retourné. À cette étape, le calendrier ne couvrait que 2026–2027 ; voir l’extension ci-dessous. Les cours restent bruts, non qualifiés ; aucun ordre, aucun export de cours. Pour les cycles suivants, conserver la fenêtre étendue si elle est autorisée.

## Calendrier historique étendu (23 décembre 2026)

- Couverture indicative des dates de séance : 1er janvier 2025 au 31 décembre 2027. Source 2025 : [Nasdaq, U.S. Holiday & Trading Hours 2025](https://www.nasdaq.com/docs/2025/01/06/2025holidayandtradinghours.pdf). Le [Trader Alert du 2 janvier 2025](https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2025-1) documente la fermeture exceptionnelle des actions américaines du 9 janvier 2025, également exclue. La [source 2026–2027](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) reste celle du chantier initial.
- Les clôtures anticipées du 3 juillet, 28 novembre et 24 décembre 2025 restent des séances valides. Une absence de barres pendant ces séances est signalée. Aucune interpolation, aucun prix synthétique substitué à une barre manquante.
- Le diagnostic peut désormais vérifier une fenêtre brute de 270 lignes chevauchant 2025 et 2026. `SCHEDULE_MATCH` n’est toujours pas une certification : la couverture complète des fermetures non planifiées, des suspensions individuelles, des opérations sur titres et des prix d’exécution reste à établir. Les anciens audits immuables conservent leur ancienne couverture. Le tableau de bord public continue d’afficher un instantané fictif/initial, jamais les cours privés.
