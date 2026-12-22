# HALAL QUANT AI — Phase 7B : qualification des sources et observation prospective
**Version 0.7.1 — 22 décembre 2026**  
Chef de projet : Avishka Obeyesekara

## 1. Résumé de décision
Jalon technique : collecteur local et garde-fous prospectifs livrés, 395 tests Python au total (343 précédents + 52 nouveaux, voir recette). Aucun compte courtier, aucun achat, aucun abonnement payé. Aucune opération prospective sur marché réel, même fictive, n'est lancée : il s'agit d'une observation avant qualification. L'exécution automatisée future et le passage réel restent soumis à des validations séparées.

Le budget initial d'abonnements techniques de 0 EUR/mois et les paramètres voulus (1 000 EUR + 250 EUR/mois par compte virtuel, trois profils actifs plus référence passive) sont conservés. Les portefeuilles fictifs V0.5 restent distincts des comptes de marché, non initialisés. Il n'y a pas de nouvelles performances de stratégie ou de recommandations d'investissement à afficher.

## 2. Sources étudiées (vérification documentaire le 22/12/2026)
| Source | Offre/documentation officielle | Choix technique / limites |
|---|---|---|
| BCE | Publications quotidiennes officielles, réutilisation publique avec attribution et conditions [S1–S3] | XML de référence USD par EUR sans clé, archivage local avec capture et source. La BCE déconseille d'utiliser ces valeurs pour les transactions. |
| SEC EDGAR | API JSON publique de déclarations financières, sans clé ; User-Agent déclaré, limite officielle 10 requêtes/s [S4–S5] | Réutilisation du parseur SEC V0.3 ; pilote 4 actions, 1 requête/s maximum via transport existant, cache de 7 jours après succès pour limiter le stockage brut. Aucune normalisation complète ou certification AAOIFI. Les dates de dépôt ne prouvent pas la disponibilité effective à l'instant de publication. |
| Twelve Data Basic | 0 USD/mois ; 8 crédits/minute, 800/jour, usage interne non-display selon tarif publié. Source documentée d'historique/EOD US agrégé après minuit ET [S6–S9] | Source candidate retenue, sous réserve d'un compte gratuit, droits de données Nasdaq et confirmation non-display/stockage personnel. Un appel de time_series par action (4 maximum/jour UTC dans notre programme). Clôture quotidienne brute demandée (adjust=none). Aucune garantie de disponibilité, droit d'usage, volume complet d'une réponse spécifique ou prix d'exécution. La clé reste dans le terminal local en mémoire, en-tête Authorization uniquement. Aucun prix privé livré. |
| Alpha Vantage | Compact brut quotidien disponible avec clé gratuite ; 25 appels/jour ; ajusté quotidien premium [S10–S11] | Alternative, non utilisée dans V0.7.1. Conditions de licence individuelle à examiner, données ajustées et univers complet non acquis. Pas de deuxième source de prix automatique pour limiter la complexité. |
| Zoya | Offre gratuite : statut AAOIFI, pas de rapport complet ; sandbox API avec données aléatoires et API réelle sur abonnement [S12–S14] | Audit manuel du statut gratuit, aucune API sandbox dans une chaîne réelle ni scraping. Le fournisseur applique son interprétation indépendante du référentiel ; observation, pas certificat officiel AAOIFI. |
| ETF | Documents des gestionnaires et comités de conformité, prospectus/données V0.2–V0.6 [S15] | L'ISIN ne suffit pas pour identifier une place exécutable. Choix de la place, devise de cotation, droits de prix, panel, prêt de titres, purification et documents datés à vérifier. Les 3 ETF du catalogue ne sont pas encore acquis par le collecteur. |
| Calendrier | Calendriers de places officiels, par ex. Nasdaq rappel du 15/12/2026 [S16] | Le code ne considère pas les jours ouvrés comme des séances certifiées ; jours fériés, demi-séances, interruptions et fuseaux exigent une qualification séparée. |

Le choix technique de Twelve Data est une proposition de fournisseur de données, pas de courtier ou conseil d'investissement. Le tarif et l'usage annoncé ne garantissent pas la disponibilité effective au compte de l'utilisateur. Si les conditions applicables ne permettent pas la collecte, la source reste désactivée. Usage privé uniquement, pas de réexport des données sous licence dans Library, un site public ou un service tiers. Le logiciel n'ouvre aucun compte et ne souscrit aucun plan.

