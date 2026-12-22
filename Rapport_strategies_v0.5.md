# HALAL QUANT AI — Phase 5 : stratégies et simulateur de portefeuille

**Version :** 0.5.0 — HQ-PORTFOLIO-0.5.0  
**Date :** 22 décembre 2026  
**Chef de projet :** Avishka Obeyesekara  
**État :** prototype de simulation synthétique livré ; aucune donnée de marché nouvelle ni autorisation de transaction réelle.

## 1. Objectif et périmètre

Transformer les résultats de l'analyse financière V0.4 en décisions exclusivement virtuelles, testables et auditables. Quatre comptes indépendants commencent chacun avec 1 000 € fictifs ; six apports mensuels fictifs de 250 € sont crédités, soit 2 500 € par compte. Aucun transfert, aucun capital réel, aucun courtier, aucun secret, aucune connexion de trading, aucune souscription payante.

Les instruments restent ceux des exemples de phase 4, identifiés par FICT: (actions A, B, C, D et ETF A, B). Les prix, les rendements, les cours de change, les événements sur titres, les dates de statut religieux et les données de fonds sont inventés pour tester les algorithmes. Ils ne sont ni des cotations ni une anticipation du marché de 2027. Le simulateur refuse le mode RESEARCH et ne peut pas transformer les sept instruments réels documentés de V0.3 en actifs négociables.

## 2. Les quatre stratégies

Les plafonds d'exposition et les seuils d'alerte P/E/D du cahier des charges sont conservés. Les autres paramètres sont des hypothèses internes de recherche proposées par le concepteur ; elles seront gelées ou ajustées selon un protocole préenregistré avant le backtest.

| Paramètre | Prudent P | Équilibré E | Dynamique D | Benchmark B |
|---|---:|---:|---:|---:|
| Capital initial | 1 000 € | 1 000 € | 1 000 € | 1 000 € |
| Apport mensuel | 250 € | 250 € | 250 € | 250 € |
| Plafond exposition risquée à la décision | 50 % | 75 % | 95 % | 100 % |
| Plafond d'une action directe | 5 % | 8 % | 12 % | Aucune action directe |
| Plafond d'un ETF | 30 % | 35 % | 45 % | 100 %, uniquement ETF A fictif |
| Seuil d'alerte drawdown (pause) | 10 % | 15 % | 20 % | Aucun, référence passive |
| Poids d'enveloppe ETF / actions au sein du budget risqué | 80 / 20 % | 70 / 30 % | 65 / 35 % | 100 / 0 % |
| Pondération signal long / moyen / court | 75 / 25 / 0 % | 50 / 35 / 15 % | 20 / 30 / 50 % | Pas de classement |
| Revue financière | Initiale et à chaque apport | Initiale, apports et toutes les 10 séances | Initiale, apports et toutes les 5 séances | Achat sur apports |
| Levier, short, fractions | Aucun | Aucun | Aucun | Aucun |

Les valeurs d'exposition sont des plafonds à exécution, calculés **après** coûts, pas des objectifs atteints en permanence. Les enveloppes sont réparties entre les deux meilleurs candidats du type concerné (60 % / 40 % des enveloppes, sous plafonds individuels). Si un seul titre est admissible, la part du second reste en cash. Si un titre est trop cher, le nombre de titres est réduit jusqu'à respecter toutes les limites, ou la transaction est refusée ; le cash non investi ne rapporte rien. La cible unique par instrument combine les trois horizons, sans addition de trois positions indépendantes. Les ETF sont classés séparément des actions. Aucun seuil d'achat score 65 ni stop-loss fixe −14 % ne sont repris du message frauduleux.

Le benchmark est un ETF fictif choisi avant la simulation (FICT:ETF_A), sans sélection opportuniste, acheté aux apports si le cash suffit et si son statut fictif le permet. Il n'est pas un ETF réel certifié ni une recommandation. Pour isoler la sélection du niveau d'exposition, les benchmarks à exposition ajustée et la référence passive islamique réelle resteront à construire en phase 6. Les trois profils actifs n'ont pas le même risque structurel ; comparer leurs gains bruts ne suffit pas à élire une stratégie.

