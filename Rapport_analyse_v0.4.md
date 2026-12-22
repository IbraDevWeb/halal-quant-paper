# HALAL QUANT AI — Phase 4 : moteur d'analyse financière

**Version :** 0.4.0  
**Date :** 21 décembre 2026  
**Chef de projet :** Avishka Obeyesekara  
**État :** moteur de recherche hors ligne livré ; validation empirique et collecte réelle non réalisées.

## 1. Objet et décision de conception

Le projet cherche à comparer trois horizons d'investissement (long, moyen, court, sans scalping) dans un univers documenté comme compatible avec les exigences islamiques. La conformité religieuse reste une barrière indépendante : un score financier élevé ne pourra pas rendre éligible un instrument bloqué ou indéterminé. Les profils prudent, équilibré et dynamique constituent les stratégies de portefeuille de la prochaine phase ; ils ne sont pas identiques aux trois horizons d'analyse.

Le **HALAL QUANT SCORE** est un indice interne de recherche financière de 0 à 100. Il ne représente ni une probabilité de gain, ni une note halal, ni un rendement prévisionnel, ni un signal négociable. Le moteur est déterministe et explicable, pas un modèle d'IA entraîné. Aucun seuil d'achat n'est retenu. Aucun ordre réel ou simulé n'est permis, même si les calculs fictifs atteignent 100.

Le code utilise Python (bibliothèque standard, sans abonnement). La phase 4 reprend la V0.3 et isole les métriques et scores synthétiques du registre documentaire réel. Les données réelles non qualifiées restent sans note. Il n'y a pas de dépense technique récurrente engagée.

## 2. Repères académiques et financiers

Les axes valorisation, rentabilité et tendance sont inspirés de familles de facteurs étudiées dans la finance quantitative. Les définitions de Kenneth R. French (Dartmouth/Tuck) documentent notamment les ratios book-to-market, bénéfices/capitalisation et la construction du facteur momentum à partir des rendements passés. La SEC fournit des définitions pédagogiques des états financiers d'une entreprise. Investor.gov distingue les ETF, leurs frais, leurs risques et leur prix sur le marché par rapport à la valeur liquidative. Ces références appuient les concepts, **pas** les seuils ni les poids de notre programme. Notre score ne reproduit aucun portefeuille Fama-French et n'utilise aucun taux sans risque ou instrument financier à intérêt dans sa construction.