## 3. Données réelles observées dans cette phase
Le PDF BCE du 21/12/2026 indique 1 EUR = 1,0707 USD [S1]. Il ne s'agit pas d'une cotation exécutable.

Quatre dépôts SEC ont été relevés avec leurs index et leurs états financiers officiels. Les montants suivants sont en **millions de USD**, extraits des bilans consolidés (pas de ratios de conformité, pas de scores ni de signaux).

| Instrument | Forme | Période clôturée | Date de dépôt SEC | Total actifs | Cash et équivalents | Référence |
|---|---|---|---|---:|---:|---|
| XNAS:AAPL | 10-K | 26/09/2026 | 03/11/2026 | 404 548 | 36 305 | S17 |
| XNAS:AMD | 10-Q | 26/09/2026 | 04/11/2026 | 94 812 | 7 404 | S18 |
| XNAS:MSFT | 10-Q | 30/09/2026 | 28/10/2026 | 779 403 | 20 281 | S19 |
| XNAS:NVDA | 10-Q | 25/10/2026 | 09/12/2026 | 372 188 | 29 089 | S20 |

L'AMD index indique une acceptation la veille de la date de dépôt : on conserve la date de dépôt telle que publiée et n'en déduit pas d'heure de connaissance. Les quatre dépôts vérifiés ne constituent pas une affirmation de l'exhaustivité de l'historique ou de l'absence de dépôts ultérieurs.

Les 8 montants, 4 identifiants de dépôt et 1 taux de référence sont conservés dans `examples/phase7b_public_observations.json` avec leurs URLs et horodatage de consultation/capture du 22/12/2026. **Observation documentaire manuelle**, non copie authentifiée des réponses JSON/XML. Le code sait que ces données n'ont été intégrées qu'à cette date ; aucun usage rétroactif. Le endpoint SEC AAPL a été ouvert via l'outil de recherche documentaire [S21] ; le XML BCE direct n'a pas été accessible par cet outil, mais le PDF officiel daté et le lien XML de téléchargement ont bien été vérifiés. Les appels live de notre transport ne sont pas exécutés dans cet environnement à accès réseau restreint. Aucun compte ou clé utilisateur disponible ; donc aucune vraie ligne OHLCV API n'a été acquise. Les 20 performances annuelles observées V0.6 restent une série séparée.

## 4. Collecte prospective locale livrée
Le module `halal_quant/prospective.py` :
- URL et univers limités (BCE, SEC, Twelve Data ; les quatre actions XNAS seulement). HTTPS, pas de redirection ni contournement de quotas, taille des réponses plafonnée ; erreurs fournisseur non journalisées textuellement pour prévenir la fuite de clés.
- Réservation transactionnelle d'une tentative avant le réseau (source, instrument, jour UTC, URL sans clé, timestamp, hash). Une seule tentative par source/instrument/jour ; panne ou crash après réserve signale pending/interrompu, pas de retry le même jour. La SEC bénéficie d'un cache de sept jours après succès dans le cycle d'observation ; aucun usage de cette cadence pour certifier la fraîcheur de futures décisions.
- Réponse brute reçue, timestamp de capture effectif, SHA-256 du corps, résumé JSON et hash de l'enregistrement conservés en SQLite WAL. Triggers append-only, vérification des empreintes, état d'échec sans corps/texte sensible. Ce n'est pas une preuve d'authenticité indépendante ni un journal inviolable face à un acteur ayant tous les accès.
- Taux BCE de référence uniquement ; faits SEC bruts non normalisés. Pour les cours, métadonnées symbole, bourse NASDAQ, MIC XNAS ou XNGS, USD, type action et fuseau attendus, OHLCV positif/cohérent, dates de séances uniques, aucune barre du jour, exclusion avant 06:00 UTC le lendemain de la barre (le fournisseur décrit une publication consolidée après minuit ET). Ce délai est un garde-fou, pas une preuve de complétude. Les prix non ajustés bruts ne peuvent pas servir de rendement total sans splits/dividendes traités.
- Journal de statut Zoya saisi volontairement par utilisateur, horodatage local effectif, méthode AAOIFI déclarée par fournisseur, étiquette status-only et non attestée. Un status favorable ne change jamais l'autorisation. Un status défavorable ou douteux reste bloquant. Signal de fraîcheur après 7 jours = convention de surveillance technique, non règle religieuse.
- Audit sans prix privés : état des tentatives, dates, nombre de lignes, motifs de blocage par instrument et des 4 comptes prospectifs. Une évaluation archivée par cycle ; les tentatives réseau sont idempotentes, les rapports d'audit successifs peuvent être conservés.
- Le registre permanent est distinct de la base du simulateur. La vue « Collecte réelle » de V0.7.1 lit l'instantané public dans le HTML et les métadonnées du registre local via une route HTTP en lecture seule. La route ne lance pas de réseau. Le serveur ne reçoit pas de clé. Le bouton de sauvegarde V0.7 reste limité au registre de simulations ; sauvegarde prospective automatisée à faire. Pour une base ouverte, utiliser ultérieurement un backup SQLite cohérent, ne pas copier seulement le fichier principal.

