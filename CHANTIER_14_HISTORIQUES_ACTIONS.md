# Chantier 14 — Historiques des quatre actions et stabilité des captures

24 décembre 2026. Diagnostic local de la qualité brute, sans nouvelle collecte, sans qualification et sans décision de marché.

## Périmètre et références

Les quatre actions Nasdaq déjà suivies (AAPL, AMD, MSFT, NVDA) disposent d'un collecteur quotidien Twelve Data dans le registre prospectif. Les requêtes enregistrées peuvent comporter 100 ou 270 lignes ; dans les deux cas, le code demande explicitement `adjust=none`. C'est une requête, **pas** une attestation du fournisseur que chaque valeur est non ajustée. Le [centre d'aide Twelve Data sur les ajustements](https://support.twelvedata.com/en/articles/5179064-are-the-prices-adjusted) décrit l'ajustement des séries journalières pour les fractionnements et le traitement possible des événements côté client. Le [centre d'aide sur les problèmes de données](https://support.twelvedata.com/en/articles/5183240-problems-with-data) évoque aussi des écarts de sources. Ces pages consultées le 24/12/2026 ne prouvent pas le traitement d'une capture particulière.

Le seuil de 253 séances provient du protocole interne figé, voir [CHANTIER_3_QUALITE.md](CHANTIER_3_QUALITE.md) pour les sources officielles Nasdaq 2025–2027 et le seuil prudent de publication. Les contrôles précédents de calendrier et de longueur sont repris, pas remplacés.

## Option 15

- Ouvre en lecture seule `runtime/prospective.sqlite` ; aucun nouveau registre, aucune requête API, aucune date ou valeur privée affichée.
- Vérifie la cohérence du registre, les empreintes des captures, les relations SQLite et la chronologie. Rejoue le parseur des deux dernières tentatives par instrument : identité, URL sans secret, intervalle, devise, fenêtre, schéma, OHLCV, exclusion de la bougie potentiellement inachevée selon l'horodatage de capture. Compare au rapport d'ingestion initial. Une tentative échouée, encore incomplète à la date d'audit ou invalide n'est jamais ignorée au profit d'une ancienne.
- Pour la dernière capture : nombre brut de séances, seuil, calendrier à la date de capture et à la date d'audit, nombres de séances absentes/inattendues à la capture et de volumes nuls. Un volume nul est un signal à examiner, pas automatiquement une erreur.
- Compare uniquement les deux dernières captures réussies et valides (si ce sont les deux dernières tentatives), avec chacune un calendrier concordant à sa propre date de capture et un MIC identique. Pour chaque séance commune, compare les cinq champs numériques OHLCV à égalité décimale, sans marge ni arrondi. Une différence de présentation décimale ne compte pas comme révision de valeur. Sépare les séances identiques, modifiées, les différences OHLC, clôture et volume, ainsi que les séances propres à l'une ou l'autre fenêtre. Les sous-compteurs peuvent se chevaucher.
- Une fenêtre étendue peut donner des dates supplémentaires ou une fenêtre roulante en perdre, sans modification de valeurs sur les séances communes. Les séances non communes ne sont pas déclarées manquantes sur cette seule base ; seul le calendrier de chaque capture vérifie les dates attendues dans sa propre plage.

## Limites et prochaine étape

La stabilité entre deux réponses du même fournisseur n'est pas une validation indépendante, ni une preuve de couverture des distributions, splits, suspensions, ajustements effectifs ou prix négociables. Une différence de OHLCV ne dit pas pourquoi elle existe. Aucune valeur n'est corrigée, ni conservée dans un nouveau fichier, ni sélectionnée pour un ordre.

Le prochain chantier de données devra qualifier séparément les événements sur titres des actions et le traitement du fournisseur ; en parallèle, le World Xetra reste soumis à clarification externe de devise et de change. Les contrôles AAOIFI et purification et les droits d'utilisation restent ouverts. Le paper trading et les transactions réelles restent bloqués.
