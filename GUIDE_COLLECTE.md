# HALAL QUANT AI 0.7.3 — Phase 7D
## Guide d'activation de la collecte, sans programmation

**Aucun achat, vente ou connexion de courtage. Aucun abonnement payant.** L'application observe et journalise des informations ; les quatre comptes de marché ne sont pas initialisés et aucune transaction prospective n'est possible tant que les portes de qualification ne sont pas franchies.

### 1. Télécharger puis ouvrir
- Décompresser le ZIP dans un nouveau dossier. Si nécessaire, installer Python depuis https://www.python.org/downloads/ (Python 3.12 testé). Aucun module additionnel.
- Double-cliquer sur `Lancer_COLLECTE_PROSPECTIVE.bat`. Choisir **1** pour voir l'état sans réseau, **2** pour collecter une fois, **3** pour maintenir une veille quotidienne tant que la fenêtre reste ouverte, **4** pour noter manuellement un statut Zoya gratuit ou **5** pour une revue guidée des quatre actions.
- La première version HTML autonome montre l'instantané du 22/12/2026, jamais les captures futures. Pour lire le registre local après collecte, lancer également `Lancer_HALAL_QUANT_AI.bat` **dans le même dossier extrait**, aller dans « Collecte réelle » puis « Actualiser l'audit local ». Lancer le serveur ne déclenche pas de collecte Internet.

### 2. Sources publiques
- BCE : en choisissant la collecte, le programme demande une autorisation explicite puis interroge le CSV de l’API officielle du portail BCE (série EXR.D.USD.EUR.SP00.A), taux de référence USD/EUR. Aucun compte.
- SEC : optionnel. Indiquer un User-Agent comportant un identifiant de projet ou nom et une adresse e-mail de contact, exigée par les règles d'accès de la SEC. Exemple générique : `HALAL QUANT AI research votre-adresse@example.com` (remplacer localement par une adresse valide que vous contrôlez). Ce contact est utilisé dans l'en-tête HTTP, non sauvegardé par le programme, et est nécessairement communiqué à la SEC. Ne pas fournir une autre personne sans son accord.
- Les quatre actions du catalogue sont les seules ciblées. Les dépôts sont des données brutes sans validation religieuse ni normalisation comptable. Le cycle conserve les captures SEC réussies sept jours avant nouvelle tentative, à cette phase d'observation seulement.

### 3. Cours boursiers (optionnel)
- Rendez-vous sur **https://twelvedata.com/pricing** et vérifiez que le plan **Basic** est toujours gratuit et couvre vos usages : analyse personnelle/non-display, Nasdaq, stockage local, sans add-on payant.
- Créez votre propre compte gratuit si vous acceptez ces conditions. Le fournisseur documente un tableau de bord contenant la clé API personnelle. Aucun moyen de paiement n'est nécessaire selon sa page de présentation, mais vérifiez l'offre effective lors de l'inscription ; n'activez aucun paiement ou essai payant.
- Dans le programme local, choisissez d'activer Twelve Data. Confirmez les droits d'accès seulement s'ils sont établis pour votre situation. Saisissez votre clé **dans le terminal local**, lorsque le programme utilise une saisie masquée. **Ne la communiquez jamais dans ChatGPT, par e-mail ou dans un fichier de projet.** Elle n'est ni demandée dans l'interface web, ni passée sur la ligne de commande, ni sauvegardée sur disque.
- Le programme utilise un seul endpoint quotidien brut par action, au plus quatre demandes de prix par jour UTC dans son registre. Il attend au minimum le lendemain 06:00 UTC pour les barres (par prudence par rapport à la publication EOD après minuit ET). Il vérifie devise, symbole, place, type, date, cohérence OHLCV et ignore la barre du jour. Le caractère consolidé/qualifié et la couverture des événements ne sont pas déduits de ce contrôle.
- Arrêter si le fournisseur répond avec une limite, un plan insuffisant ou des conditions incompatibles. Pas de nouvelle tentative automatique le même jour. Le quota du fournisseur peut être utilisé par d'autres applications ; aucune disponibilité ni absence de coût au-delà du plan confirmé n'est promise.