### Exécution
`Lancer_COLLECTE_PROSPECTIVE.bat` : menu utilisateur Windows, pas de programmation. Mode hors ligne, cycle ponctuel autorisé, veille locale optionnelle à 07:00 UTC chaque jour si ordinateur et fenêtre restent actifs, saisie manuelle du statut Zoya. Configuration d'une veille permanente OS/hébergeur et aucune automation ChatGPT non effectuées. Clé saisie masquée et jamais enregistrée. Le contact SEC est transmis à la SEC. La collecte requiert des droits d'utilisation effectivement vérifiés. 0 abonnement ajouté.

API Python du collecteur : 3 adaptateurs, sans dépendance supplémentaire. Les tests simulent les réponses, et l'envoi réseau réel est uniquement déclenché par opt-in local. Aucune clé, données privées ou runtime DB incluse dans l'archive.

## 5. État de la gate (instantané de référence)
| Indicateur | Valeur |
|---|---:|
| Instruments recensés (actions et ETF) | 7 |
| Dépôts officiels relevés | 4 |
| Faits comptables publics relevés | 8 |
| Taux BCE documenté | 1 |
| Captures brutes API réelles de ce collecteur | 0 |
| Séances de marché qualifiées | 0 |
| Actifs remplissant toutes nos conditions de conformité et de données | 0 |
| Signaux actifs/transactions virtuelles de marché/transactions réelles | 0 |

Pour tout instrument, blocage indépendant : conformité non validée, prix exécutable non qualifié, calendrier non qualifié, couverture événements sur titres non qualifiée, purification non chiffrée, et pièces supplémentaires selon stock/ETF. Les comptes prospectifs P/E/D/B sont explicitement NOT_INITIALIZED_FOR_MARKET : pas de NAV de marché inventée. Les trois simulations V0.5 accessibles ne sont pas des backtests ou preuves de gains. Il n'y a pas de route courtier, ni de contournement par saisie d'un statut COMPLIANT, même si toutes les captures brutes de test sont réussies.

## 6. Recette et risques résiduels
- 395 tests Python réussis (52 nouveaux depuis 343), incluant tests des parseurs, sources/identités, temporel (barre du jour et délai UTC), conflit, droits, erreurs/quotas, stockage, crash et concurrence, audit, refus permanent de trade. Contrôle du protocole V0.6 par empreintes et tests antérieurs conservés.
- Test de bout en bout avec **réponses API fictives**, 9 tentatives (ECB + 4 SEC + 4 prix), résultat 0 actif éligible. Mode privé hors ligne vérifié, aucun prix privé dans rapport ni route API d'audit. Duplicata même jour refusé, nouvelle tentative jour suivant possible, échecs/crash sans corps. Les tests n'ont pas fourni de donnée de marché réelle.
- Navigation, filtres, export, état de collecte vérifiés en test de logique JavaScript DOM/canvas simulés. Recette visuelle dans vrai navigateur reste ouverte comme V0.7.
- Pas de vrai test réseau direct de bout en bout, pas d'activation de compte. Les formats du fournisseur peuvent différer ; le collecteur refuse alors la réponse. Le cache SEC peut manquer une publication récente : la future chaîne de décision devra vérifier quotidiennement submissions et dates précises. Optimisation/rotation de la base brute, sauvegarde automatique prospective, contrôle d'authenticité et des droits, indépendante des empreintes locales, restent à réaliser.
- Exécution 24h/24 n'est pas garantie par l'interface locale. Audit et appels dépendent du poste et des plans autorisés. Même si la collecte fonctionne, disponibilité, intégrité, fraîcheur, identité et conformité ne seront jamais présumées.

