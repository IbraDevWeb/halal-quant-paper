# HALAL QUANT AI — Phase 6 : backtesting historique

**Version :** 0.6.0 (inclus dans le livrable complet 0.8.0)  
**Identifiant de politique :** `HQ-BACKTEST-0.6.0`  
**Date :** 22 décembre 2026  
**Chef de projet :** Avishka Obeyesekara  
**État :** moteur de backtesting historique déterministe livré sur jeu synthétique multi-régimes (18 mois) ; backtesting réel bloqué tant que l'historique point-in-time sans biais de survivance n'est pas qualifié.

## 1. Méthodologie quantitative sans taux d'intérêt

- **Rendements pondérés par le temps (TWRR) :** $r_t = E_t / (E_{t-1} + C_t) - 1$, chaînés sur la courbe nette après purification ; sur tout sous-intervalle (IS/OOS ou régime), $E_{t-1}$ reprend exactement la valeur de clôture de la période précédente.
- **Rendement pondéré par les flux (MWRR / XIRR) :** taux actuariel annuel exact par dichotomie sur l'échéancier EUR des apports (1 000 € + 250 €/mois).
- **Ratios de risque compatibles finance islamique :** Sharpe et Sortino calculés avec $R_f = 0\%$ (aucun taux sans risque obligataire ou monétaire à intérêt), Calmar, drawdown maximal TWRR, durée sous l'eau, turnover, coût explicite total, tracking error et ratio d'information face au benchmark passif.
- **Contrôles anti-biais :** paramètres `HQ-ANALYSIS-0.4.0` et `HQ-STRATEGY-0.5.0` gelés (aucun sur-apprentissage), séparation chronologique In-Sample (12 mois) / Out-of-Sample (6 mois), découpage par régimes et grille de stress sur les coûts (`BASE`, `2× coûts`, `slippage 5× + T+3`).

## 2. Résultats synthétiques multi-régimes (18 mois, 5 250,00 € versés/compte)

Scénario déterministe (`examples/phase6_backtest_fixtures.json`, juillet 2025 → décembre 2026) incluant expansion, stress de marché (−15 % à −24 % selon bêta), dégradation de conformité en cours de baisse (`FICT:STOCK_TECH_MOM`), reprise hors échantillon et deux événements de purification.

| Compte | Actif net (€) | Net après purif. (€) | TWRR net (%) | XIRR net (%) | Max DD TWRR (%) | Coûts explicites (€) | Purif. (€) | Ordres / Sorties conf. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **PRUDENT** | 5 357,27 | 5 354,42 | −0,78 % | +2,53 % | 12,36 % | 43,60 | 2,85 | 33 / 1 |
| **EQUILIBRE** | 5 347,07 | 5 339,93 | −2,22 % | +2,18 % | 14,70 % | 55,32 | 7,14 | 43 / 1 |
| **DYNAMIQUE** | 5 328,71 | 5 317,00 | −3,30 % | +1,62 % | 15,62 % | 57,98 | 11,71 | 44 / 1 |
| **BENCHMARK_PASSIF** | 5 378,95 | 5 378,95 | −0,72 % | +3,12 % | 15,67 % | 31,07 | 0,00 | 18 / 0 |

### Découpage par régimes et Walk-Forward (TWRR net / Max DD)

- **Expansion (mois 1–6) :** PRUDENT `+2,10 %` (DD `0,35 %`), EQUILIBRE `+1,93 %` (`0,69 %`), DYNAMIQUE `+1,71 %` (`0,72 %`), BENCHMARK `+3,52 %` (`0,46 %`).
- **Stress / Drawdown (mois 7–11) :** PRUDENT `−12,15 %`, EQUILIBRE `−14,41 %`, DYNAMIQUE `−15,34 %`, BENCHMARK `−15,27 %`.
- **Reprise / Hors échantillon (OOS, mois 13–18) :** PRUDENT `+8,11 %`, EQUILIBRE `+9,43 %`, DYNAMIQUE `+9,84 %`, BENCHMARK `+9,78 %`.
- **Stress 2× coûts :** l'actif net `BENCHMARK_PASSIF` passe de `5 378,95 €` à `5 342,46 €` (`61,89 €` de frais), `DYNAMIQUE` de `5 317,00 €` à `5 266,24 €` (`115,69 €` de frais).

**Enseignement clé :** sur un capital de départ de 1 000 € + 250 €/mois, le frottement des frais fixes par ordre, du change EUR/USD et de la purification pèse fortement sur la gestion active par rapport au benchmark passif, tandis que la réserve de liquidités du profil `PRUDENT` amortit le drawdown maximal (`12,36 %` contre `15,67 %`). Ces résultats synthétiques valident l'outil de mesure, pas une performance réelle future.

Audit réel (`examples/phase6_real_audit.json`) : `BLOCKED_UNQUALIFIED_REAL_HISTORY`, `0` instrument éligible.
