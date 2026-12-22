# HALAL QUANT AI — Diagnostic et correctif 0.7.2
Date : 22 décembre 2026, Europe/Paris. Phase 7C.

## Recette utilisateur (captures d'écran, pas accès à son PC)
- Première collecte : 8/9 requêtes réussies ; quatre réponses SEC et quatre réponses Twelve Data ; une réponse BCE en échec (cause non enregistrée).
- Audit local : AAPL, AMD, MSFT et NVDA : 99 lignes brutes chacun, dernière clôture 21/12/2026, soit 396 lignes au total (non 396 dates distinctes). Audit daté du 22/12/2026. Aucune séance qualifiée ni actif autorisé. Les trois ETF sont non sollicités. Les quatre dépôts publics affichés préexistaient à cette collecte et sont distincts des nouvelles réponses API.
- Les six verrous Apple : conformité indépendante, prix qualifié, opérations sur titres, calendrier complet, purification, revue manuelle. Les statuts observés sont UNKNOWN, pas une allégation de non-conformité.

## Décisions du correctif
1. Adopter le portail officiel BCE SDMX, même source institutionnelle, endpoint exact HTTPS autorisé : https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=csvdata. La cause initiale est inconnue. Ce changement est une solution candidate, pas une preuve de résolution réseau. Contrôle strict CSV, dimensions et date, taux mathématiquement plausible. Les anciennes URLs XML restent acceptées uniquement pour vérifier l'intégrité des enregistrements déjà datés ; pas de nouvelle requête ancienne URL. Aucun essai supplémentaire le même jour UTC. Erreurs futures catégorisées sans texte de fournisseur ni données privées.
2. Comparer les dates de barres déjà reçues, localement, au calendrier publié Nasdaq 2026–2027 (jours fériés, weekends ; clôtures anticipées conservées comme jours de séance). Détecter les séances absentes ou inattendues de la première date reçue à la dernière séance théoriquement disponible (plancher conservateur lendemain 06:00 UTC). Aucune interpolation ni reconstitution des jours précédant la première ligne reçue. Hors couverture ou calendrier discordant : diagnostic, pas autorisation. La source ne couvre pas nécessairement les fermetures exceptionnelles, donc le verrou calendrier complet est conservé. Pas de transmission des prix.
3. Revue guidée Zoya gratuite : observation datée du statut AAOIFI exact par l'utilisateur, pas d'inférence religieuse, ni de scraping, ni de connexion payante/MCP. Le statut seul ne fournit pas la preuve indépendante ni le montant de purification. L'utilisateur garde le même référentiel AAOIFI. Pas de modification des règles de qualification, des quatre stratégies ou des limites de capital.
4. Nouveau dossier recommandé ; copier runtime uniquement à l'arrêt, garder original. Registre append-only et accès aux anciennes captures maintenus ; aucune migration destructive. L'interface traduit les motifs et les diagnostics. Les données d'exemple dans le ZIP ne contiennent aucune capture privée du poste utilisateur.
5. Prochains travaux : couvrir dividendes et fractionnements à partir de sources autorisées, obtenir les preuves et règles de purification, contrôler la qualité d'exécution, rechercher des sources licites d'ETF et valider à nouveau les conditions de droits. La devise BCE est une référence, non un cours exécutable. Aucune simulation prospective de marché ni transaction réelle autorisée.

## Sources consultées le 22/12/2026
- BCE, documentation API « Data » : https://data.ecb.europa.eu/help/api/data (HTTPS, lastNObservations, format csvdata).
- BCE, série EXR.D.USD.EUR.SP00.A : https://data.ecb.europa.eu/data/datasets/EXR/EXR.D.USD.EUR.SP00.A
- BCE, euro foreign exchange reference rates, usage informatif : https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html
- Nasdaq, calendrier des séances et jours fériés 2026 et 2027 : https://www.nasdaq.com/market-activity/stock-market-holiday-schedule
- Zoya Help Center, « What is included in a Zoya Pro subscription? », 12 novembre 2026 : https://help.zoya.finance/en/articles/8455907-what-is-included-in-a-zoya-pro-subscription (gratuit : statut seul, méthodologie AAOIFI ; Pro : rapports complets).

## Limites de recette
Les réponses réseau des nouveaux tests sont synthétiques. Le nouvel endpoint CSV est documenté, mais sa réponse effective depuis Windows n'a pas été vérifiée : la tentative directe par l'outil de consultation externe n'a pas donné accès au contenu CSV. Le calendrier du poste et l'intégrité de la base réelle ne peuvent être confirmés côté concepteur sans audit local ; aucune copie de la base de l'utilisateur n'est demandée. L'interface fait l'objet de tests JS sur DOM simulé, pas d'une recette visuelle nouvelle sur Windows.

## Résultat des tests
- 412 tests Python réussis (suite complète, dont 17 nouveaux tests).
- Test JS DOM simulé : réussi.
- Migration de recette : un registre synthétique créé par le code V0.7.1, contenant neuf tentatives dont une BCE échouée, a été relu par V0.7.2 ; les quatre captures de prix restent visibles, le blocage de nouvelle requête le même jour est respecté et le nouvel endpoint réussit avec une réponse CSV synthétique le lendemain ; la base de supervision V0.7.1 reste lisible. Aucun prix d'exécution ou actif autorisé.