### 4. Observation de conformité
- Consulter les actions dans la formule gratuite de Zoya. Selon sa propre documentation, elle affiche le statut AAOIFI mais pas le rapport complet.
- Option 4 : entrer l'identifiant affiché dans le programme, puis le statut observé exactement (COMPLIANT, DOUBTFUL, NON_COMPLIANT ou UNKNOWN). L'observation est datée à l'enregistrement. Si vous ne pouvez pas lire/vérifier le statut, choisir UNKNOWN. Il n'est pas demandé de copier une capture, un document sous licence ou des identifiants de connexion.
- Un statut COMPLIANT reste une observation manuelle non authentifiée, et non une certification AAOIFI. Les ETF restent soumis à vérification de leur propre documentation, droits, panel religieux et place de cotation ; aucun ETF n'est collecté par ticker approximatif.

### 5. Veille et arrêt
Le mode 3 lance un cycle immédiatement, puis à 07:00 UTC chaque jour (08:00 à Paris en hiver / 09:00 en été). Laisser la fenêtre et l'ordinateur actifs. Pas de service permanent ni tâche planifiée Windows installée. Les demandes sont réservées avant le réseau : en cas de panne ou interruption, elles ne sont pas réémises le même jour. Ctrl+C arrête la boucle. Une nouvelle session nécessitera de saisir éventuellement la clé et le contact SEC.

Les données sont stockées dans `runtime/prospective.sqlite` (SQLite WAL), séparément du simulateur `runtime/supervision.sqlite`. Les données de prix sous licence ne doivent pas être redistribuées, mises dans Library ou partagées dans ChatGPT. Le bouton de sauvegarde V0.7 sauvegarde **uniquement** le simulateur ; la sauvegarde automatique du registre prospectif n'est pas encore implémentée. Pour un backup local hors ligne, arrêter toutes les instances et demander une procédure de sauvegarde/contrôle de la base prospective. L'export d'audit JSON ne contient pas les valeurs OHLCV privées.

### 6. À la fin de la première collecte
Communiquer seulement l'état affiché (réussi/échoué, nombre de lignes, dates, motifs de blocage), jamais la clé ni les données brutes sous licence. Nous contrôlerons la réception effective et les conditions du fournisseur avant toute stratégie prospective, même sur argent fictif.

**Recette :** la logique et les tests automatisés sont vérifiés en laboratoire, mais la connexion directe des API depuis le poste du chef de projet et la recette visuelle complète ne sont pas effectuées.

### 7. Contrôles supplémentaires V0.7.2
- Audit hors ligne : comparaison des dates de clôture reçues au calendrier Nasdaq publié pour 2025–2027 (dont la fermeture exceptionnelle documentée du 9 janvier 2025), sans correction ou interpolation. Un calendrier concordant reste indicatif (fermetures exceptionnelles et événements sur titres non qualifiés).
- Une ancienne capture BCE en échec ne permet pas de retrouver sa cause. Les nouvelles captures distinguent des catégories sûres d’erreurs réseau/HTTP/TLS/format, sans enregistrer le corps refusé ni les secrets. Le nouvel endpoint n’autorise pas à répéter une tentative du même jour UTC.
- La revue guidée Zoya (option 5) conserve le statut observé seulement. Ne pas renseigner COMPLIANT si le statut n’a pas été vérifié.

### 8. Contrôle croisé V0.7.3
Suivre MISE_A_JOUR_0.7.3.md. L’option 6 nécessite le registre des réservations du test du 22/12/2026, puis confirme les offres gratuites et reçoit les clés dans une saisie locale masquée. Aucune réutilisation des verdicts en historique ou dans les ordres. Comparaison privée éphémère et résumé agrégé technique partageable seulement. Les dates non établies, anciennes et invalides restent séparées du statut. Ne pas utiliser l'ancien test en parallèle.

### 9. Test d'identité ETF (option 8)
Voir [CHANTIER_7_SOURCES_ETF.md](CHANTIER_7_SOURCES_ETF.md). Le test EODHD est indépendant des collectes et n'utilise que trois recherches d'identité au maximum par jour UTC, après confirmation du plan gratuit et des usages personnels. La clé reste masquée ; seuls des codes techniques sont affichés. Aucun prix historique ni ordre ; aucune réinitialisation de runtime nécessaire.

### 10. Historiques ETF (option 9)
Après 3/3 correspondances exactes à l'option 8, mettre à jour le dépôt (conserver `runtime/`), relancer le collecteur et choisir **9**. Vérifier le même compte EODHD gratuit, les droits de stockage privé et au moins trois appels restants. Confirmer puis saisir la clé localement. Le résumé indique la réussite technique et le seuil brut de 253 lignes ; aucune qualification de séances et aucun prix d'exécution. Ne pas recommencer l'option 8 inutilement. L'option 9 conserve les snapshots privés dans `runtime/etf_history_private.sqlite`, hors site et hors registre de marché ; ne partager que le résumé technique sans cours, jamais cette base. Ne pas activer de plan payant. Voir [CHANTIER_7_SOURCES_ETF.md](CHANTIER_7_SOURCES_ETF.md).