## 7. Arbitrage / prochaine étape
Obtenir le compte Basic gratuit **au nom de l'utilisateur**, vérifier les modalités d'usage et mettre la clé directement sur son poste via le menu. Exécuter un premier cycle réel local, contrôler son résumé, sans partager les données brutes sous licence. Vérifier également les preuves religieuses et leur date, en particulier les documents de fonds et la purification, ainsi que l'identité des lieux de cotation. Qualifier un mécanisme complet de calendrier, corporate actions, prix bruts vs séries total return, dépôt financier et recontrôle de statut. Puis seulement envisager la simulation prospective contrôlée (en virtuel), pas la phase 8 de production. Si les droits ou les preuves ne sont pas obtenus dans le budget 0 EUR, adapter le périmètre et conserver les positions virtuelles non ouvertes.

## 8. Sources primaires consultées le 22/12/2026
- [S1] Banque centrale européenne, *Euro Foreign Exchange Reference Rates*, 21/12/2026 : https://www.ecb.europa.eu/stats/exchange/eurofxref/shared/pdf/2026/12/20261221.pdf
- [S2] BCE, Page des taux de référence et téléchargements XML, consultation 22/12/2026 : https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html et https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml
- [S3] BCE, politique de réutilisation des statistiques ESCB : https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html
- [S4] SEC, EDGAR APIs, 06/06/2024 : https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- [S5] SEC, Webmaster FAQ, fair access et User-Agent : https://www.sec.gov/about/webmaster-frequently-asked-questions
- [S6] Twelve Data, tarifs individuels : https://twelvedata.com/pricing
- [S7] Twelve Data, documentation d'authentification et quotas : https://twelvedata.com/docs/introduction/libraries
- [S8] Twelve Data, US stock market data : https://support.twelvedata.com/en/articles/9935903-us-stock-market-data
- [S9] Twelve Data, conditions et usages : https://twelvedata.com/terms ; https://support.twelvedata.com/en/articles/18932660-how-you-can-use-the-data ; https://twelvedata.com/docs/statistic-functions/linearregintercept ; exemple de métadonnées https://twelvedata.com/docs/advanced/batch-requests
- [S10] Alpha Vantage, documentation des endpoints quotidiens : https://www.alphavantage.co/documentation/#daily ; https://www.alphavantage.co/documentation/#dailyadj 
- [S11] Alpha Vantage, FAQ quotas et terms : https://www.alphavantage.co/support/api-key/ ; https://www.alphavantage.co/terms_of_service/
- [S12] Zoya, offre gratuite/Pro, 12/11/2026 : https://help.zoya.finance/en/articles/8455907-what-is-included-in-a-zoya-pro-subscription
- [S13] Zoya, méthode de filtrage et interprétation, 14/04/2026 : https://help.zoya.finance/en/articles/4189798-how-does-zoya-screen-stocks-for-shariah-compliance
- [S14] Zoya, API et sandbox : https://developer.zoya.finance/docs
- [S15] BlackRock/iShares, prospectus iShares II plc : https://www.ishares.com/gls-download/literature/prospectus/ishares-ii-plc-prospectus-en.pdf ; rapport V0.6 pour les références documentaires précises.
- [S16] Nasdaq Trader, Equity Trader Alert #2026-79, 15/12/2026 : https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-79
- [S17] Apple Inc., Form 10-K déposé 03/11/2026 : https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm ; bilan https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm
- [S18] AMD Inc., Form 10-Q déposé 04/11/2026 : https://www.sec.gov/Archives/edgar/data/2488/000000248826000191/0000002488-26-000191-index.htm ; bilan https://www.sec.gov/Archives/edgar/data/2488/000000248826000191/amd-20260926.htm
- [S19] Microsoft Corp., Form 10-Q déposé 28/10/2026 : https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/0001193125-26-436133-index.html ; bilan https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
- [S20] NVIDIA Corp., Form 10-Q déposé 09/12/2026 : https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/0001045810-26-000101-index.htm ; bilan https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm
- [S21] SEC, API companyfacts Apple, ouverture via recherche documentaire : https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json

Documents du projet : cahier des charges V0.7, rapport supervision V0.7, rapport backtesting V0.6 ; `tests/test_prospective.py`, `tests/test_results_v0.7.1.txt`, `tests/check_dashboard.js`. Les tarifs et sources sont datés de la consultation, ils peuvent évoluer.