## 3. Chaîne d'événements et garde-fous

À chaque séance de ce calendrier synthétique de jours de semaine :
1. 08 h UTC : dépôt fictif le cas échéant ; état disponible, données antérieures connues et recalcul du score V0.4 ; constitution d'une cible et enregistrement du signal (identifiant, version, statut, notes, empreinte d'entrée).
2. 14 h 30 UTC : ouverture fictive, cours en USD et change EUR/USD connus seulement à cette étape, traitement des splits et dividendes attribués aux positions antérieures, contrôle à nouveau de la conformité, contrôle du drawdown, vente des excédents éligibles avant achat pour les profils actifs. Les décisions de quantité utilisent la cotation disponible à l'exécution, pas la clôture future. La quantité est entière. Chaque tentative bloquée est journalisée si un ordre était envisagé ; l'absence de proposition n'est pas une transaction.
3. 21 h UTC : valorisation brute de positions au cours synthétique de clôture et change du jour ; calcul performance/drawdown et journal des dépassements passifs. Nouvelle barre accessible le jour UTC suivant à 06 h : jamais utilisée par le signal de la même séance.

Le calendrier n'est pas un calendrier d'une place réelle (il inclut par exemple le 1er janvier fictif). Les statuts SYNTHETIC_PASS, SYNTHETIC_BLOCK et SYNTHETIC_UNKNOWN miment le filtre ; ils ne sont pas des décisions AAOIFI. Dans le moteur réel, les garde-fous de preuves et fraîcheur de V0.3 restent ouverts. Le code retient seulement PASS pour achat et pour rééquilibrage ; les statuts changent dans le scénario à l'heure déclarée. Un instrument détenu qui devient douteux déclenche une pause verrouillée de toutes les opérations discrétionnaires du compte, sans liquidation automatique : revue religieuse indispensable. La mise en pause n'interrompt pas la valorisation, les apports et les événements sur titres. Les frais sont inclus dans le contrôle de plafonds ; un dépassement passif est journalisé, et un nouvel achat qui aggrave le dépassement est refusé (la garde est même plus stricte : aucun nouvel achat avant correction). Un seuil de drawdown déclenche une pause durable, pas un prix de vente, ni une garantie de perte maximale. Il n'y a pas de levée automatique de pause ni arrêt garanti en cas d'interruption système.

Le moteur en mémoire refuse les doublons d'identifiant d'événement ; le journal JSON append-only au cours d'une exécution permet le replay comptable. Il n'est pas une base transactionnelle durable : la reprise après crash ou le verrou d'idempotence inter-processus restent phase 7. Aucun flux réel ne peut entrer dans cette chaîne. La phase 5 utilise les scores synthétiques du moteur V0.4 et une porte de simulation séparée ; elle ne déverrouille pas les champs purchase_real/purchase_simulated des revues réelles V0.3/V0.4.

## 4. Comptabilité, coûts et mesure de performance

Solde en EUR, quantités entières, prix USD, change explicite EUR par USD. Prix de référence × quantité × change = notionnel de l'ordre, arrondi au centime ; les coûts sont débités en EUR, avec arrondi par excès au centime. Tous les ordres doivent respecter le cash disponible après coûts. Frais sur achat **et** vente :

- Commission = 0,65 € + 0,10 % du notionnel.
- Demi-spread = 0,05 % du notionnel (spread total fictif 0,10 %).
- Glissement adverse = 0,05 %.
- Conversion = 0,10 %.
- Minimum de notionnel : 15 €.
- Dividende fictif : brut en USD converti au change d'ouverture, coût de conversion 0,10 %, revendication de purification non chiffrée, aucun calcul de retenue fiscale ou paiement réel.

Exemple : 10 titres × 10 USD × 0,90 EUR/USD = 90 € ; commission 0,74 €, demi-spread 0,05 €, glissement 0,05 €, change 0,09 € ; débit 90,93 €. Ce barème est une hypothèse non associée à un courtier. Nous testons aussi le double de chaque composante de frais, même minimum.