Sources consultées le 21/12/2026 :
- Kenneth R. French, [Variable Definitions](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/variable_definitions.html) (data library, page évolutive).
- Kenneth R. French, [Description of Fama/French 5 Factors for Developed Markets](https://mba.tuck.dartmouth.edu/pages/faculty/Ken.French/Data_Library/f-f_5developed.html) (données affichées jusqu'en septembre 2026).
- Kenneth R. French, [Monthly Momentum Factor](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor.html) (données affichées jusqu'en octobre 2026).
- U.S. Securities and Exchange Commission, [Glossary — Financial Statements](https://www.sec.gov/resources-small-businesses/glossary) ; [What is an income statement?](https://www.sec.gov/files/income-statement-building-blocks.pdf).
- SEC, Investor.gov, [Exchange-Traded Funds (ETFs)](https://www.investor.gov/introduction-investing/investing-basics/investment-products/mutual-funds-and-exchange-traded-2), page évolutive.

## 3. Moteur pour les actions

Les ratios de revenu, croissance et bilan sont calculés sur deux exercices annuels consécutifs (350 à 380 jours, bornes incluses). Les valeurs de rendement des bénéfices et de fonds propres des exemples normalisés se rapportent aux actions ordinaires ; ils ne sont pas déduits automatiquement de concepts SEC insuffisamment précis. Le ratio P/E est fourni en diagnostic uniquement : indéfini lorsque le bénéfice est nul/négatif. Les valeurs sont exprimées en ratios décimaux dans le JSON (0,10 = 10 %).

| Dimension | Mesure | Formule | Valeur mauvaise → favorable (hypothèse interne) |
|---|---|---|---|
| Valorisation | Rendement des bénéfices | Bénéfice net attribuable aux ordinaires / capitalisation | 0 % → 10 % |
| Valorisation | Fonds propres/capitalisation | Fonds propres ordinaires / capitalisation | 0 % → 100 % |
| Qualité | Marge opérationnelle | Résultat opérationnel / chiffre d'affaires | −5 % → 25 % |
| Qualité | Rentabilité actifs (proxy ROA) | Bénéfice net ordinaires / actifs de fin d'exercice, non moyenne | −5 % → 15 % |
| Qualité | Passifs/actifs | Total passifs / actifs de fin d'exercice | 90 % → 20 % |
| Croissance | Croissance du chiffre d'affaires | CA exercice courant / CA précédent − 1 | −15 % → +20 % |

Le ratio total passifs/actifs est un indicateur financier général : il ne représente pas les dettes avec intérêts et ne constitue pas un ratio AAOIFI. Une capitalisation de même devise, connue à la séance de référence, est requise pour la valorisation. Les bénéfices négatifs restent négatifs (rendement pénalisé) ; une baisse ou une absence de données n'est pas assimilée à zéro.

## 4. Données de marché et analyse de tendance

Les calculs exigent une série de rendement total ajustée (places, dividendes, splits à valider en données réelles), une série de prix de clôture non ajustée pour la liquidité, les volumes, un calendrier de séances et leurs dates de connaissance. **Seul le format fictif explicitement déclaré** est accepté pour la notation. Les cours bruts du collecteur V0.3 restent non qualifiés ; aucun accès live n'a été testé.

| Mesure | Calcul | Valeur mauvaise → favorable |
|---|---|---|
| Momentum 21 séances | TRI(t)/TRI(t−21) − 1 | −10 % → +10 % |
| Momentum 63 séances | TRI(t)/TRI(t−63) − 1 | −20 % → +20 % |
| Momentum long 252–21 séances | TRI(t−21)/TRI(t−252) − 1 | −30 % → +30 % |
| Volatilité 63 rendements | Écart-type échantillon des rendements simples × √252 | 60 % → 10 % |
| Drawdown maximum 126 rendements | Plus grande baisse d'un sommet vers un creux sur 127 points de TRI | 45 % → 5 % |
| Liquidité | Moyenne sur 20 séances de clôture brute × volume | 100 000 → 20 000 000 USD/séance |

TRI = indice de rendement total (dividendes réinvestis selon une convention de série). La moyenne mobile 50/200 est un diagnostic supplémentaire (ratio des moyennes moins 1), pas un composant du score. Les 252 séances/an sont une convention d'annualisation, non une certitude de calendrier. Le volume en dollars est un proxy, pas un spread effectif, ni une garantie d'exécution. La volatilité et le drawdown historiques ne mesurent pas la perte maximale future.

## 5. Modèle distinct pour les ETF

Ne pas appliquer le P/E de l'entreprise de gestion au fonds. Les indicateurs propres au fonds sont :

| Mesure | Calcul | Valeur mauvaise → favorable |
|---|---|---|
| Frais | Ratio annuel de frais déclaré (pas les frais totaux de l'investisseur) | 1 % → 0,1 % |
| Concentration top 10 | Somme des poids des dix premiers titres, proxy de diversification | 70 % → 15 % |
| Écart de suivi absolu | Valeur absolue de (rendement total annuel fonds − rendement total annuel indice) | 3 points de % → 0 |

La comparaison exige même période annuelle, devise et rendements totaux cohérents. L'écart de suivi n'est pas le tracking error (volatilité de la différence de rendement). Le top 10 ne décrit pas les expositions sectorielles, géographiques, les corrélations entre fonds ou la diversité réelle. Les frais ici n'incluent pas spread, courtage, change, fiscalité ni purification. Les données et restrictions Shariah restent contrôlées dans le moteur de conformité séparé. Les autres facteurs communs aux ETF proviennent du §4.

## 6. Normalisation et pondérations

Chaque mesure brute reçoit une note via interpolation linéaire entre un point mauvais b et favorable g :
`score(x) = min(100, max(0, 100 × (x − b)/(g − b)))`.
Lorsque le plus faible est souhaité (frais, volatilité, etc.), g est inférieur à b. Ce choix donne des notes comparables dans un groupe, mais ne constitue pas un étalonnage statistique. Les mesures d'un groupe ont le même poids au sein du groupe. Score final = somme des notes des groupes multipliées par leurs poids/100. Les calculs utilisent des flottants de recherche et les scores finaux sont arrondis à deux décimales. Un groupe incomplet manque entièrement ; aucune renormalisation des autres poids : une note finale est absente si un groupe requis est absent. Le pourcentage de couverture mesure les poids disponibles, pas la fiabilité des données.

### Actions

| Groupe | Long | Moyen | Court |
|---|---:|---:|---:|
| Valorisation | 25 % | 20 % | 5 % |
| Qualité | 30 % | 20 % | 10 % |
| Croissance | 15 % | 10 % | 5 % |
| Momentum de l'horizon | 10 % | 30 % | 45 % |
| Stabilité (volatilité et drawdown) | 15 % | 15 % | 20 % |
| Liquidité | 5 % | 5 % | 15 % |

### ETF

| Groupe | Long | Moyen | Court |
|---|---:|---:|---:|
| Frais | 25 % | 15 % | 5 % |
| Concentration | 25 % | 15 % | 5 % |
| Écart de suivi | 15 % | 15 % | 10 % |
| Momentum de l'horizon | 10 % | 30 % | 45 % |
| Stabilité | 20 % | 20 % | 20 % |
| Liquidité | 5 % | 5 % | 15 % |

Identifiant de politique : HQ-ANALYSIS-0.4.0. Tous les poids, ancres, fenêtres, limites de fraîcheur et conventions USD sont **des choix de recherche provisoires du concepteur**, non des paramètres religieux ni une optimisation constatée sur le marché. Les classements sont distincts par type d'actif et par horizon. Aucun score d'action n'est comparé directement au score d'un ETF. Avant tout test hors échantillon, geler la politique V0.4 ou préenregistrer explicitement les variantes et consigner tous les résultats.

## 7. Contrôles de temporalité et reproductibilité

- Chaque analyse possède une date de référence explicite, une version de politique et une empreinte des données fictives.
- Aucun cours du jour en cours ou séance future n'est utilisé. Les dates de connaissance sont vérifiées ; une observation connue après la date de référence est exclue du calcul. Les ensembles de séances observées et attendues doivent coïncider ; en cas de trou, pas de signal marché. Le calendrier du pilote est artificiel (jours de semaine), pas un calendrier d'une bourse.
- Fraîcheur interne : dernière séance (7 jours calendaires), exercice annuel (550 jours), dossier ETF (120 jours). Les exemples supposent un univers USD ; pas de conversion implicite EUR.
- Les ratios SEC partiels utilisent uniquement des faits bruts US-GAAP USD, annuels, d'un même accession et de périodes cohérentes disponibles à la date d'analyse ; valeurs contradictoires, ambiguïtés et amendements détectés nécessitant revue ne sont pas fusionnés. Les diagnostics sont distincts de la note et ne certifient pas la normalisation comptable. Des amendements non captés ou des faits incomplets peuvent rester invisibles.
- Aucun score ni classement n'ouvre l'achat. Le filtre de classements fictifs ne retient que les fixtures de statut SYNTHETIC_PASS et à données complètes. Les exemples bloqués peuvent avoir une note financière à seule fin de tester le blocage.
- Le registre réel est ouvert en SQLite lecture seule. La date de disponibilité de l'identité seule n'étant pas enregistrée en V0.3, l'audit n'inclut que les instruments avec preuve/fait/cours disponible à la date de revue ; ceci ne reconstitue pas un univers historique.

## 8. Résultats effectivement obtenus

### 8.1 Expérience fictive

Données générées de façon déterministe (trajectoires mathématiques, entreprises et fonds inexistants). Pas de taux de rendement de stratégie, pas de P&L.

| Actif fictif | Long /100 | Moyen /100 | Court /100 | Classement de test |
|---|---:|---:|---:|---|
| ACTION_A | 87,10 | 79,65 | 77,91 | Admise |
| ACTION_B | 55,51 | 62,24 | 84,16 | Admise |
| ACTION_C_BLOCK | 94,00 | 93,05 | 98,95 | **Exclue** : contrôle fictif bloquant |
| ACTION_D_INCOMPLETE | — | — | — | Exclue : historique insuffisant et statut indéterminé |
| ETF_A | 89,57 | 82,33 | 78,36 | Admis (classe ETF séparée) |
| ETF_B | 61,24 | 69,12 | 83,56 | Admis (classe ETF séparée) |

Les écarts sont créés intentionnellement par les fixtures : A privilégie des fondamentaux/frais plus favorables, B est plus tendanciel à court terme. Il s'agit d'une démonstration du fonctionnement logique, pas d'une preuve de qualité prédictive. C a une note élevée mais n'apparaît dans aucun classement. Tous les champs d'autorisation d'achat restent faux, même pour les quatre fixtures classables.

### 8.2 Audit de la base réelle issue de phase 3

Au même instant documentaire de référence que la V0.3 (21/12/2026, 15:51:52 UTC), 7 instruments sont identifiés, 16 observations documentaires. Aucun cours réel, aucun fait comptable XBRL collecté via API. L'extrait de rapport SEC de Microsoft n'est pas un ensemble de comptes complet. **0 note réelle calculée** ; pas de classement réel. Les statuts de conformité documentaires sont repris sans les promouvoir au statut autorisé.

### 8.3 Recette logicielle

191 tests automatisés réussis, dont 118 conservés de V0.3 et 73 nouveaux. Cas couverts : ratios, limites de domaines, pertes comptables, formules temporelles, adj/acquisition, trous de série, données tardives, poids, règles d'abstention et couverture, isolement des ETF, distinction actif bloqué/score, mode fictif/réel, vérification SQLite lecture seule, cohérence d'un accession annuel, absence de recours à des données futures.
Le fichier de résultats de tests et les JSON reproductibles se trouvent dans l'archive.

## 9. Prérequis et phase suivante

La recette de logiciels de phase 4 est franchie ; la validation sur des marchés réels reste à effectuer. Aucun connecteur en ligne, prix réel nouveau, clé d'API ou source de cotation qualifiée n'a été ajouté. Prochaines briques : mapping comptable normalisé (revenus, bénéfice attribuable, capitaux propres, capitalisation point-in-time), cours total return et calendrier autorisés, sources de splits et dividendes, normalisation ETF et place d'exécution, provenance des données, change EUR/USD sans regard futur, contrôle des seuils de données. Le budget 0 € ne garantit pas la disponibilité de ces données gratuites.

Phase 5 : définir trois comptes indépendants (prudent, équilibré et dynamique), chacun simulant 1 000 € initiaux + 250 €/mois, ainsi que le benchmark passif aux mêmes apports. Concevoir le contrôle de conformité, l'exposition, les limites de positions, l'interdiction de short/levier, les frais, le change, les ordres entiers et la comptabilité. On peut les tester sur scénarios synthétiques ; avant une vraie simulation historique, il faudra les données qualifiées et des règles gelées. Aucun ordre ni installation chez le chef de projet.

Ce livrable ne comporte ni conseil d'investissement, ni certification religieuse, ni prévision de rendement.
