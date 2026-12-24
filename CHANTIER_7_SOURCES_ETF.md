# Chantier — Sources ETF gratuites (24 décembre 2026)

Aucun accès réseau authentifié effectué au cours de cette revue, aucun changement de plan, aucun prix ou résultat fournisseur publié. Cette étude ne modifie pas la porte de marché.

## Couverture de Twelve Data
Le plan Basic couvre le pilote US mais le fournisseur indique Grow comme niveau individuel minimal habituel pour les cotations Xetra, London Stock Exchange et Euronext Paris, hors symboles de démonstration. Ne pas essayer des tickers arbitraires ni activer un plan payant.

Sources officielles consultées le 24/12/2026 : [Allemagne](https://twelvedata.com/exchanges?country=Germany), [Royaume-Uni](https://twelvedata.com/exchanges?country=United+Kingdom&level=), [France](https://twelvedata.com/exchanges?country=France&level=).

## Candidat EODHD Free Starter
- [Plans](https://eodhd.com/help/plans) et [historique EOD](https://eodhd.com/lp/historical-eod-api) : 20 appels/jour, profondeur d'un an, données quotidiennes, fractionnements et dividendes. Cela ne garantit pas 253 séances pour un ETF ni sa couverture exacte.
- [Recherche](https://eodhd.com/financial-apis/search-api-for-stocks-etfs-mutual-funds) : recherche par ISIN, incluse dans l'offre Free selon la documentation, 1 appel par recherche. Clé gratuite personnelle nécessaire ; pas de démo sur cet endpoint.
- [Codes de place](https://eodhd.com/financial-apis/api-for-historical-data-and-volumes) : les suffixes fournisseur XETRA, LSE et PA ne sont pas des MIC ISO.
- [Utilisation personnelle](https://eodhd.com/help/personal-use), [stockage](https://eodhd.com/help/storage) et [commercial](https://eodhd.com/help/commercial) : le fournisseur décrit la recherche, la simulation privée et la conservation locale comme des usages individuels non professionnels. Pas de publication des données ou résultats ; lire les conditions et vérifier l'offre du compte avant de lancer un test. Aucun cloud ni redistribution n'est présumé permis.
- [Méthode](https://eodhd.com/help/methodology) : le fournisseur distingue OHLC bruts, clôture ajustée des splits et dividendes, volume ajusté des splits. Le caractère point-in-time et la provenance exacte doivent être évalués, notamment parce que le fournisseur avertit que ses données peuvent être indicatives et non adaptées à l'exécution. L'API EOD ne doit pas servir directement de prix d'exécution qualifié. Les calendriers et jours de fermeture restent à vérifier auprès des places.

Alpha Vantage documente une fenêtre compacte de 100 points pour les séries journalières et une offre ajustée premium ([documentation](https://www.alphavantage.co/documentation/)) ; pas de solution garantie pour notre seuil de 253 séances ni pour les trois lignes. Les VL émetteur ne sont pas substituables à des prix de marché de la ligne cotée.

## Test local d'identité à faire
Candidats **non confirmés par EODHD** (source : inventaire émetteurs et suffixes documentés) :
| ISIN | Ticker proposé | Code EODHD proposé | Devise |
|---|---|---|---|
| IE00B27YCN58 | IUSD | XETRA | EUR |
| IE00B296QM64 | ISDU | LSE | USD |
| IE000X9FTI22 | HIWS | PA | EUR |

Option 8 de la collecte locale : après confirmation explicite du compte Free Starter, des droits personnels et de trois appels gratuits, saisie masquée de la clé. Trois recherches maximum, réservation d'un lot/jour UTC dans runtime/etf_identity_probe.sqlite. Arrêt au premier échec réseau ou format ; aucune relance automatique. Le fournisseur documente un jeton en paramètre d'URL HTTPS : validation TLS normale, redirections bloquées, aucune URL ni erreur brute affichée ou conservée. Le corps de recherche peut contenir un dernier cours ; il est ignoré et non archivé. Aucune valeur ni réponse fournisseur ne quitte le poste. Seuls codes techniques de correspondance sont affichés, aucune autorisation.

Une correspondance exacte exige simultanément ISIN, ticker, place, devise et type ETF, sans doublon. En cas d'échec, ne pas sélectionner automatiquement une autre ligne. Aucun endpoint historique appelé dans ce test. Il faudra ensuite qualifier la profondeur réelle, la fraîcheur, les droits, la couverture des événements et les conventions de prix ; si l'historique est trop court, ne prolonger qu'avec des observations autorisées, sans remplissage artificiel. La collecte existante Nasdaq, le registre prospectif et le simulateur ne sont pas modifiés.

## Test historique local (option 9)

Une fois l'option 8 terminée avec 3/3 correspondances exactes, l'option 9 permet une observation brute via le même compte personnel, après vérification des droits et de trois appels encore disponibles. L'API [EOD](https://eodhd.com/financial-apis/api-for-historical-data-and-volumes) documente un coût d'un appel par symbole et une profondeur gratuite limitée à un an. Requête HTTPS fixe par symbole approuvé, sans redirections, 365 jours calendaires jusqu'à hier UTC (exclusion du jour courant). Aucun achat, signal ni tâche automatique. Une réservation séparée limite à trois appels historiques maximum par jour UTC ; quota partagé avec les recherches et les éventuelles autres applications. Pas de relance automatique.

Le programme vérifie le format exact OHLCV + clôture ajustée, les dates croissantes uniques dans la fenêtre et la cohérence numérique. Aucune séance manquante n'est interpolée. Seuls les corps structurés non vides et valides sont archivés dans `runtime/etf_history_private.sqlite` avec symbole demandé, devise de l'identité, fenêtre, horodatage et empreinte SHA-256 ; la réponse historique ne contient pas elle-même une identité indépendante. Les clés et réponses refusées ne sont pas conservées. Aucune valeur n'est exportée ou ajoutée au site public. Les snapshots sont séparés par date UTC : ne pas concaténer les clôtures ajustées de millésimes différents (elles peuvent être recalculées à chaque événement). Le décompte de 253 lignes est seulement un seuil de longueur, pas une preuve de couverture des séances. Un historique peut être court et néanmoins conservé pour étude.

Ce test ne qualifie ni la fraîcheur, ni les calendriers européens, ni les opérations sur titres, ni le caractère exécutable des cours, ni la conformité islamique. Les calendriers, splits, distributions et conditions de purification restent à examiner séparément. Ne pas utiliser les données privées sur GitHub, dans ChatGPT ou dans un dashboard partagé. Aucun changement de la porte du marché. Le compte et les accès effectifs restent à vérifier sur le poste du chef de projet.