### 11. Audit hors ligne des historiques ETF (option 10)
Après l'option 9, relancer le collecteur et choisir **10** sans clé ni réseau. L'audit vérifie les derniers snapshots ETF locaux et compare les dates avec les calendriers publiés 2025–2026. Les compteurs de séances attendues, manquantes et inattendues aident à diagnostiquer les écarts ; ils ne constituent pas une qualification du marché. Aucun prix, aucun signal ni ordre. Voir [CHANTIER_8_CALENDRIERS_ETF.md](CHANTIER_8_CALENDRIERS_ETF.md). Ne partager que le résumé technique.

### 12. Événements ETF (option 11)
Après l'audit **10** concordant pour trois historiques acquis le jour UTC courant, choisir **11** avec le même compte EODHD gratuit et au moins six appels gratuits restants. Vérifier les droits de stockage local; la saisie de clé reste masquée. Si le jour UTC a changé, il faut actualiser les historiques et refaire l'audit en respectant les quotas. Six réponses au maximum, archivées dans `runtime/etf_events_private.sqlite`. Un retour vide reste à vérifier; aucune comptabilisation, qualification ou autorisation de marché. Ne communiquer que le résumé technique sans valeurs. Voir [CHANTIER_9_EVENEMENTS_ETF.md](CHANTIER_9_EVENEMENTS_ETF.md).

### 13. Rapprochement documentaire des événements ETF (option 12)
Après l'option 11, conserver `runtime/`, actualiser le dépôt puis choisir **12** : aucune clé, aucun appel réseau. Les dernières archives sont vérifiées en lecture seule et rapprochées des historiques du même jour de capture (pas nécessairement aujourd'hui), de quatre annonces iShares de 2026 et de la politique de capitalisation HSBC. Aucune conversion automatique entre devises, aucune preuve d'absence de fractionnement. Les annonces ne prouvent pas le versement ni la couverture complète. Ne communiquer que les états techniques, jamais les archives. Voir [CHANTIER_10_RAPPROCHEMENT_ETF.md](CHANTIER_10_RAPPROCHEMENT_ETF.md).

Le diagnostic détaillé de l'option 12 compte les montants exacts, les arrondis arithmétiquement compatibles (hypothèse non validée), les autres écarts et les dates manquantes ou divergentes. Aucun arrondi ne neutralise un écart ; aucune nouvelle collecte.

### 14. Contre-test ponctuel World Islamic (option 13)
En cas d'écart de montant dans l'option 12, la cotation USD ISDW à Londres du même ISIN peut être comparée aux annonces déjà documentées. Le programme conserve IUSD Xetra comme ligne suivie. Après confirmation explicite du compte EODHD gratuit, des droits et d'au moins deux appels gratuits restants, rechercher l'identité exacte puis, seulement si elle correspond, les distributions de l'intervalle des deux annonces 2026. Aucun cours historique ni réponse brute archivés ; aucun ordre. Voir [CHANTIER_11_CONTRE_TEST_WORLD.md](CHANTIER_11_CONTRE_TEST_WORLD.md). Ne communiquer que le résumé technique.

### 15. Audit des facteurs d'ajustement ETF (option 14)
Après les collectes 9 et 11 et les audits 10 et 12, actualiser le dépôt puis choisir **14**. Aucun réseau ni clé : vérifier les variations du rapport clôture ajustée / clôture brute par rapport aux événements archivés et au calendrier publié. Les distributions dont la devise ne correspond pas à celle du cours restent non comparables, sans conversion. Le seuil relatif de 1 point de base est uniquement diagnostique ; aucune valeur ni facteur privé n'est affiché, aucune série n'est reconstruite. Voir [CHANTIER_12_AJUSTEMENTS_ETF.md](CHANTIER_12_AJUSTEMENTS_ETF.md).

Le complément World Xetra de cette même option **14** teste deux hypothèses de devise à partir des annonces et des taux institutionnels de la veille et du jour de détachement. Aucun taux n'est sélectionné pour la comptabilité ; une compatibilité ne résout pas une divergence. Aucune collecte supplémentaire, aucune clé. Voir [CHANTIER_13_HYPOTHESE_FX_WORLD.md](CHANTIER_13_HYPOTHESE_FX_WORLD.md). Ne communiquer que les compteurs techniques.

