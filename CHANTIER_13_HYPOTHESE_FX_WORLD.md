# Chantier 13 — Hypothèse de change World Islamic sur Xetra

Consultation documentaire : 24 décembre 2026. Diagnostic local, non comptable, aucune qualification de marché.

## Références publiques fixées avant comparaison privée

La classe distributive IE00B27YCN58 est suivie sur Xetra en EUR. Les deux déclarations de l'émetteur en USD (0,3174 le 21 mai et 0,3161 le 19 novembre 2026) sont documentées dans [CHANTIER_10_RAPPROCHEMENT_ETF.md](CHANTIER_10_RAPPROCHEMENT_ETF.md). Le contre-test de la ligne londonienne en USD est décrit dans [CHANTIER_11_CONTRE_TEST_WORLD.md](CHANTIER_11_CONTRE_TEST_WORLD.md).

Les taux de référence, en USD pour un EUR, aux deux seules dates choisies par événement (veille de détachement et jour de détachement) :

| Date | USD/EUR (USD pour 1 EUR) | Source institutionnelle |
|---|---:|---|
| 20/05/2026 | 1,1600 | [Journal officiel UE, C/2026/2481, publié le 21/05/2026](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3AC%2F2026%2F02481) |
| 21/05/2026 | 1,1599 | [Banca d'Italia, cours de référence du 21/05/2026](https://www.bancaditalia.it/compiti/operazioni-cambi/cambio/cambi_rif_20260521/?com.dotmarketing.htmlpage.language=1) |
| 18/11/2026 | 1,0968 | [BCE, bulletin du 18/11/2026](https://www.ecb.europa.eu/stats/exchange/eurofxref/shared/pdf/2026/11/20261118.pdf) |
| 19/11/2026 | 1,0992 | [BCE, bulletin du 19/11/2026](https://www.ecb.europa.eu/stats/exchange/eurofxref/shared/pdf/2026/11/20261119.pdf) |

La [BCE](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html) précise que les taux de référence servent à l'information, pas à l'exécution. Ils ne sont ni un taux de conversion attesté par EODHD, ni le taux effectif de versement. Aucun autre jour, taux implicite optimisé, commission ou fiscalité n'est supposé.

## Méthode — complément de l'option 14

Après les validations d'archives de l'option 14, uniquement pour les deux annonces World dont le détachement se situe dans la fenêtre. Il faut une seule distribution reçue, étiquetée USD, aucun split simultané, et les deux séances consécutives du bulletin de référence. Une référence non rapprochable est comptée, jamais interpolée.

- Test numérique du montant non ajusté reçu (étiqueté USD) contre le montant annoncé USD divisé par chacun des deux taux publics : égalité exacte après arrondi de la référence à 2, 3 ou 4 décimales par la règle demi-vers-le-haut. Il s'agit d'une hypothèse de conversion, pas d'une convention fournisseur.
- Trois hypothèses de facteur rétroactif attendu (1 - D / C précédent), confrontées au facteur observé de l'option 14 : D = annonce convertie avec les taux publics ; D = nombre reçu supposé EUR malgré l'étiquette USD ; D = nombre reçu traité selon son étiquette et converti avec ces mêmes taux.
- Chacune peut être compatible si au moins un taux prédéfini donne un écart relatif au plus de 1 point de base (avec exclusion des facteurs trop faibles dont la tolérance recouvre l'absence d'ajustement). Les hypothèses ne sont pas exclusives : le compteur « deux hypothèses fournisseur compatibles » signale cette ambiguïté. Les cas faibles ou invalides sont comptés séparément ; aucune conclusion n'est tirée d'un cas non calculable.

Les tests ne sélectionnent pas de taux ni de devise, ne remplacent ni montant ni champ, ne calculent aucun prix d'exécution ou rendement, et ne modifient pas les archives, le diagnostic documentaire de l'option 12, ou les verdicts de marché. Une compatibilité ne peut établir ni la devise du champ, ni la méthode de conversion du fournisseur, ni le versement effectif. Même avec un résultat favorable, demander une clarification documentaire au fournisseur sur la devise et la convention pour les cotations non USD. Aucune nouvelle requête API, identité, prix ou événement privé ajouté au dépôt.
