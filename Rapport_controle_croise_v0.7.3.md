# HALAL QUANT AI — Contrôle croisé Évaluation, V0.7.3
22 décembre 2026, Europe/Paris. Phase 7D.

## Recette réelle communiquée par le chef de projet (capture du terminal)
- Akinda Basic : 4/4 réponses reconnues, AAPL AMD MSFT NVDA ; 0/4 dates de screening lisibles avec le parseur initial. La cause exacte (champ absent, format non reconnu ou date invalide) n'a pas été conservée.
- Halal Terminal API Free : 4/4 réponses reconnues, 4/4 dates de screening lisibles, 4/4 blocs AAOIFI détaillés et 4/4 champs de purification numériques détectés. Ce ne sont ni des validations de fraîcheur ni des montants de purification validés.
- Comparaison indicative entre les deux seules API : 4/4 comparables, 0 divergence (100 % d'accord sur l'échantillon de quatre à l'instant de test). On ignore la direction des verdicts individuels, volontairement non communiqués. Aucun accord avec Zoya n'a encore été mesuré. Les résultats privés et clés ne figurent pas dans l'archive.
- Registre de réservation du test : il doit contenir les deux lots et les huit réservations de ce jour. La capture montre que toutes les requêtes ont été tentées. Aucune copie de ce registre du poste n'est demandée dans ChatGPT.
- Zoya, auparavant : quatre statuts manuels archivés (trois déclarés conformes et un douteux) ; aucun certificat indépendant.
- Réception SEC et Twelve Data, calendrier et verrous : comme V0.7.2. BCE ancien échec encore à retester, ETF sans collecte.

## Nouveau travail
- Option 6 du collecteur : requête à Akinda et Halal Terminal (une seule session locale, confirmation explicite, quatre titres au maximum par source), comparaison éphémère avec le dernier statut Zoya local datant de moins de sept jours. Signalement distinct : divergence, trois sources concordantes, données insuffisantes. Ni vote majoritaire ni autorisation de marché.
- Les API gardent des méthodologies déclarées différentes : notamment moyenne de capitalisation sur 12 trimestres chez Akinda, spot par défaut chez Halal Terminal ; accord ne vaut pas certification. Aucun réajustement des règles AAOIFI propres à notre projet.
- Contrôle de dates : absence, invalidité, futur, date lisible récente ou ancienne (>7 jours). Une date de mise à jour distincte n'est pas assimilée à une date de screening. Un statut récent ne suffit pas à prouver l'actualité des données sous-jacentes.
- Contrôle de la cohérence interne des champs AAOIFI explicites de Halal Terminal, pas de repli sur le verdict global. Le champ de purification numérique ne constitue pas un montant ni une validation d'unité.
- Affichage volontairement en console (détail privé sur demande, résumé agrégé technique ensuite), aucune exportation ni historisation des verdicts ou rapports sous licence. Ne pas communiquer les valeurs individuelles. Les statuts Akinda et HT ne modifient pas les tables de qualification. Zéro transaction, zéro autorisation.
- Quota : import obligatoire du registre local du pilote initial. Date minimale du nouveau lot 23/12 UTC, un lot réservé par source et jour avant réseau, aucune redirection, ni retry, ni endpoint payant. Le premier lot du 22 ne peut pas être répété. L'utilisateur doit cesser d'utiliser l'ancien test pour éviter la duplication dans deux dossiers.
- Tableau de bord : affiche la version 0.7.3, vérifie que l'API d'audit local porte cette même version et affiche une erreur de compatibilité sinon. Le serveur ne reçoit pas les clés ni les verdicts des deux nouveaux fournisseurs.
- Droits : Akinda prévoit une licence personnelle pour scripts non commerciaux et l'obligation de supprimer les copies en cache à la fin de la souscription ; application exacte au plan Free à confirmer avant archivage durable. Halal Terminal présente un service éducatif sans garantie de précision ; droits de stockage continu non établis. Donc aucune veille durable, pas de cache ni de responsabilité religieuse attribuée.

## Sources (documentation officielle, consultée le 22/12/2026)
- https://b2b.akinda.io/pricing?mode=personal (Basic gratuit, 10 requêtes/jour, statut seul)
- https://b2b.akinda.io/terms-and-conditions (licence et restrictions)
- https://b2b.akinda.io/developer/docs/status/compliance (champs documentés)
- https://b2b.akinda.io/shariah-screening-methodology/aaoifi (convention propre au fournisseur)
- https://api.halalterminal.com/docs (cache et quota)
- https://api.halalterminal.com/openapi.json (AAOIFI explicite, disposition, bases et données de purification)
- https://www.halalterminal.com/terms (service éducatif, limitations)
- https://www.halalterminal.com/methodology (méthodologie déclarée, pas de fatwa)

## Tests et prochaines étapes
- 457 tests Python réussis, dont 45 ajoutés à V0.7.2 : 29 tests du module de test (rejoués dans le package) et 16 de réconciliation / migration.
- JavaScript : test de navigation sur DOM simulé réussi, pas de recette visuelle nouvelle sur Windows.
- Recette de compatibilité avec deux bases effectivement créées par V0.7.2 en laboratoire et registre du probe 0.1 synthétique : 9 tentatives, 4 revues Zoya, aucune réémission du 22, divergence de trois sources détectée, aucun actif autorisé. Les captures réelles de l'utilisateur restent exclusivement sur son PC ; leur copie doit être vérifiée par l'audit local.
- Le nouveau chemin option 6 n'est pas encore testé sur le poste réel. Le pilote indépendant a réussi. Le chef de projet peut installer aujourd'hui, retester demain UTC sans doublon. Vérifier également BCE.
- Travaux futurs : confirmer licence personnelle et durée, obtenir des preuves indépendantes et données de purification validées, qualifer calendrier complet / corporate actions / prix d'exécution, ETF et sources de prix compatibles. Aucune simulation prospective de marché autorisée à ce stade.

## 23 décembre 2026 — diagnostic additionnel Akinda

Les quatre dates de screening ont été classées invalides par le parseur initial. La [référence officielle Akinda](https://b2b.akinda.io/developer/docs/status/compliance) documente `last_scanned` et `last_updated` comme chaînes de date, mais ne précise pas ici une syntaxe ni le fuseau des timestamps sans offset. Un nouveau diagnostic imprime uniquement des compteurs de formes (date ISO, horodatage avec/sans fuseau, texte autre, valeur numérique, etc.), jamais de valeurs fournisseur. Il sépare les deux champs. Le parseur de fraîcheur n'est pas assoupli sans preuve ; aucune conversion de date ambiguë ni substitution par l'heure de réception. Aucun appel supplémentaire : attendre le prochain lot autorisé. Le statut reste indicatif et bloqué.
