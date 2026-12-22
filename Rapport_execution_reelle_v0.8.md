# HALAL QUANT AI — Phase 8 : investissement réel automatisé (architecture verrouillée fail-closed)

**Version :** 0.8.0  
**Identifiant de politique :** `HQ-EXECUTION-0.8.0`  
**Date :** 22 décembre 2026  
**Chef de projet :** Avishka Obeyesekara  
**État :** passerelle d'exécution sécurisée, adaptateur courtier abstrait, simulateur `DryRunBrokerAdapter`, moteur de réconciliation et grille de préparation à 12 verrous livrés ; **exécution réelle strictement verrouillée (`ready_for_live = false`, `0/12` verrous levés)**.

## 1. Philosophie de sécurité : « prêt côté logiciel, verrouillé côté argent réel »

Le livrable 0.8.0 fournit l'ensemble de l'infrastructure logicielle nécessaire pour connecter un futur courtier comptant conforme, **sans inclure de clé API, d'identifiant courtier ni d'émetteur d'ordres HTTP réels**. Tant que les 12 verrous de la grille `ReadinessGate` ne sont pas explicitement certifiés par l'opérateur et qu'un adaptateur courtier audité n'est pas branché, toute tentative d'ordre réel échoue de manière fermée (`LockedLiveBrokerAdapter`).

## 2. Les 12 verrous obligatoires (`evaluate_readiness`)

| Verrou | Exigence contrôlée | État par défaut |
|---|---|---|
| `G01_SHARIAH_EXPERT_SIGNOFF` | Revue et validation religieuse indépendante du référentiel et des règles | Fermé |
| `G02_REAL_DATA_LICENSED_PIT` | Flux réels point-in-time qualifiés (cours TRI, corporate actions, FX, bilans) | Fermé |
| `G03_ETF_SCREENING_RESOLVED` | Résolution complète de la grille `ETF-01` à `ETF-10` | Fermé |
| `G04_TX01_BROKER_CASH_ONLY` | Attestation courtier : compte comptant sans marge ni découvert | Fermé |
| `G05_TX02_BROKER_NO_SHORT` | Blocage technique de la vente à découvert chez le courtier | Fermé |
| `G06_TX03_SETTLEMENT_CONFIRMED` | Convention de règlement/possession (`TX-03`) validée avec courtier & expert | Fermé |
| `G07_TX04_NO_LENDING_DERIVATIVES` | Désactivation contractuelle du prêt de titres et des dérivés | Fermé |
| `G08_TX07_ZERO_CASH_INTEREST` | Absence de rémunération à intérêt du solde espèces | Fermé |
| `G09_PHASE6_REAL_OOS_BACKTEST` | Validation backtesting hors échantillon sur données réelles qualifiées | Fermé |
| `G10_PHASE7_PAPER_BURNIN` | Minimum 6 cycles autonomes en paper-trading sans erreur d'invariant | Fermé |
| `G11_KILL_SWITCH_INACTIVE` | Coupe-circuit d'urgence vérifié et désarmé volontairement | Fermé |
| `G12_LIVE_BROKER_PLUGIN_CERTIFIED` | Plugin courtier réel audité et explicitement activé par l'opérateur | Fermé |

## 3. Contrôles pré-trade et réconciliation (`ExecutionGateway`)

1. **Idempotence stricte (`client_order_id` unique)** dans la table SQLite append-only `exec_audit` chaînée par SHA-256.
2. **Contrôle du coupe-circuit (`kill-switch`)** avant chaque ordre.
3. **Recontrôle Shariah frais obligatoire :** un achat est rejeté si `compliance_checked_at != as_of` ou si le statut n'est pas éligible.
4. **Vérification du contrat courtier (`BrokerAccountState.assert_shariah_contract`) :** blocage immédiat si `margin_enabled`, `short_selling_enabled`, `securities_lending_enabled` ou `cash_interest_rate != 0`.
5. **Plafonds de risque durs (`RiskLimits`) :** plafond par ordre (`500 €`), plafond notionnel journalier (`1 000 €`), nombre maximal d'ordres/jour (`5`). Les sorties obligatoires de conformité (`SELL_COMPLIANCE_EXIT`) restent prioritaires.
6. **Réconciliation interne / courtier (`reconcile`) :** tout écart de cash supérieur à `0,01 €` ou tout écart de quantité d'actions déclenche automatiquement le **kill-switch** (`AUTO_KILL_RECONCILIATION_MISMATCH`).

## 4. Recette logicielle globale v0.8.0

`python -m unittest discover -v` : **234 tests automatisés réussis, 0 échec** (191 tests conservés des phases 2 à 4 + 43 nouveaux tests couvrant les phases 5, 6, 7 et 8).

Ce livrable ne constitue ni un conseil en investissement, ni une certification religieuse (fatwa), ni une autorisation de négociation en argent réel.
