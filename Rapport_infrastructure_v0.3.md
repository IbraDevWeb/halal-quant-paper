# HALAL QUANT AI — Phase 3 : Infrastructure et acquisition des données

**Version :** 0.3.0  
**Date :** 21 décembre 2026  
**État :** jalon technique livré et pilote documentaire exécuté ; collecte automatique réelle non validée.  
**Chef de projet :** Avishka Obeyesekara

## 1. Décision de conception

Le chef de projet autorise l'utilisation des screeners gratuits existants et des ETF islamiques documentés. Le référentiel religieux reste AAOIFI. Les attestations externes sont des preuves à qualifier, pas des autorisations automatiques ni des fatwas individuelles. Un statut "halal" d'un service n'est pas assimilé à un certificat de conformité signé. Les méthodes, dates, périmètres et éventuelles divergences sont conservés.

Le budget logiciel de départ reste 0 €/mois. La phase 3 n'engage ni abonnement, ni inscription, ni courtier, ni clé API, ni capital. Les 1 000 € initiaux et 250 €/mois restent des paramètres du futur simulateur, pas des fonds investis. L'objectif des trois horizons reste inchangé.

## 2. Sources qualifiées

| Source | Usage prévu | Accès et limites |
|---|---|---|
| Zoya | Statut des actions selon sa mise en œuvre déclarée d'AAOIFI | Consultation gratuite des statuts publics. Rapports détaillés, intégrations, accès API réel selon offres payantes ; sandbox API ne remplace pas les données réelles. |
| Musaffa | Deuxième statut indépendant, confrontation des résultats | Offre gratuite limitée ; conditions d'un accès automatisé gratuit non établies. Aucun scraping. |
| SEC EDGAR | Identité et publications réglementaires des émetteurs US | API publique sans clé. Identité User-Agent demandée, limite SEC de 10 requêtes/s : le prototype se limite à 1 requête/s par instance de transport et met en cache. Pas un screener halal. |
| Gestionnaires iShares et HSBC AM | ISIN, documents réglementaires, documents du comité Shariah | Documents accessibles publiquement ; ici, notes manuelles privées et liens. Pas de collecte massive ni de redistribution commerciale des données. |
| MSCI | Comprendre l'indice sous-jacent et ses règles | Méthodologies officielles, différentes variantes ; la licence d'exploitation automatisée des constituants n'est pas établie. |
| Alpha Vantage | Source envisagée pour l'historique de cours quotidien | Clé et quota ; offre gratuite annoncée à 25 requêtes/jour pour les API éligibles, couverture et accès réel aux endpoints à confirmer. Import local uniquement, conditionné aux droits de l'opérateur. |

**Conclusion opérationnelle :** la consultation documentaire est faisable gratuitement ; je n'ai pas établi qu'une API gratuite autorise une automatisation illimitée des deux screeners. Ne pas contourner les limites d'accès. Le budget 0 € est compatible avec cette preuve de concept, non une garantie de fonctionnement permanent gratuit ou en temps réel.

## 3. Architecture implémentée

1. Référentiel des instruments : action identifiée par marché/ticker + CIK SEC ; ETF par ISIN de la part exacte. Un ETF n'est pas encore associé à une place de négociation sélectionnée.
2. Registre des preuves : URL, source, date publiée si connue, date/heure réelle d'acquisition, classification, notes, empreinte SHA-256. Une donnée sans date n'est jamais rajeunie artificiellement. Les corrections s'ajoutent à l'historique ; les tables d'audit interdisent les mises à jour et suppressions ordinaires.
3. Collecte SEC : transport HTTPS sur domaine autorisé, contact opérateur, délai, plafonnement de la taille, vérification de l'émetteur, cache, journal des appels, conservation du JSON brut et sélection de faits comptables avec unité, période, date de dépôt et identifiant de filing. Pas de conversion automatique en ratios AAOIFI.
4. Import de cours : série quotidienne OHLCV, monnaie, dates et cohérence de prix/volume vérifiées, empreinte du document source. Le connecteur accepte le format prévu, pas tous les formats possibles.
5. Contrôle temporel : aucune observation connue après la date de revue ; données fictives séparées. Les dictionnaires de preuve ne constituent pas une base de données historique point-in-time complète.
6. Revue : statut candidat, preuves insuffisantes, désaccord, doute, restrictions ETF, rapport de panel à examiner. La phase 3 interdit toutes les prises de position.

