# HALAL QUANT AI — suite du projet (22 décembre 2026)

## État constaté

- V0.7.3 : code centralisé sur GitHub ; GitHub Pages activé. La page affiche des scénarios synthétiques et un inventaire non qualifié, pas la performance de marché.
- Trois stratégies indépendantes (prudent, équilibré, dynamique) et une référence passive : 1 000 € + 250 €/mois par scénario, uniquement virtuel.
- SEC et Twelve Data : quatre instruments collectés sur le poste, cours bruts non qualifiés. BCE : échec à diagnostiquer. Akinda et Halal Terminal : réponses reconnues sur les quatre instruments, accord indicatif ; la comparaison à Zoya intégrée reste à éprouver.
- Aucun portefeuille de paper trading prospectif autorisé, aucun accès courtier.

## Étape 7.4 — qualification et automatisation prudente (priorité)

| Chantier | Critère d'acceptation | Statut |
|---|---|---|
| CI du dépôt | Reproduction byte-for-byte du site public et tests hors ligne à chaque modification de main | En attente de la première exécution GitHub |
| Contrôle croisé Shariah | Test local de l'option 6 après le changement de jour UTC, résumé agrégé sans secret ; fraîcheur et unité de purification restent à établir | En attente |
| BCE | Réponse officielle datée, provenance, unité EUR/USD, validation du format et traitement d'échec | À poursuivre |
| ETF | Identifier place, ISIN, devise, documentation officielle et certificat/avis du comité par période ; distinguer méthodologie de l'indice, conformité du fonds et traitement des revenus | À poursuivre |
| Données de marché | Vérifier les droits d'usage et de stockage, clôtures, calendrier, ajustements, événements sur titres et change | À poursuivre |
| Architecture cloud | Choisir un environnement non public pour les données sous licence, vérifier les droits d'automatisation et d'hébergement, limites gratuites, persistance, journal, gestion des secrets et arrêt en cas d'erreur | À étudier |

## Séparation des modes

Le site public sert au suivi synthétique, à la documentation et aux métadonnées autorisées. Le moteur d'observation local est seul à lire les clés personnelles, les captures et les statuts privés. La CI n'utilise aucun secret fournisseur, n'effectue aucune collecte externe de données financières, n'est pas planifiée en permanence et n'a pas de droit d'écriture dans le dépôt. Elle est distincte du futur moteur de marché.

Une migration éventuelle vers le cloud ne peut être activée qu'après vérification des conditions d'utilisation des sources. Un dépôt public et ses logs ne sont pas un stockage adapté aux données sous licence ou aux comptes personnels.

## Étape 7.5 — laboratoire prospectif (conditionnelle)

Sur sessions qualifiées uniquement : signaux à partir des informations connues à l'instant de décision, exécution virtuelle au plus tôt à une séance ultérieure avec coûts et change, comparaison au passif sur le même calendrier, journal append-only, gestion des données manquantes, alertes et arrêt. Critères et protocole figés avant observation ; aucun rendement cible garanti. Un actif de conformité douteuse, expirée ou insuffisante reste bloqué. Aucun abonnement ni ordre réel sans nouvel arbitrage explicite.

## Étape 8 — exécution financière (non engagée)

Seulement après validation indépendante des règles de conformité, résultats prospectifs suffisamment documentés, plan de risque explicite et choix d'un intermédiaire compatible. Aucun développement d'ordre réel dans cette étape de collecte.
