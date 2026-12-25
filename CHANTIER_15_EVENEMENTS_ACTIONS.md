# Chantier 15 — Observation des opérations sur titres des actions

25 décembre 2026. Collecte ponctuelle privée, sans décision de marché, sans qualification ni abonnement.

## Références et limites du compte

Documentation EODHD consultée le 25/12/2026 :

- [Centre d'aide — Plans](https://eodhd.com/help/plans) : plan gratuit limité à 20 appels par jour et un an d'historique pour cours quotidiens, divisions et distributions. Vérification du compte et de ses droits par l'utilisateur avant toute requête.
- [Search API](https://eodhd.com/financial-apis/search-api-for-stocks-etfs-mutual-funds) : recherche par symbole ou ISIN, filtres `type=stock` et `exchange=US`, champs d'identité (dont `isPrimary`). Le code US du fournisseur ne certifie pas le MIC Nasdaq.
- [ID Mapping API](https://eodhd.com/financial-apis/id-mapping-api-cusip-isin-figi-lei-cik-%E2%86%94-symbol) : incluse dans le plan Free selon la documentation, un crédit par appel. Filtre `filter[symbol]`, pagination `page[limit]` et `page[offset]`. La recette effective du compte reste à confirmer.
- [Corporate Actions API](https://eodhd.com/financial-apis/api-splits-dividends) : endpoints `div` et `splits`, paramètres from/to et fmt. [Coûts des appels](https://course.eodhd.com/lessons/api-what-a-call-costs) : recherche, dividendes et fractionnements à un crédit chacun. Le programme limite désormais les requêtes à 16 (dont au maximum quatre requêtes ID Mapping) ; le plafond du compte reste commun à tous les outils, y compris les options ETF.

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
3. Après confirmation explicite des droits de stockage local, du même compte gratuit, du solde disponible (16 crédits au moins) et des requêtes HTTPS, saisir la clé de manière masquée. Réserver un lot par date UTC avant tout appel. Pas de relance automatique, pas de requête à minuit UTC passé, ne pas effacer le registre pour retenter.
4. Quatre recherches d'identité par symbole, chacune avec possibilité d'un appel **ID Mapping** distinct si le seul champ non renseigné est l'ISIN. La ligne Search doit être unique, exacte sur le ticker, le code de marché fournisseur US, la devise USD et le type Common Stock, et déclarer la ligne primaire (booléen vrai). L'ISIN doit correspondre exactement dans Search ou, s'il manque exclusivement, dans ID Mapping sur le même symbole fournisseur exact. L'API Mapping doit renvoyer une seule ligne complète (pas de pagination restante), sans conflit CUSIP ou CIK si ceux-ci sont renseignés. Une contradiction, un autre champ manquant, une recherche vide, un format non reconnu, un résultat ambigu, un refus d'accès ou une erreur bloque la collecte. Arrêt au premier échec restant. Aucun corps d'identité archivé.
5. Si les quatre correspondent, solliciter au maximum huit réponses d'événements sur les fenêtres restreintes (une distribution et une division par instrument). Refus des redirections, vérification TLS standard, corps borné, refus des formats inattendus et dates hors fenêtre, pas de nouvelle requête en cas d'erreur. Un événement daté hors séance reçue, mais dans la fenêtre, est archivé et marqué à revoir.
6. Conserver les réponses valides dans `runtime/stock_events_private.sqlite` : instrument, ISIN, symbole fournisseur, fenêtre demandée, empreinte du registre prix associé, instant de capture et empreinte SHA-256 du corps. Pas d'URL à clé ni de données d'identité brutes. Le registre est ignoré par Git et n'est pas incorporé à l'export ni au site public. Les réponses d'événements sont privées ; seuls les états techniques et le nombre de séances hors fenêtre sont affichés. Aucun montant ni aucune date fournisseur affichés.

L'option 16 recueille des observations, ne qualifie ni l'exhaustivité, ni la réalité des versements, ni l'absence de fractionnement, ni le traitement par Twelve Data. Une liste vide ne vaut pas preuve d'absence. La fenêtre non interrogée doit être documentée séparément. Les données devront être rapprochées des sources officielles d'émetteurs et leur méthode de traitement établie avant d'envisager la qualification ; la divergence des anciennes captures n'est pas expliquée par cette collecte en elle-même. Aucun calcul de purification, exécution ni paper trading prospectif.

Les tests du code utilisent exclusivement des données synthétiques sans API. La recette effective dépend de la réponse du service et des droits vérifiés par le propriétaire du compte.

## Historique — diagnostic Search et ancien contre-test (25/12/2026)

**Protocole antérieur, remplacé par le contrôle ID Mapping ci-dessus.**

Le [manuel Search API](https://eodhd.com/financial-apis/search-api-for-stocks-etfs-mutual-funds) documente la recherche par ISIN et par symbole, y compris les filtres par classe d'actif et code de marché. Sa description indique que l'identifiant ISIN peut ne pas être renseigné. Le [cours EODHD Academy sur les identifiants](https://course.eodhd.com/lessons/nsd-search-and-identifiers) illustre la distinction entre identification du titre et ligne de cotation ; le champ de ligne primaire ne constitue pas un contrat de données. Tous deux consultés le 25/12/2026. Aucune hypothèse sur le contenu d'une réponse privée antérieure n'est faite.

- Codes techniques fixes, sans contenu fournisseur : recherche vide, cotation cible non retrouvée, ISIN US lié à un autre symbole, ligne ambiguë ou plafond de résultats atteint, champs non renseignés ou non correspondants, ligne primaire non déclarée ou format non reconnu.
- Contre-test explicitement inclus dans le plafond de 16 appels (4 recherches ISIN + jusqu'à 4 recherches par symbole + 8 événements). Même endpoint documenté, recherche par ticker fixe, mêmes filtres et mêmes champs exigés. Un champ explicitement différent ou un drapeau primaire faux ne sera jamais neutralisé par une nouvelle recherche ; aucun passage au fournisseur de prix par substitution. Aucune capture d'événement si l'identité des quatre titres n'est pas établie.
- Le diagnostic et les raisons de chaque recherche sont affichés sous forme de codes prédéfinis uniquement. Pas de corps d'identité ni de valeur retournée, de prix ou de date affichés ou enregistrés. La nouvelle logique refuse aussi plusieurs résultats pour le même symbole US et plusieurs symboles US pour le même ISIN.
- Pas de second lot le même jour UTC, même lorsque seulement la première recherche a été effectuée. Un verrou existant est détecté avant saisie de clé ; la réservation atomique reste la protection réelle. Le [centre d'aide EODHD sur les limites](https://eodhd.com/help/limits) confirme la réinitialisation journalière à minuit GMT (l'affichage du compteur est actualisé au premier appel après cette heure). Confirmer le quota disponible au nouveau jour, tous usages confondus. Aucun contournement du plafond, aucune requête supplémentaire le jour déjà réservé.

Le complément ne qualifie ni l'identité du MIC Nasdaq dans les données de prix, ni les événements ou les actifs, et n'autorise aucun marché. Deux recherches sur le même endpoint Search ne suffisent pas lorsque le champ ISIN n'est pas renseigné.

La préparation indépendante du rapprochement est documentée dans [CHANTIER_16_REFERENCES_EMETTEURS_ACTIONS.md](CHANTIER_16_REFERENCES_EMETTEURS_ACTIONS.md) : références d'émetteurs avec champs datés et limites. Aucun ajout au code de collecte, aucun rapprochement effectif avec EODHD.


## Nouveau complément — ID Mapping distinct (25/12/2026)

Le service Search peut renvoyer une ligne unique dont l'ISIN n'est pas renseigné, y compris via deux formes de recherche. Le [manuel ID Mapping EODHD](https://eodhd.com/financial-apis/id-mapping-api-cusip-isin-figi-lei-cik-%E2%86%94-symbol), consulté le 25/12/2026, documente un endpoint distinct, inclus dans Free, à un crédit la requête. Le filtre sur le symbole complet permet de contrôler le couple symbole/ISIN renvoyé dans `data` ; le programme vérifie aussi `meta.total`, `meta.limit`, `meta.offset` et `links.next`. Une réponse vide ou non exhaustive n'est pas une correspondance. Les éventuels CUSIP et CIK ne doivent pas contredire les identifiants connus. Aucun résultat de données privées n'est reproduit ici.

- **Option 17**, test ponctuel distinct : au maximum quatre requêtes ID Mapping, une par titre, arrêt au premier échec. Même compte gratuit, au moins quatre crédits effectivement disponibles toutes utilisations confondues, autorisation explicite et clé masquée. Aucun cours ni événement, aucun corps de réponse ou identifiant retourné archivé ; seul le jour UTC de tentative est inscrit dans `runtime/stock_mapping_probe.sqlite`. Aucun lot répété le même jour UTC. Seuls des codes techniques prédéfinis sont affichés.
- L'option 17 peut être effectuée indépendamment du lot d'événements uniquement avec un solde suffisant ; elle ne supprime ni ne modifie le verrou de l'option 16. Ce n'est pas une relance de l'ancienne collecte ni une autorisation de dépasser le plafond quotidien partagé.
- **Option 16** : quatre recherches par symbole, jusqu'à quatre appels Mapping distincts si seul l'ISIN manque, puis huit événements au maximum. Chaque preuve est réévaluée dans le lot ; les résultats de l'option 17 ne sont pas réutilisés comme autorisation implicite. Aucune tolérance ni substitution d'identifiant. Les deux endpoints appartenant au même fournisseur, cette correspondance ne vaut pas contre-vérification indépendante ; la ligne Nasdaq MIC, les données de prix, l'exhaustivité des événements et la conformité restent non qualifiées.

Les nouveaux parcours sont testés hors ligne sur des fixtures synthétiques. Le résultat réel sur le compte de l'utilisateur n'est pas établi avant le test local.
