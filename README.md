# HALAL QUANT AI — v0.9.0 : Bot quotidien sur vrais cours (0 € réel, objectif 2029)

Lire en priorité **`GUIDE_DEMARRAGE_SIMPLE.md`** (guide sans jargon technique).

- **Windows (1 clic) :** double-cliquer sur `lancer_bot_jour.bat` → télécharge les vrais cours de clôture (Yahoo Finance / Stooq) et le vrai taux EUR/USD (BCE), met à jour les **6 portefeuilles fictifs** (`PRUDENT`, `EQUILIBRE`, `DYNAMIQUE`, `LAB_MOMENTUM`, `LAB_QUALITE_DEFENSIF`, `BENCHMARK_PASSIF`) et ouvre automatiquement **`dashboard.html`**.
- **Mac / Linux :** `./lancer_bot_jour.sh`
- **Automatique gratuit en ligne (24/7 PC éteint) :** `.github/workflows/daily_paper_bot.yml` (GitHub Actions, du lundi au vendredi à 22h30 heure de Paris).
- **Sécurité absolue :** 0 € réel engagé, aucun courtier connecté, base `live_paper_bot.sqlite` append-only (impossible de tricher sur le passé), filtre Shariah `watchlist_shariah.json` avec expiration automatique à 90 jours.

---

# HALAL QUANT AI — prototype complet v0.8.0 (Phases 1 à 8)

Plateforme logicielle déterministe, modulaire, sans dépendance externe (Python 3.12+, bibliothèque standard uniquement) couvrant l'intégralité de la feuille de route :
- **Phase 2 (`v0.2.0`) :** moteur de conformité AAOIFI & purification (`halal_quant/compliance.py`).
- **Phase 3 (`v0.3.0`) :** registre documentaire SQLite append-only & connecteurs (`halal_quant/data.py`, `providers.py`).
- **Phase 4 (`v0.4.0`) :** moteur d'analyse financière multi-horizons (`halal_quant/analysis.py`).
- **Phase 5 (`v0.5.0`) :** 4 stratégies de portefeuille indépendantes en EUR (`PRUDENT`, `EQUILIBRE`, `DYNAMIQUE`, `BENCHMARK_PASSIF`), 1 000 € + 250 €/mois, comptabilité `Decimal` exacte, `TX-01..TX-07`, frais/FX/T+2 (`halal_quant/strategy.py`).
- **Phase 6 (`v0.6.0`) :** backtesting historique multi-régimes, TWRR, XIRR, Sharpe/Sortino sans intérêt ($R_f=0$), walk-forward IS/OOS et stress coûts (`halal_quant/backtest.py`).
- **Phase 7 (`v0.7.0`) :** simulateur autonome persistant SQLite, DCA automatique, idempotence, heartbeats et kill-switch (`halal_quant/simulator.py`).
- **Phase 8 (`v0.8.0`) :** passerelle d'exécution fail-closed, interface `BrokerAdapter`, `DryRunBrokerAdapter`, `LockedLiveBrokerAdapter`, grille de préparation à 12 verrous et réconciliation auto-kill (`halal_quant/execution.py`).

> **Sécurité :** l'exécution d'ordres réels est **verrouillée par défaut** (`0/12` verrous levés, aucune clé courtier incluse). Ce logiciel ne constitue ni une certification religieuse ni un conseil financier.

## Commandes rapides (depuis le dossier décompressé)

```bash
# 1. Lancer l'intégralité de la suite de tests (234 tests)
python -m unittest discover -v

# 2. Afficher la feuille de route complète du bot
python -m halal_quant.bot_cli roadmap

# 3. Phase 5 — Simulation des 4 comptes indépendants (fixtures)
python -m halal_quant.bot_cli phase5-simulate examples/phase5_scenarios.json

# 4. Phase 6 — Backtesting historique 18 mois multi-régimes + IS/OOS + stress coûts
python -m halal_quant.bot_cli phase6-backtest examples/phase6_backtest_fixtures.json

# 5. Phase 7 — Simulation autonome persistante (SQLite + kill-switch)
python -m halal_quant.bot_cli phase7-init --db mon_bot_sim.sqlite
python -m halal_quant.bot_cli phase7-run --db mon_bot_sim.sqlite examples/phase6_backtest_fixtures.json
python -m halal_quant.bot_cli phase7-status --db mon_bot_sim.sqlite
python -m halal_quant.bot_cli phase7-kill --db mon_bot_sim.sqlite on --reason "Arret operateur"

# 6. Phase 8 — Contrôle des 12 verrous avant passage réel
python -m halal_quant.bot_cli phase8-readiness examples/phase8_checklist_template.json

# 7. Audit lecture seule de la base documentaire réelle V0.3 (confirme 0 ordre réel)
python -m halal_quant.bot_cli audit-real --db examples/phase3_pilot.sqlite --as-of 2026-12-21T15:51:52.998632+00:00
```

## Rapports de phase inclus

- `Catalogue_conformite.md` (Phase 2)
- `Rapport_infrastructure_v0.3.md` (Phase 3)
- `Rapport_analyse_v0.4.md` (Phase 4)
- `Rapport_strategies_v0.5.md` (Phase 5)
- `Rapport_backtesting_v0.6.md` (Phase 6)
- `Rapport_simulation_v0.7.md` (Phase 7)
- `Rapport_execution_reelle_v0.8.md` (Phase 8)
- `tests/test_results_v0.8.txt` et `SHA256SUMS.txt`