### 16. Audit des historiques des actions et de leur stabilité (option 15)
Après les collectes existantes des quatre actions, choisir **15**, hors ligne, sans clé. Le programme ouvre le registre prospectif en lecture seule et compare les valeurs numériques OHLCV des séances communes aux deux dernières tentatives valides de chaque action ; une tentative plus récente en échec ne sera pas ignorée. La longueur, le calendrier, les éventuelles modifications entre captures et les volumes nuls ne sont que des diagnostics techniques. Les deux tailles de fenêtre 100/270 sont acceptées. Ne communiquer que les compteurs ; aucune valeur ni date privée. Voir [CHANTIER_14_HISTORIQUES_ACTIONS.md](CHANTIER_14_HISTORIQUES_ACTIONS.md).

Le complément de l'option **15** (25/12/2026) indique, pour les modifications détectées, les champs concernés, les classes d'amplitude (descriptives, non bloquantes ou permissives en elles-mêmes), la position éventuelle à la fin de l'ancienne capture et la synchronisation entre titres. Aucun appel supplémentaire ; dates et valeurs restent privées. Ne partager que les compteurs.

### 17. Événements sur titres des actions (option 16)
Après l'audit **15**, actualiser le dépôt puis choisir **16**. Vérifier le même compte EODHD gratuit, les droits de stockage privé et au moins 16 appels gratuits restants (toutes utilisations EODHD confondues). Confirmer et saisir la clé masquée. Quatre recherches d'identité par symbole, jusqu'à quatre appels ID Mapping distincts si seul l'ISIN manque dans une ligne par ailleurs exacte, puis huit réponses d'événements maximum si les identités sont toutes exactes. Tout conflit, résultat ambigu ou erreur reste bloquant. Le résumé affiche uniquement des codes techniques de diagnostic des identités. Seules les séances des historiques archivés dans les 365 derniers jours UTC, avant aujourd'hui, sont interrogées ; les autres restent non couvertes. Aucun nouveau cours téléchargé. Le registre privé `runtime/stock_events_private.sqlite` ne doit pas être partagé ni synchronisé sur GitHub. Une seule tentative par jour UTC, sans relance automatique. Communiquer uniquement le résumé technique. Voir [CHANTIER_15_EVENEMENTS_ACTIONS.md](CHANTIER_15_EVENEMENTS_ACTIONS.md).


### 18. Test distinct des identifiants actions (option 17)

Choisir **17** pour tester uniquement l'API ID Mapping EODHD. Confirmer le même compte gratuit, les droits d'usage personnel et au moins quatre crédits gratuits effectivement disponibles toutes utilisations confondues. Saisir la clé masquée. Quatre appels maximum (arrêt au premier échec), aucun cours ni événement ; le registre privé `runtime/stock_mapping_probe.sqlite` conserve uniquement le jour UTC de réservation, aucun corps de réponse. Communiquer uniquement le résumé technique. Le test ne modifie pas le verrou de l'option 16 et ne dispense pas de revalider tous les champs d'identité au prochain lot. Aucune qualification d'actif. Voir [CHANTIER_15_EVENEMENTS_ACTIONS.md](CHANTIER_15_EVENEMENTS_ACTIONS.md).

### 19. Rapprochement des annonces actions et des faits SEC (option 18)

Actualiser le dépôt, garder `runtime/`, relancer le collecteur et choisir **18**. Aucune clé, aucune connexion, aucun crédit consommé. Le contrôle utilise les dernières captures SEC et Twelve Data déjà présentes sur le poste, ainsi que les annonces précédemment documentées. Il compare uniquement les périodes compatibles et les dates explicitement documentées, distingue annonces, déclarations et versements, et signale les faits manquants ou divergents sans les remplacer. Ne partager que le résumé technique. Les options 16/17 gardent leurs verrous et aucun actif n'est qualifié. Voir [CHANTIER_17_ANNONCES_ET_FAITS_SEC.md](CHANTIER_17_ANNONCES_ET_FAITS_SEC.md).

Le complément de l'option **18** (25/12/2026) ajoute les trois périodes fiscales exactes des états financiers trimestriels NVIDIA et des compteurs détaillés de motifs de rejet ou d'exclusion. Les concordances entre documents publics sont séparées des concordances avec les faits SEC locaux. Aucun rapprochement approximatif et aucune date individuelle déduite. Après mise à jour, relancer **18** directement : aucun appel, aucune clé, aucune modification de `runtime/`.