Les empreintes aident à détecter une modification ; elles ne certifient pas l'authenticité documentaire. SQLite et ses déclencheurs ne sont pas un système inviolable contre un administrateur ayant accès à la base. Pour la production, sauvegardes, contrôle des droits et chaîne d'audit indépendante seront à prévoir.

### Règles internes provisoires

Pour une action, deux sources distinctes déclarant une méthode AAOIFI et un statut positif concordant sont nécessaires au statut **candidat à revue**. Pour le pilote, une observation datée doit avoir au maximum 90 jours et sa capture au maximum 7 jours. Ce sont des choix d'ingénierie prudentiels, pas des exigences religieuses d'AAOIFI. Une divergence, un doute, une donnée manquante ou ancienne empêchent le statut candidat. Un ETF nécessite l'examen de sa part, du fonds, de la méthodologie exacte, du périmètre et de la période de l'avis signé, ainsi que des dispositifs opérationnels (prêts de titres, change, cash, réplication, purification). Un indice islamique n'est pas à lui seul un certificat du fonds. Aucun résultat de phase 3 n'est une validation religieuse finale.

## 4. Pilote documentaire au 21 décembre 2026

4 actions et 3 ETF, **16 observations** : 8 statuts externes, 7 documents de fonds et 1 extrait de filing SEC. La sélection est illustrative, pas une liste d'achat.

| Instrument | Constat documentaire | Résultat du moteur |
|---|---|---|
| Apple — AAPL | Zoya (21/12), Musaffa (09/12) : conformes selon les services | Candidat recoupé, aucune autorisation |
| Microsoft — MSFT | Zoya (20/12), Musaffa (23/11) : doute/questionable | Revue obligatoire : doute |
| Nvidia — NVDA | Zoya (19/12) et Musaffa : positif, mais dernière mise à jour Musaffa du 19/09 (93 jours au 21/12) | Preuves insuffisantes |
| AMD — AMD | Zoya (21/12) : positif ; Musaffa page sans date, affichages contradictoires positif/non couvert | Conflit de preuves |
| iShares MSCI World Islamic UCITS ETF USD (Dist), IE00B27YCN58 | KID et prospectus ; plafond contractuel de prêt de titres | Restrictions à examiner |
| iShares MSCI USA Islamic UCITS ETF USD (Dist), IE00B296QM64 | Fiche du fonds et prospectus ; idem | Restrictions à examiner |
| HSBC MSCI World Islamic Screened UCITS ETF USD (Acc), IE000X9FTI22 | KIID, supplément et avis Shariah signé couvrant 2025 | Rapport de panel à examiner |

**Cas HSBC :** l'avis du comité inclus au rapport annuel 2025, daté du 22 avril 2026, couvre explicitement le sous-fonds World. Il mentionne des directives d'investissement conformes aux standards AAOIFI et porte les noms de Dr Mohamed Elgari, Dr Aznan Hasan et Sheikh Nizam Yaquby. Le supplément mentionne notamment FAS 14 et la possibilité de couverture de change déclarée conforme. Il s'agit d'une preuve documentaire plus forte qu'un simple label, mais limitée à son périmètre et à sa période. Le PDF signé n'est pas archivé localement dans cette version ; seule la note de lecture sourcée l'est. Aucun certificat distinct n'a été obtenu, et l'absence de prêt de titres n'est pas établie.

**Cas iShares :** le prospectus iShares II, page 99, mentionne pour les deux fonds une valeur attendue de 0 à 1 % et un maximum de 1 % de prêt de titres. C'est une autorisation/plafond documentaire, pas la preuve que des prêts ont été effectués, ni une conclusion d'interdiction religieuse. Il faut rapprocher cette disposition des restrictions Shariah, des rapports effectifs et d'un avis du comité. La livraison ne contient pas de copie d'un certificat périodique signé de ces deux fonds.

**Exemple comptable :** rapport annuel Microsoft FY2026, déposé le 29 juillet 2026, revenu total déclaré de 331 839 millions USD sur l'exercice clos le 30 juin 2026 = 331 839 000 000 USD. Extrait saisi manuellement de la SEC ; ce n'est pas un ratio halal, ni une collecte XBRL en direct.

## 5. Recette et limites