Un split entier 2 pour 1 modifie la quantité à l'ouverture, la série brute est simultanément ajustée par le générateur et l'indice de rendement total ne subit pas un faux effondrement. Deux dates de dividendes hypothétiques permettent de vérifier les flux (avant opérations). Le moteur de purification de phase 2 n'est pas encore intégré à de véritables comptes d'émetteurs ; chaque compte indique NOT_QUANTIFIED_REVIEW_REQUIRED, même s'il n'y a pas de dividende (les obligations ne se limitent pas nécessairement à ces derniers). Les résultats ci-dessous sont **avant fiscalité et purification**, avec les seuls coûts simulés définis ci-dessus. Pas de frais de garde, éventuels impôts, règlement-livraison, carnet d'ordres, exécution partielle, spreads variables, liquidité réelle, frais récurrents séparés ETF ou contrôle de détention réelle. Les trajectoires fictives de fonds incorporent simplement des rendements inventés, pas un modèle détaillé de TER.

Valeur du compte (NAV) = cash + somme des positions valorisées en EUR. P&L = NAV finale − apports cumulés. Rendement pondéré dans le temps (TWR) neutralisant les apports, selon convention du simulateur : chaque apport est intégré au début du sous-intervalle de valorisation, sur NAV précédente; indice initial 1, multiplié quotidiennement par NAV clôture / (NAV précédente + apport). Le premier sous-intervalle utilise le dépôt de 1 000 €. Drawdown = 1 − indice / son plus haut, maximum sur les clôtures ; alerte supplémentaire à l'ouverture, sur base de l'indice et du pic en clôtures précédentes. Le TWR n'est pas P&L / total des apports. La méthodologie s'inspire du chaînage des rendements neutralisant les flux, sans prétendre respecter les normes GIPS.

Contrôles de cash et quantités : réconciliation indépendante du journal de tous les événements (y compris les coûts, splits et dividendes), valorisations quotidiennes recalculées depuis les prix synthétiques, calcul du TWR et des plafonds vérifié pour chaque achat. Toutes les valeurs monétaires de comptabilité sont en Decimal au centime, pas en float. Les scores financiers V0.4 restent des flottants de recherche.

## 5. Résultats effectivement obtenus

**138 séances fictives**, 21 décembre 2026 au 30 juin 2027 ; apports le 1er janvier, 1er février, 1er mars, 1er avril, 3 mai et 1er juin du calendrier synthétique (2 500 € par compte). Ce sont des expériences reproductibles fabriquées, pas un backtest historique ni des projections de rendement.

### 5.1 Scénario de base (baisse puis reprise inventées)

| Profil | NAV finale | P&L | TWR | Drawdown max | Coûts simulés | Ordres exécutés |
|---|---:|---:|---:|---:|---:|---:|
| P | 2 685,06 € | +185,06 € | +7,88 % | 7,18 % | 13,14 € | 15 |
| E | 2 761,32 € | +261,32 € | +10,92 % | 11,87 % | 17,89 € | 20 |
| D | 2 837,05 € | +337,05 € | +14,55 % | 14,85 % | 18,93 € | 20 |
| B | 2 816,66 € | +316,66 € | +13,34 % | 15,67 % | 12,17 € | 7 |

Le 10/05/2027 fictif, l'action B détenue par P/E/D reçoit un statut indéterminé à l'exécution : les trois comptes sont mis en pause et n'exécutent plus d'ordres, sans vendre aveuglément. B ne la détient pas. L'action C, même très bien notée, reste exclue ; les preuves insuffisantes de l'action D synthétique empêchent son classement. Les achats sont plafonnés : cash final P 1 455,72 €, E 989,66 €, D 644,26 €, B 3,28 €. La hausse ne démontre ni l'alpha, ni un choix de profil.

### 5.2 Stress : baisse plus sévère puis reprise fictive

| Profil | NAV finale | P&L | TWR | Drawdown max | Date alerte drawdown fictive |
|---|---:|---:|---:|---:|---|
| P | 2 290,19 € | −209,81 € | −14,58 % | 21,43 % | 16/02/2027 |
| E | 2 154,12 € | −345,88 € | −24,23 % | 34,71 % | 15/02/2027 |
| D | 2 079,21 € | −420,79 € | −29,54 % | 42,42 % | 16/02/2027 |
| B | 2 152,47 € | −347,53 € | −28,72 % | 48,28 % | Aucune (passif) |

