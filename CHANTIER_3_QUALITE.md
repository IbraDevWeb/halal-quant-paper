# Chantier 3 — qualité des données
22 décembre 2026.

Le protocole figé Phase 6 demande 253 clôtures utilisables pour l'horizon long (voir examples/phase6_protocol.json, halal_quant/analysis.py). Les fenêtres brutes Twelve Data du pilote sont limitées volontairement à 100 lignes par appel. Un retour local de 99 clôtures implique au moins 154 séances supplémentaires pour le calcul long, **pas** 154 séances qualifiées.

Le diagnostic local sépare :
- longueur brute disponible et écart minimal au seuil du protocole ;
- dernière observation et cohérence avec le calendrier Nasdaq publié (2026–2027 uniquement) ;
- opérations sur titres, prix d'exécution, droits d'usage distant : non qualifiés ;
- taux BCE : référence indicative, considérée ancienne après cinq jours calendaires (règle interne, pas une règle BCE) ; aucune qualification de prix d'exécution.

Pas de données inventées, pas de remplissage d'un jour manquant, pas de rétroqualification. L'audit reste en mode observation. L'historique ajusté des opérations sur titres doit être distingué du prix brut d'exécution. Toute exploitation future requiert un fournisseur autorisant le stockage et le calcul, la validation de la venue et devise, les données point-in-time et la conformité aux dates concernées. L'utilisateur garde ses réponses API localement ; la vue publique n'en reçoit aucune.
