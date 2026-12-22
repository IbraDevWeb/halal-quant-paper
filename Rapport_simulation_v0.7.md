# HALAL QUANT AI — Phase 7 : simulation autonome (paper-trading persistant)

**Version :** 0.7.0 (inclus dans le livrable complet 0.8.0)  
**Identifiant de politique :** `HQ-SIMULATOR-0.7.0`  
**Date :** 22 décembre 2026  
**Chef de projet :** Avishka Obeyesekara  
**État :** runtime autonome persistant SQLite livré, testé sur 18 cycles complets avec idempotence, persistance des lots T+2, journal append-only et coupe-circuit d'urgence (`kill-switch`).

## 1. Architecture opérationnelle du bot en simulation autonome

Le module `halal_quant/simulator.py` (et `simulator_cli.py`) exécute le bot de façon autonome et résiliente aux redémarrages :
- **Base SQLite persistante (`sim_state.sqlite`) :** état des 4 comptes indépendants, lots horodatés avec date de règlement `settles_on` (`TX-03` maintenu d'un redémarrage à l'autre) et tables d'audit protégées par déclencheurs `BEFORE UPDATE / BEFORE DELETE` (`sim_cycles`, `sim_ledger`, `sim_snapshots`, `sim_alerts`, `sim_blocked_orders`, `sim_heartbeats`).
- **Idempotence par cycle :** chaque cycle est identifié par `sha256(as_of, input_sha256)`. Relancer le même flux ne provoque jamais de double dépôt ni de double ordre (`IDEMPOTENT_SKIP_ALREADY_PROCESSED`).
- **Ordonnancement automatique des apports (DCA) :** crédit initial de 1 000,00 € au premier cycle, puis 250,00 € uniquement lors d'un changement de mois calendaire `YYYY-MM` (permettant une exécution quotidienne sans double versement intra-mensuel).
- **Coupe-circuit d'urgence (`kill-switch`) :** commande `kill-switch on --reason ...` bloquant immédiatement tout ordre et consignant un battement de cœur `PAUSED_KILL_SWITCH`.

## 2. Validation exécutée

L'exécution complète des 18 cycles sur `examples/phase7_pilot_sim.sqlite` (exportée dans `examples/phase7_sim_report.json`) a enregistré **18 cycles exécutés**, **216 écritures de grand livre append-only**, **7 alertes**, `0` erreur d'invariant et `0` ordre réel.