Ce test illustre le risque résiduel après mise en pause : la valeur des positions continues peut chuter bien au-delà du seuil d'alerte. La pause protège seulement contre de nouveaux ordres discrétionnaires. Tous les portefeuilles ont une perte, y compris le prudent.

### 5.3 Sensibilité : frais doublés, même scénario de base

| Profil | NAV finale frais doublés | TWR frais doublés | Coûts doublés en barème (coûts observés) |
|---|---:|---:|---:|
| P | 2 672,19 € | +7,01 % | 26,01 € |
| E | 2 720,30 € | +8,68 % | 35,19 € |
| D | 2 807,78 € | +12,63 % | 37,75 € |
| B | 2 806,71 € | +12,70 % | 23,87 € |

Les coûts supplémentaires changent certaines quantités et décisions (y compris deux ventes dans ce scénario) ; la différence de NAV ne se réduit donc pas aux seuls frais supplémentaires. Les hypothèses ne prouvent pas la rentabilité d'un système réel.

## 6. Recette et livrables

248 tests automatisés réussis (191 précédents, 57 nouveaux) : compte/ordre, fractions/short/cash, seuils après frais, prix manquant, signal postérieur, calendrier, statuts/recontrôle à l'exécution, double traitement, splits, dividendes, TWR, replay, coût et valorisation recalculés, 3 scénarios. Vérification des hashes à la décompression de l'archive et reproduction des JSON. Les résultats incluent les 138 valorisations et journaux par compte, coûts et transitions. Le code du prototype ne nécessite aucune dépendance externe en Python 3.12.

Les limites de phases 2–4 sont conservées : pas de certification religieuse, pas de série réelle point-in-time qualifiée, pas de collecte live validée, pas de véritable modèle ML prédictif, pas de données de prix ou de devises réelles intégrées. Coût technique engagé 0 €/mois ; éventuels coûts réels ultérieurs à évaluer.

## 7. Phase 6 — protocole et validation empirique

Avant de tester des marchés réels : sélectionner des données historiques obtenues licitement, horodatées et ajustées (incluant corporate actions, calendriers, change et dates de disponibilité des preuves religieuses et comptes), bâtir un univers historique sans biais de survivance, geler les poids, paramètres et règles, découper périodes chronologiques et hors échantillon. Définir benchmark islamique vérifié et références passives de risque/exposition comparable (poche cash + référence). Tester coûts, délais, liquidité, données manquantes, dégradation des statuts, scénarios de pertes et robustesse multi-périodes. Conserver tous les essais. Aucun signal, seuil, ou résultat actuel ne doit servir de prévision, et aucun achat réel n'est envisagé.

## 8. Références méthodologiques

Les sources éclairent les principes de calcul et de coût ; elles ne valident pas nos allocations, frais, choix religieux ou performances. Consultées le 22/12/2026.
- AMF, 18 octobre 2023, [Comprendre les frais des placements financiers](https://www.amf-france.org/fr/espace-epargnants/les-frais-des-placements-financiers/comprendre-les-frais-des-placements-financiers).
- AMF, [Comprendre nos simulateurs de frais et d'épargne](https://www.amf-france.org/fr/espace-epargnants/lexique-simulateurs-et-outils-pratiques/nos-simulateurs) : exemples de commissions fixes et proportionnelles.
- CFA Institute, GIPS Standards Handbook for Firms (2020), [Provision 2.A.24](https://www.gipsstandards.org/standards/gips-standards-for-firms/gips-standards-handbook-for-firms/) : neutralisation des flux externes et liaison géométrique des rendements périodiques.
- SEC, Investor.gov, [Beginners' Guide to Asset Allocation, Diversification, and Rebalancing](https://www.investor.gov/additional-resources/general-resources/publications-research/info-sheets/beginners-guide-asset) : rééquilibrage et coûts.
- Référentiel du projet V0.4 et rapport de conformité V0.2 (normes et limites documentées dans l'archive).

Ce rapport est une validation d'ingénierie sur données artificielles ; ni un conseil en investissement, ni une fatwa, ni une autorisation de production.
