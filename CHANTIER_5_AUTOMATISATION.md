# Chantier 5 — automatisation des analyses
22 décembre 2026.

- Recalcul des trois scénarios et quatre profils synthétiques programmé les jours ouvrés de la semaine à 02:17 UTC (03:17 en France métropolitaine l'hiver, 04:17 l'été). Ce choix évite le changement de date UTC et est indépendant de la revue locale de conformité de 01:00 Paris.
- [GitHub — déclencheurs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) : les tâches planifiées peuvent être retardées et sont désactivées après 60 jours d'inactivité d'un dépôt public. L'heure est donc une cible et non un SLA. Pas de service permanent.
- Option 7 du collecteur : liste des étapes restantes à partir de l'audit local, sans requête réseau ni décision d'achat. Aucun statut individuel de fournisseur dans cette liste.
- Les exécutions automatisées recalculent des fixtures inchangées ; elles ne mesurent ni performance réelle, ni alpha, ni rentabilité future. Pas de signal de marché. Pas de programmation de collecte auprès des fournisseurs, pas de clés sur GitHub, pas de stockage distant de données licenciées.
