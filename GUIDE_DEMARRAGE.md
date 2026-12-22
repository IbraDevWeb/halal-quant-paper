# HALAL QUANT AI 0.7 — Guide de démarrage (Windows)

## Voir l'application sans installer quoi que ce soit
Ouvrir `dashboard/supervision.html` dans un navigateur récent (Chrome, Edge, Firefox, par exemple). Ce fichier fonctionne hors ligne. Il contient les scénarios archivés, des filtres, graphiques et exports. Il ne dispose pas d'une base locale et les commandes de supervision sont désactivées. Les résultats fictifs ne sont pas recalculés dans cette présentation.

Le même fichier est aussi livré séparément sous le nom HALAL_QUANT_AI_Tableau_de_bord_v0.7.html.

## Lancer le laboratoire persistant
1. Télécharger le ZIP du prototype, puis clic droit **Extraire tout**. Ne pas ouvrir le fichier .bat depuis l'archive.
2. Si Python 3 n'est pas installé sur l'ordinateur, le récupérer depuis le site officiel https://www.python.org/downloads/ (Python 3.12 est la version de recette). Aucun module Python supplémentaire n'est requis. Choisir les options d'installation usuelles qui rendent le lanceur Python disponible.
3. Double-cliquer sur `Lancer_HALAL_QUANT_AI.bat`. Le terminal doit afficher une adresse locale, habituellement **http://127.0.0.1:8765/**. Le navigateur devrait s'ouvrir automatiquement ; sinon saisir cette adresse à la main.
4. Dans **Supervision**, sélectionner un scénario et cliquer **Calculer et enregistrer**. Le calcul est exécuté par le moteur Python, comparé à la référence figée puis enregistré dans le journal ; le tableau des portefeuilles affiche ces références, qui doivent être identiques.
5. Le second lancement du même scénario réutilise l'exécution enregistrée. Le bouton de pause empêche les nouveaux calculs fictifs, sans modifier les scénarios passés. La reprise n'autorise pas de passage au réel.
6. **Auditer les données locales** recontrôle exclusivement la base documentaire fournie. Aucune source distante n'est interrogée. Le bouton de sauvegarde crée une copie SQLite vérifiée dans `runtime/backups/`.
7. Fermer le terminal avec Ctrl+C pour arrêter le serveur. Au prochain lancement dans le même dossier extrait, les informations du dossier `runtime/` sont conservées.

Le programme ne s'installe pas comme service, ne fonctionne pas lorsque le terminal/ordinateur est arrêté, ne lance pas de tâche planifiée, et ne connecte aucun courtier. N'ouvrez pas ce serveur sur Internet. Aucun numéro de carte, clé privée, identifiant bancaire ou API de courtage ne doit être donné.

### Si un problème survient
- Si Windows indique que Python n'est pas disponible, installer Python depuis la source officielle puis relancer.
- Si l'adresse 8765 est déjà occupée, fermer l'autre instance ; option technique : `python -m halal_quant.dashboard_server --port 8766`.
- Si une base locale est endommagée, ne pas la modifier manuellement. Conserver la base originale et ses éventuels fichiers WAL/SHM et faire vérifier une copie sauvegardée par l'équipe. Ne jamais copier uniquement le fichier principal d'une base ouverte.
- Une sauvegarde antérieure ne doit pas être restaurée silencieusement : conserver la trace de l'ancienne base et vérifier l'intégrité de la copie avant utilisation.
- La navigation est également prévue sur écran étroit, mais la recette visuelle complète dans un navigateur n'a pas pu être réalisée ici.

### Pour une exécution ponctuelle automatisée (option technique)
Dans le dossier extrait, la commande suivante audite les données locales puis calcule les trois scénarios figés non encore enregistrés, sans doublon. Elle s'arrête pour les nouveaux calculs si le laboratoire est en pause.
```
python -m halal_quant.dashboard_server --cycle-once
```
Le planificateur Windows n'est pas configuré. Toute future exécution prospective sur marché réel, même fictive, nécessite d'abord les preuves, droits, flux de marché et règles religieuses vérifiés.
