# Chantier 15 — Observation des opérations sur titres des actions

25 décembre 2026. Collecte ponctuelle privée, sans décision de marché, sans qualification ni abonnement.

## Références et limites du compte

Documentation EODHD consultée le 25/12/2026 :

- [Centre d'aide — Plans](https://eodhd.com/help/plans) : plan gratuit limité à 20 appels par jour et un an d'historique pour cours quotidiens, divisions et distributions. Vérification du compte et de ses droits par l'utilisateur avant toute requête.
- [Search API](https://eodhd.com/financial-apis/search-api-for-stocks-etfs-mutual-funds) : recherche par ISIN, filtres `type=stock` et `exchange=US`, champs d'identité (dont `isPrimary`). Le code US du fournisseur ne certifie pas le MIC Nasdaq.
- [Corporate Actions API](https://eodhd.com/financial-apis/api-splits-dividends) : endpoints `div` et `splits`, paramètres from/to et fmt. [Coûts des appels](https://course.eodhd.com/lessons/api-what-a-call-costs) : recherche, dividendes et fractionnements à un crédit chacun. Le programme limite les requêtes à 12 ; le plafond du compte reste commun à tous les outils, y compris les options ETF.

Identités candidates, à contrôler avant les requêtes d'événements :

| Instrument interne | ISIN | Candidat EODHD |
|---|---|---|
| XNAS:AAPL | US0378331005 | AAPL.US |
| XNAS:AMD | US0079031078 | AMD.US |
| XNAS:MSFT | US5949181045 | MSFT.US |
| XNAS:NVDA | US67066G1040 | NVDA.US |

Références publiques d'identification : [Euronext, composition du 23/12/2026](https://live.euronext.com/en/popout-page/getIndexComposition/NL0015000A79-XPAR) pour Apple et Microsoft ; [Morgan Stanley, fiche du sous-jacent AMD](https://etp.morganstanley.com/fr/fr/underlying-details/amd_us_equity) et [Euronext, avis NVIDIA](https://markets2.euronext.com/en/node/14302) pour AMD et NVIDIA, consultés le 25/12/2026. L'avis Euronext identifie le titre, pas la ligne Nasdaq. Ces sources ne donnent pas une autorisation religieuse.

## Option 16 — protocole

1. Revalider en lecture seule les empreintes, relations du registre et les **dernières** tentatives Twelve Data des quatre titres. Aucun repli sur une capture plus ancienne en cas d'échec. Réutiliser la validation de la série et du calendrier à la capture, exiger au moins 253 séances utilisables par titre et un même jour de capture des quatre historiques. Ne pas exiger une collecte de prix le jour courant : l'objectif est de confronter la fenêtre déjà archivée.
2. Restreindre chaque requête à l'intersection des séances utilisables archivées et des 365 derniers jours UTC, en excluant aujourd'hui. Les séances hors intervalle sont comptées et restent non couvertes ; une fenêtre de 270 séances de bourse peut excéder un an civil. Aucune extrapolation.
3. Après confirmation explicite des droits de stockage local, du même compte gratuit, du solde disponible (12 crédits au moins) et des requêtes HTTPS, saisir la clé de manière masquée. Réserver un lot par date UTC avant tout appel. Pas de relance automatique, pas de requête à minuit UTC passé, ne pas effacer le registre pour retenter.
4. Quatre recherches d'identité au maximum. Correspondance unique sur ISIN, ticker, code de marché fournisseur US, devise USD et type Common Stock ; le résultat doit aussi déclarer la ligne primaire. Arrêt au premier échec ou doute. Aucun corps d'identité archivé.
5. Si les quatre correspondent, solliciter au maximum huit réponses d'événements sur les fenêtres restreintes (une distribution et une division par instrument). Refus des redirections, vérification TLS standard, corps borné, refus des formats inattendus et dates hors fenêtre, pas de nouvelle requête en cas d'erreur. Un événement daté hors séance reçue, mais dans la fenêtre, est archivé et marqué à revoir.
6. Conserver les réponses valides dans `runtime/stock_events_private.sqlite` : instrument, ISIN, symbole fournisseur, fenêtre demandée, empreinte du registre prix associé, instant de capture et empreinte SHA-256 du corps. Pas d'URL à clé ni de données d'identité brutes. Le registre est ignoré par Git et n'est pas incorporé à l'export ni au site public. Les réponses d'événements sont privées ; seuls les états techniques et le nombre de séances hors fenêtre sont affichés. Aucun montant ni aucune date fournisseur affichés.

L'option 16 recueille des observations, ne qualifie ni l'exhaustivité, ni la réalité des versements, ni l'absence de fractionnement, ni le traitement par Twelve Data. Une liste vide ne vaut pas preuve d'absence. La fenêtre non interrogée doit être documentée séparément. Les données devront être rapprochées des sources officielles d'émetteurs et leur méthode de traitement établie avant d'envisager la qualification ; la divergence des anciennes captures n'est pas expliquée par cette collecte en elle-même. Aucun calcul de purification, exécution ni paper trading prospectif.

Les tests du code utilisent exclusivement des données synthétiques sans API. La recette effective dépend de la réponse du service et des droits vérifiés par le propriétaire du compte.
