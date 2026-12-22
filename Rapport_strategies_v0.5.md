# HALAL QUANT AI — Phase 5 : stratégies d'investissement et comptabilité de portefeuille

**Version :** 0.5.0 (inclus dans le livrable complet 0.8.0)  
**Identifiant de politique :** `HQ-STRATEGY-0.5.0`  
**Date :** 22 décembre 2026  
**Chef de projet :** Avishka Obeyesekara  
**État :** moteur de stratégies et comptabilité déterministe livrés et testés sur scénarios synthétiques ; données réelles bloquées en lecture seule (`0` ordre réel ou simulé sur données réelles).

## 1. Architecture des quatre comptes indépendants

Quatre comptes EUR strictement cloisonnés reçoivent les mêmes apports (**1 000,00 € initiaux + 250,00 €/mois**) : `PRUDENT`, `EQUILIBRE`, `DYNAMIQUE` et `BENCHMARK_PASSIF`.

| Paramètre | PRUDENT | EQUILIBRE | DYNAMIQUE | BENCHMARK_PASSIF |
|---|---|---|---|---|
| Pondération Phase 4 (Long / Moyen / Court) | 70 / 30 / 0 % | 40 / 40 / 20 % | 20 / 35 / 45 % | Sans objet |
| Réserve minimale cash (% actif net) | 20 % | 10 % | 5 % | 0 % |
| Cible ETF / Actions (% investissable) | 70 / 30 % | 45 / 55 % | 20 / 80 % | 100 / 0 % |
| Plafond position (Action / ETF) | 20 % / 45 % | 20 % / 40 % | 25 % / 30 % | 0 % / 100 % |
| Plafond sectoriel actions | 25 % | 35 % | 45 % | Sans objet |
| Score minimal Phase 4 à l'achat | 70,00 | 65,00 | 60,00 | Sans objet |
| Lignes max (ETF / Actions) | 2 / 4 | 2 / 6 | 2 / 8 | 1 / 0 |
| Bande de tolérance rééquilibrage | +8 pts | +7 pts | +6 pts | Aucun |
| Pause achats actions (drawdown) | 10 % | 15 % | 22 % | Aucun |
| Alerte revue par position (vs CUMP) | -12 % | -18 % | -25 % | Aucun |

## 2. Garde-fous Shariah, coûts et comptabilité exacte

- **Arithmétique `Decimal` exacte** (notionnels arrondis au centime, frais et provisions au centime supérieur `ROUND_CEILING`), grand livre chaîné SHA-256 et vérification d'invariant comptable après chaque écriture.
- **TX-01 à TX-07 :** levier nul (`0.00`), solde espèces toujours `>= 0`, aucune vente à découvert, suivi des lots par date de règlement `T+2` (vente de titres non réglés bloquée), rejet des dérivés/prêts de titres/ETF synthétiques, `0,00 €` d'intérêt sur le cash, change au comptant `FX_FIXTURE` sans regard futur.
- **Coûts explicites (`CostModel`) :** courtage 10 bps (min 1,00 €/ordre), frais FX 25 bps, slippage défavorable 5 bps, seuil anti-micro-ordres de 80,00 € (systématiquement levé pour les sorties obligatoires de conformité `SELL_COMPLIANCE_EXIT`).
- **Purification discrète :** provisionnement en passif dédié avec dédoublonnage strict par `(compte, obligation_id)`.

## 3. Résultats obtenus (scénario synthétique 4 étapes, 1 750 € versés/compte)

| Compte | Actif net (€) | Cash (€ / %) | Net après purif. (€) | Écart vs Bench. net | Courtage + FX (€) | Purif. (€) | Ordres / Sorties conf. |
|---|---:|---:|---:|---:|---:|---:|---:|
| PRUDENT | 1 792,25 | 714,54 (39,87 %) | 1 792,25 | +12,04 € | 9,61 | 0,00 | 7 / 0 |
| EQUILIBRE | 1 799,25 | 540,15 (30,02 %) | 1 798,47 | +18,26 € | 15,61 | 0,78 | 12 / 1 |
| DYNAMIQUE | 1 795,58 | 247,83 (13,80 %) | 1 794,41 | +14,20 € | 20,62 | 1,17 | 16 / 1 |
| BENCHMARK_PASSIF | 1 780,21 | 33,47 (1,88 %) | 1 780,21 | 0,00 € | 8,28 | 0,00 | 4 / 0 |

Audit lecture seule de `examples/phase3_pilot.sqlite` au `21/12/2026` : 7 instruments audités, 0 éligible, 0 ordre.