- 118 tests automatisés passent (77 de phase 2, 41 nouveaux). Les nouveaux tests couvrent notamment identité, ISIN, sources, dates futures, séparation des fixtures, dédoublonnage, refus des preuves incomplètes, collecte SEC sur réponses fictives, incohérences des cours et imports.
- Base SQLite réelle documentaire et revue JSON livrées. 0 achat réel, 0 achat simulé, 0 performance.
- Collecteur SEC testé hors réseau sur fixtures ; appel réel non réalisé dans cet environnement. Données de cours réelles non récupérées ou importées. Aucun test de débit réel ou de disponibilité continue.
- Association automatique aux ratios AAOIFI, historique point-in-time complet, événements corporate (splits et dividendes), conversions EUR/USD, univers large, traitement de la purification réelle, frais et exécution : non livrés à cette phase.
- Aucun usage de données non autorisé ni abonnement ; les droits doivent être revalidés lors d'une exploitation automatique.
- La règle de recoupement entre services ne garantit ni l'exactitude des deux services, ni la conformité du titre. Des services peuvent partager les mêmes données sources ; indépendance effective à vérifier. Aucune certification AAOIFI du logiciel.
- Le robot n'est pas déployé en continu. Le budget de développement de cette version n'implique pas que les données et le fonctionnement continu seront toujours gratuits.

## 6. Phase 4 proposée

Développer un moteur d'analyse fondamentale et quantitative, indépendamment de la sélection religieuse. Tester avec données fictives avant intégration des flux réels licites. Préparer indicateurs de valorisation, solidité financière, croissance, momentum, volatilité et liquidité ; distinguer frais, change et qualité des données. Conserver les dates réelles de disponibilité pour éviter le regard vers le futur. Aucun score financier ne peut lever le blocage religieux ou documentaire.

Ne pas publier de résultat de stratégie réelle avant d'avoir les historiques autorisés et point-in-time nécessaires ; préparer ensuite les trois stratégies, un benchmark pertinent et un simulateur de portefeuille. Le jalon logiciel de la phase 3 est franchi, mais sa recette de collecte live et de données de prix reste à exécuter. Cette réserve doit demeurer ouverte.

## 7. Sources primaires et repères documentaires

Consultées le 21/12/2026 (sauf dates historiques explicitement indiquées ci-dessus). Pages de services évolutives ; les notes ne figent pas leur contenu original. Les sources et dates propres à chaque instrument figurent aussi dans le JSON du pilote.

- Zoya : [site et outil](https://zoya.finance/), [documentation développeur](https://developer.zoya.finance/), [centre d'aide](https://help.zoya.finance/) ; pages [AAPL](https://zoya.finance/stocks/aapl), [MSFT](https://zoya.finance/stocks/msft), [NVDA](https://zoya.finance/stocks/nvda), [AMD](https://zoya.finance/stocks/amd).
- Musaffa : [site](https://musaffa.com/), pages [AAPL](https://musaffa.com/stock/AAPL/), [MSFT](https://musaffa.com/stock/MSFT/), [NVDA](https://musaffa.com/stock/NVDA/), [AMD](https://musaffa.com/stock/AMD/).
- SEC : [EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [accès aux données](https://www.sec.gov/about/developer-resources), [Microsoft Form 10-K FY2026](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm).
- BlackRock/iShares : [KID World, 01/07/2026](https://www.ishares.com/gls-download/literature/kiid/eu-priips-ishares-msci-world-islamic-ucits-etf-usd-dist-ie00b27ycn58-en.pdf), [fiche USA, données au 31/10/2026](https://www.ishares.com/gls-download/literature/fact-sheet/isus-ishares-msci-usa-islamic-ucits-etf-fund-fact-sheet-en-gb.pdf), [Prospectus iShares II plc, dont tableau p.99](https://www.ishares.com/gls-download/literature/prospectus/ishares-ii-plc-prospectus-en.pdf).
- HSBC Asset Management : [KIID du 28/01/2026](https://www.assetmanagement.hsbc.co.uk/api/v1/download/document/ie000x9fti22/gb/en/kiid), [rapport annuel du 31/12/2025, avis signé le 22/04/2026, p.51 du PDF](https://www.assetmanagement.hsbc.co.uk/api/v1/download/document/ie000qmihy81/gb/en/annual%20report#page=51), [supplément du fonds](https://www.assetmanagement.hsbc.co.uk/api/v1/download/document/ie000f26vw68/gb/en/supplement).
- MSCI : [méthodologie et familles d'indices islamiques](https://www.msci.com/indexes/group/islamic-indexes) — vérifier la variante exacte, les dénominateurs et l'ensemble des règles.
- Alpha Vantage : [documentation API](https://www.alphavantage.co/documentation/) et [FAQ premium/quota](https://www.alphavantage.co/premium/).

**Avertissement :** ce rapport est un résultat d'ingénierie et de recherche documentaire. Le pilote ne constitue ni une recommandation d'investissement, ni un avis religieux indépendant, ni une promesse de rendement.
