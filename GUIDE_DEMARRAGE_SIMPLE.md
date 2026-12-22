# Guide simple — Faire tourner HALAL QUANT AI sur les vrais cours (2026 → 2029)

Ce bot récupère **les vrais prix de clôture de la bourse** (Yahoo Finance / Stooq) et **le vrai taux EUR/USD** (Banque Centrale Européenne), puis fait tourner **6 portefeuilles fictifs en parallèle** (1 000 € fictifs au départ + 250 € fictifs/mois) pour vous permettre de mesurer sa vraie fiabilité face à l'inconnu avant 2029.

**Sécurité :** 0 € réel engagé, aucun courtier connecté, aucune carte bancaire, 0 €/mois de coût logiciel.

---

## Option 1 — Sur votre ordinateur (le plus simple, 3 étapes)

1. **Installez Python 3.12+** (une seule fois, gratuit sur [python.org](https://www.python.org/downloads/) — sur Windows, cochez bien *« Add Python to PATH »*).
2. **Décompressez** le dossier `HALAL_QUANT_AI_LivePaper_v0.9.zip` sur votre ordinateur (par exemple dans `Documents/HalalQuantBot`).
3. **Chaque soir (ou chaque semaine)** :
   - Sur **Windows** : double-cliquez sur **`lancer_bot_jour.bat`**.
   - Sur **Mac / Linux** : lancez **`./lancer_bot_jour.sh`**.

Le bot télécharge les vrais cours du jour, passe ses ordres fictifs, enregistre tout dans `live_paper_bot.sqlite` (impossible de tricher sur le passé) et **ouvre automatiquement `dashboard.html`** dans votre navigateur.

---

## Option 2 — En 100 % automatique gratuit en ligne (même PC éteint)

Le fichier `.github/workflows/daily_paper_bot.yml` est déjà prêt dans l'archive :
1. Créez un compte gratuit sur [github.com](https://github.com) et créez un dépôt privé (ex. `halal-quant-paper`).
2. Glissez-déposez le contenu décompressé du dossier dans votre dépôt GitHub.
3. Dans l'onglet **Actions** du dépôt, activez le workflow **`HALAL QUANT AI — Simulation quotidienne sur vrais cours`**.
4. Chaque soir du lundi au vendredi (22h30 heure de Paris), GitHub exécute automatiquement le bot sur les vrais cours et met à jour `dashboard.html` et `live_paper_bot.sqlite`.
5. Vous pouvez même activer **Settings → Pages** (si dépôt public) ou simplement télécharger `dashboard.html` quand vous voulez vérifier les résultats.

---

## Comment mettre à jour les statuts Halal (tous les 3 mois)

Le bot lit le fichier **`watchlist_shariah.json`**. Par sécurité :
- `STOCK:MSFT` est bloqué par défaut (`DOUBTFUL`) pour montrer le filtre en action.
- Si une vérification a plus de **90 jours**, le bot arrête automatiquement d'acheter ce titre et affiche une alerte dans votre tableau de bord jusqu'à ce que vous vérifiiez son statut sur **Zoya** ou **Musaffa** et mettiez à jour la date `verified_on` dans `watchlist_shariah.json`.
- Si une entreprise détenue devient non conforme, changez son statut en `"BLOCKED"` : dès le cycle suivant, le bot la vend automatiquement (en respectant le délai de règlement `T+2`).

## Arrêt d'urgence (Kill-Switch)

Pour mettre le bot en pause immédiatement :
```bash
python -m halal_quant.live_paper_cli kill-switch on --reason "Pause utilisateur"
```
Pour le relancer :
```bash
python -m halal_quant.live_paper_cli kill-switch off
```
