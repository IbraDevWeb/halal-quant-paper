# HALAL QUANT AI — Phase 2 : catalogue des règles et rapport de validation

**Version :** 0.2.0  
**Date :** 21 décembre 2026  
**Statut :** prototype de recherche testé sur dossiers fictifs ; validation religieuse et qualification des données réelles non effectuées.  
**Mandat de référence :** document directeur V0.1.0, notamment REL-01 à REL-03, DAT-01 à DAT-02, SEC-01 et SEC-02.

## 1. Résumé pour le chef de projet

Un moteur Python autonome, sans dépendance externe ni accès réseau, implémente les premiers contrôles déterministes de conformité relatifs aux actions ordinaires. Il analyse des preuves **fictives et déjà qualifiées**, compare des ratios exacts aux seuils, explique ses résultats, refuse un dossier incomplet ou contradictoire et calcule une obligation de purification hypothétique. Il émet un résultat de filtrage, jamais un ordre.

Les quatre portefeuilles du projet continuent d'être virtuels. Aucun actif réel n'est classé ni acheté, aucun courtier n'est connecté et aucune purification réelle n'est effectuée. Aucun service payant n'a été utilisé dans le prototype. Ce travail ne constitue ni une fatwa, ni une certification AAOIFI. Je ne suis pas conseiller financier.

Trois statuts :
- **ELIGIBLE_SIMULATION** : toutes les règles implémentées pour un cas fictif ordinaire sont satisfaites. Ne signifie pas que l'actif est réellement conforme ou que l'achat est intéressant.
- **NON_CONFORME** : au moins un contrôle applicable échoue. Certaines exclusions relèvent uniquement de la politique restrictive du prototype, non d'une qualification universelle de haram.
- **INDETERMINE** : preuves absentes, non vérifiées, contradictoires, périmées, futures, méthode non validée ou catégorie non couverte.

Les deux derniers états ferment le filtre d'achat. Une appréciation financière, même maximale, n'a aucun pouvoir de dérogation. Toute opération réelle est impossible dans ce code. La simulation complète des transactions, les contrôles de détention, le budget du portefeuille et le courtier relèvent de phases ultérieures.

## 2. Socle normatif et méthode

L'AAOIFI présente la Shari'ah Standard n°21 (*Financial Paper (Shares and Bonds)*), émise le 20 mai 2004, comme active sur son portail [S1]. Le catalogue s'appuie sur le texte anglais consulté du recueil officiel [S2–S8]. Une vérification experte de la version arabe applicable, des éventuelles modifications, des méthodes d'évaluation et des interprétations reste requise avant une utilisation réelle. Ce document paraphrase les clauses ; il ne reproduit pas intégralement la norme ni ne prétend couvrir toutes ses dispositions.

- L'action est une fraction de propriété ; l'activité de la société, les droits attachés au titre et la nature de la transaction importent (§2/1, §2/6, §3/1–3/2).
- L'exception de §3/4 concernant certaines sociétés à activité principale permise, mais dont certaines opérations ne le sont pas, comporte plusieurs conditions cumulatives. Elle ne rend pas les opérations d'intérêt licites. Les trois seuils de la norme ne sont pas un score et ne suffisent pas à eux seuls.
- La règle de composition des actifs en §3/19 concerne notamment le cas des entreprises dont la finalité et l'activité habituelle portent sur des actifs tangibles, avantages et droits. Les cas de cash seul, dettes seules, or, argent et devises obéissent à des conditions spécifiques ; ils ne sont pas modélisés dans V0.2.
- Les règles de purification et le suivi pendant la détention sont distincts du filtrage à l'achat. Le texte en §3/4/8 prévoit l'abandon de l'investissement si les règles ne peuvent plus être appliquées. Le prototype signale un examen de sortie, sans exécuter de liquidation ni établir un délai religieux non sourcé.

## 3. Catalogue V0.2 : contrôles actions

Dans toutes les lignes, une preuve non exploitable donne **UNKNOWN**, avant le calcul le cas échéant. Les seuils de comparaison et les calculs utilisent des fractions exactes sans arrondi. Le comparateur « au plus » ou « au moins » provient de la formulation des clauses en anglais.

| ID | Nature et référence | Conditions et variables | Résultat bloquant | Implémentation |
|---|---|---|---|---|
| DATA-001 | Interne, identifiant et qualité | Dossier explicitement fictif, identifiants, place, devise, instant de décision ; preuves structurées. | Dossier invalide : UNKNOWN. | Testée sur données fictives. |
| SCOPE-001 | Politique du MVP | Types action ordinaire/ETF seulement ; autres instruments exclus du projet initial. | Type exclu : FAIL interne. | Testée. |
| SH-01 | SS21 §2/6, §2/7, §3/1 | Droits d'action ordinaire vérifiés au niveau de la classe ; pas de priorité financière interdite. Distinguer avantage financier et droits administratifs/vote. | Droits incompatibles : FAIL. | Contrôle d'une conclusion préqualifiée ; pas de lecture automatique des statuts. |
| SH-02 | SS21 §2/1, §3/2, §3/4 | Activité principale permise, établie sur les activités réelles (segments, rapports et documents). | Activité principale non permise : FAIL. | Conclusion fictive booléenne testée. |
| SH-03 | SS21 §3/4/1 | Objet social et objectifs constitutifs compatibles ; rechercher objectifs interdits. | Incompatibilité démontrée : FAIL. | Conclusion fictive booléenne testée. |
| SH-04 | SS21 §3/4/2 | Emprunts portant intérêt, courts et longs, / capitalisation boursière totale des capitaux propres ≤ 30 %. Deux montants de même devise, issus de données connues au moment de la décision. | > 30 % : FAIL. Capitalisation nulle : UNKNOWN. | Calcul exact testé. |
| SH-05 | SS21 §3/4/3 | Dépôts rémunérés à intérêt, toutes échéances, / capitalisation boursière totale des capitaux propres ≤ 30 %. Ne pas prendre toute la trésorerie par défaut. | > 30 % : FAIL. Capitalisation nulle : UNKNOWN. | Calcul exact testé. |
| SH-06 | SS21 §3/4/4–5 | Revenu total provenant d'activités, actifs ou autres sources non permis / revenu total de l'entreprise, sur la même période et avec unités cohérentes ≤ 5 %. Ne pas utiliser uniquement les intérêts perçus, ou bénéfice net à la place du revenu total. | > 5 % : FAIL. Revenu non identifié ou total non positif : UNKNOWN. | Calcul exact testé. |
| SH-07 | SS21 §3/17–20 | Vérifier le type d'actifs et l'activité habituelle. Cas ordinaire limité aux actifs tangibles, avantages et droits ; autres cas exigent examen particulier. | Hors du cas modélisé : UNKNOWN, jamais automatiquement licite. | Conclusion fictive testée. |
| SH-08 | SS21 §3/19 | Valeur de marché des actifs tangibles, avantages et droits / valeur totale des actifs ≥ 30 %, dans le cas ordinaire établi par SH-07. Même instant et dossier d'évaluation ; pas de substitution par la seule valeur comptable des immobilisations. | < 30 % : FAIL ; données ou base de valorisation non vérifiées : UNKNOWN. | Calcul exact testé. |
| SH-09 | SS21 §3/4/5 ; contrôle interne | Emprunts/dépôts et période de revenu cohérents ; vérifier dates, unités et références de rapport. | Incohérence : UNKNOWN. | Testée. |
| SH-10 | SS21 §3/4/5 et §3/4/8 ; contrôle interne | Confirmation que le rapport utilisé est le dernier accessible et qu'il correspond au dossier. | Publication plus récente ou non établie : UNKNOWN. | Teste une attestation fictive ; découverte réelle à construire. |
| PUR-01 | SS21 §3/4/6/1–6 | Obligation attribuable aux titres détenus à la clôture selon les règles de la norme. | Indéterminé : NON_CHIFFRABLE, pas « zéro ». | Calcul fictif testé, voir section 6. |
| REVIEW-01 | SS21 §3/4/7–8 | Réévaluer avant tout achat simulé et lors d'un déclassement. | Blocage renforcement + examen de sortie. | Fonction de garde et notification logique testées ; planification/registre à développer. |

**Précisions de mise en œuvre à valider :**
1. La norme renvoie aux derniers comptes ou à une situation financière vérifiée. Le choix technique V0.2 utilise les montants de la dernière période financière et la capitalisation accessible au moment de la décision, plutôt qu'une moyenne glissante arbitraire. La date de capitalisation, la méthode de prise en compte de toutes les classes d'actions et la définition détaillée des postes doivent être confirmées sur données réelles et validées religieusement. Ni « 33 % » ni une capitalisation lissée ne sont substitués automatiquement au texte retenu.
2. En §3/19, le texte opérationnel anglais consulté emploie 30 %. La note explicative de §3/1 évoque également une fraction d'un tiers ; la résolution de cette articulation avec la version arabe, le périmètre des avantages/droits et les règles de valorisation doit être soumise à une revue experte. Le seuil 30 % du prototype est donc un choix documenté de lecture de la clause expresse, **pas une interprétation définitivement certifiée**.
3. Les nombres doivent être complets, non négatifs et comparables. Les dépenses et bénéfices nets ne remplacent pas le revenu total. Un zéro n'est accepté que lorsque ce zéro est attesté ; l'absence de donnée n'est jamais transformée en zéro.
4. Le filtre actuel ne distingue pas automatiquement tous les segments complexes, la nature des dettes, intérêts implicites, structures de filiales et opérations hors bilan. Aucun fournisseur tiers de score n'est réputé conforme par défaut.

## 4. Instruments et modalités d'exécution : clauses à contrôler en aval

| ID | Règle / source | Politique prototype | État |
|---|---|---|---|
| TX-01 | SS21 §3/5 — achat financé à intérêt | Aucun emprunt, marge ou solde négatif. | Aucun exécuteur ; garde réelle désactivée. Contrôle du cash à construire. |
| TX-02 | SS21 §3/6 — propriété avant vente | Pas de vente à découvert ; contrôle des quantités et de la propriété. | Comptabilité/détention à construire. |
| TX-03 | SS21 §3/7, SS18 possession | Une vente après achat suppose les formalités et le transfert de responsabilité prescrits ; ne pas assimiler automatiquement exécution technique et possession. | Convention conservatrice à définir avec l'expert et le courtier ; aucun délai de règlement supposé. |
| TX-04 | SS21 §3/9–16 — prêt, location, dérivés | Exclure prêt de titres de marché, location des titres, margin, salam sur actions, futures, options, swaps. Le texte distingue des cas d'I'arāh à finalités précises ; ils sont hors périmètre. | Exclusions de périmètre, pas de connecteur. |
| TX-05 | SS21 §4–6 — obligations conventionnelles | Exclues ; sukuk seulement après étude de SS17 et de la structure. | Hors MVP. |
| TX-06 | SS27 §6 — indices | Utilisation d'un indice comme référence statistique, non acquisition d'un chiffre d'indice par un dérivé. | Benchmark différé jusqu'à vérification. |
| TX-07 | SS1 change, SS18 possession, politique projet | Opérations de change et liquidités sans mécanisme non conforme ; pas de rémunération automatique du cash. | Analyse du contrat et modèle de portefeuille à venir. |

Une règle d'éligibilité de l'émetteur ne dispense pas de ces contrôles. Les modes d'investissement courant, moyen terme et long terme devront rester soumis aux mêmes exigences de base. La norme 21 §3/2 distingue l'investissement de la recherche d'écarts de cours ; elle n'autorise pas pour autant n'importe quelle structure ou pratique.

## 5. ETF : grille séparée, blocage volontaire V0.2

Un ETF est une part de fonds, pas automatiquement l'équivalent de chaque action détenue. L'AMF distingue notamment la réplication physique (détention directe d'actifs) et synthétique (contrat d'échange avec une contrepartie) [S10]. Un indice islamique ne règle pas toutes les conditions de détention du fonds.

| ID | Preuve requise | Politique de V0.2 |
|---|---|---|
| ETF-01 | Prospectus, statuts, DIC, catégorie de fonds, véhicule et part exacts | Dossier inconnu → UNKNOWN. |
| ETF-02 | Réplication physique documentée | Réplication synthétique → FAIL de politique MVP. |
| ETF-03 | Propriété des actifs et portefeuille réel à une date vérifiée | Incomplétude → UNKNOWN. |
| ETF-04 | Méthodologie d'indice, revue des positions et divergences par rapport à AAOIFI | Label seul insuffisant. |
| ETF-05 | Absence de dérivés non conformes dans la structure | Non-respect attesté → FAIL interne. |
| ETF-06 | Politique de prêt de titres et réalité des opérations | Prêt de titres de marché → FAIL interne. |
| ETF-07 | Dépôts, soldes non rémunérés ou structures licites documentées | Mécanisme non conforme → FAIL interne. |
| ETF-08 | Purification au niveau du fonds/investisseur : méthode, date, responsabilités, éviter double comptage | Incertitude → UNKNOWN. |
| ETF-09 | Droits, frais et modalités de détention de la classe de part | Incertitude → UNKNOWN. |
| ETF-10 | Validation indépendante du modèle de screening des fonds et des transactions | UNKNOWN systématique dans V0.2, même si les neuf contrôles fictifs sont satisfaits. |

ETF-01 à ETF-09 sont des contrôles documentaires internes inspirés des exigences pertinentes de SS21, SS27 et de la documentation du produit ; ils ne sont pas présentés comme une grille AAOIFI spécifique et exhaustive pour les ETF. Il faudra résoudre les questions de rémunération des liquidités, de prêt de titres, de composition et de purification des fonds avant de lever ETF-10. Aucun ETF réel ni benchmark investissable n'est donc sélectionné.

## 6. Purification

Source : SS21 §3/4/6 [S5–S6]. Sur une période financière donnée, le détenteur à la clôture est concerné par l'élimination du revenu non conforme attribuable à ses actions, indépendamment de la distribution ou non du bénéfice. Dans le cadre de la clause citée, celui qui a vendu ses actions avant la fin de période n'a pas cette obligation au titre de cette détention.

Prototype (actions ayant des droits comparables, sous hypothèse de données qualifiées) :

Montant = (revenu non conforme de la société sur la période / nombre total d'actions de base comparable) × nombre d'actions détenues à la fin de cette période.

Exemple entièrement fictif : 300 000 EUR de revenus non conformes, 1 000 000 d'actions comparables et 20 actions détenues à la clôture. Calcul : 300 000 / 1 000 000 × 20 = **6 EUR**. Le résultat ne dépend pas des dividendes dans cet exemple.

- Montant exact stocké comme fraction, montant décimal affiché tronqué à huit décimales au maximum uniquement pour lecture. Aucune règle d'arrondi de paiement n'est établie.
- Période, devise, compte, action, quantité et provenance obligatoires. Quantité nulle seulement si la position à la clôture est prouvée.
- Données manquantes : NON_CHIFFRABLE, montant null. Aucun virement, aucune donation ni déduction fiscale.
- Identifiant d'obligation déterministe par compte, société, instrument, période et devise. Le journal comptable futur devra assurer le rapprochement, empêcher les doubles écritures et les chevauchements de périodes annuelles/trimestrielles, traiter les corrections et les purifications déjà effectuées par les fonds. Le code V0.2 ne tient pas ce registre.
- Les classes de droits non comparables, situations de dénominateur indécidable et fonds à purification particulière sont bloqués ou hors couverture. Le traitement comptable/religieux final est à valider.

## 7. Contrat de données pour passer à la phase d'infrastructure

Les ratios nécessitent des données précises potentiellement non disponibles dans les flux gratuits.

| Donnée | Candidat de collecte | Limite et contrôle |
|---|---|---|
| Objet social, activités/segments, classe d'actions | Déclarations de l'émetteur, rapports annuels, statuts | Classifier et tracer la preuve ; pas de déduction sur le seul code sectoriel. |
| Emprunts à intérêt | Bilan et annexes de dette, détail des contrats | Ne pas assimiler automatiquement toutes les dettes aux emprunts à intérêt. |
| Dépôts à intérêt | Notes de trésorerie/placements, rapports financiers | La ligne « cash » seule ne suffit pas. |
| Revenu total / non conforme | Compte de résultat, segments et annexes | Identifier toutes les sources ; une note absente ne signifie pas zéro. |
| Capitalisation boursière totale | Cours historiques licites d'utilisation + nombre de titres/structure du capital | Vérifier date, classes et devise. Source de cours non choisie. |
| Composition des actifs en valeur de marché | Rapport d'évaluation et preuves détaillées | Un bilan comptable seul n'établit pas cette valorisation ; difficulté majeure de qualification. |
| Purification | Revenus non conformes et actions, positions à la fin de période | Vérification des droits et des périodes non cumulatives. |
| Fonds | Documents légaux, holdings, indice, rapports de gestion et supervision | Données et méthode à vérifier sans se reposer sur le nom. |

La SEC fournit des APIs EDGAR pour les soumissions et certains concepts de comptes XBRL [S11]. Cela permet d'envisager des collecteurs sans clé mais ne garantit ni la couverture voulue, ni la fiabilité des mappings AAOIFI, ni la disponibilité des valorisations de marché des actifs. Phase 3 : démo de collecte, puis décision basée sur les preuves réellement accessibles ; accepter de réduire fortement l'univers ou de ne retenir aucun actif si nécessaire.

Le code exige, par fait : ID de l'entité, valeur typée, unité, devise si monétaire, date d'observation, date où la preuve est disponible, origine, référence, état vérifié et drapeau de conflit ; pour certains faits, période/rapport et base d'évaluation. Les montants sont des chaînes décimales non négatives ; comparaisons par fractions exactes. Les horodatages comprennent un fuseau. Contrôle strict de date de disponibilité, même lors d'une simulation passée. Les champs « vérifié » et « dernière publication vérifiée » sont aujourd'hui des déclarations de jeux synthétiques, nullement une authentification des vraies données.

**Paramètres techniques provisoires (pas de délais imposés par AAOIFI) :** âge maximal de 180 jours pour les postes financiers, 7 jours pour la capitalisation et la vérification du dernier rapport, 365 jours pour l'objet/activité/droits et 90 jours pour le dossier ETF. Une publication pertinente nouvelle invalide l'ancienne conclusion même en deçà de ces délais. Un collecteur devra effectivement découvrir les événements de la société, ce prototype n'en a pas. La fraîcheur doit être reconsidérée pour les émetteurs ayant des rythmes de publication différents.

## 8. Résultats de tests — réellement exécutés

Environnement de test : Python 3.12.16, bibliothèque standard uniquement. Commande : `python -m unittest discover -v`. **77 tests exécutés, 77 réussis, 0 échec.** Rapport brut fourni dans le paquet source, deux exécutions CLI vérifiées et huit dossiers d'exemple fournis. Le résultat concerne uniquement les scénarios fictifs codés, non l'exhaustivité de la conformité ni l'absence de bugs.

| Dossier fictif | Résultat réellement produit | Filtre achat |
|---|---|---|
| Action ordinaire, données complètes (ratios 20 %, 10 %, 3 %, actifs 40 %) | ELIGIBLE_SIMULATION | Ouvert pour cas fictif |
| Action aux limites exactes 30 %, 30 %, 5 % et 30 % minimum | ELIGIBLE_SIMULATION | Ouvert pour cas fictif |
| Dette portant intérêt 310 / 1 000 = 31 % | NON_CONFORME | Fermé |
| Revenu non conforme non renseigné | INDETERMINE | Fermé |
| ETF avec les 9 preuves fictives satisfaites mais méthode non validée | INDETERMINE | Fermé |
| Purification de 20 actions sur données fictives | CALCULABLE : 6 EUR | Sans objet |
| ETF à réplication non physique | NON_CONFORME (politique interne) | Fermé |
| Activité principale non permise | NON_CONFORME | Fermé |

Les tests couvrent notamment seuils franchis d'une fraction minime, dénominateurs nuls, valeurs négatives/NaN, absence d'une preuve, date future ou périmée, entité/devise étrangères au dossier, incohérence de périodes, rapport plus récent, clés JSON dupliquées, absence de détention en fin de période, revenus non conformes non chiffrables, score de rentabilité sans effet, refus du réel et blocage de l'ETF. Les données, décisions, règles et preuves présentes dans chaque exemple sont exportées dans les résultats JSON.

## 9. État de la phase et décision de passage

| Exigence du cahier des charges | Résultat V0.2 |
|---|---|
| REL-01 — blocage avant achat | Validé sur les cas fictifs testés, pas encore connecté au simulateur économique. |
| REL-02 — réexamen | Fonction de recontrôle et blocage testés ; événement réel / ordonnanceur à venir. |
| REL-03 — purification | Cas discret fictif calculable et cas manquant non chiffrable testés ; comptabilité, paiements et règles complexes différés. |
| DAT-01/DAT-02 — preuve et absence d'information future | Contrat d'entrée et dates contrôlés ; authentification et couverture des données réelles non établies. |
| SEC-01/SEC-02 — pas d'ordre réel / isolation | Aucun code d'exécution externe ni modèle de langage ; garde réelle fermée. |

**Jalon technique : prototype 0.2.0 livré.** La phase de conformité n'est pas définitivement validée sur le plan religieux et opérationnel. La phase 3 peut qualifier des données et bâtir l'infrastructure sans émettre d'ordre réel. Tout résultat issu de sources réelles restera non autorisé tant que le moteur réel, les interprétations et les preuves n'auront pas été qualifiés. Les ETF restent bloqués.

### Décisions de conception nouvelles (provisoires, pas d'arbitrage réel)

- DEC-008 : calculs exacts et refus des dossiers invalides ; aucune approximation silencieuse.
- DEC-009 : règle §3/19 implémentée pour le cas ordinaire par la lecture à 30 % du texte opérationnel ; vérification indépendante requise, pas de proxy comptable.
- DEC-010 : ETF fermés jusqu'à validation d'une méthode spécifique ; toute exception devra être formellement examinée.
- DEC-011 : période de fraîcheur stricte et revue à chaque achat fictif ; données synthétiques uniquement, pas de connecteur.
- DEC-012 : purification par période discrète ; registre des obligations à développer avant estimation continue.

### Risques ouverts prioritaires

R-01/R-02 : interprétation et fiabilité de classification religieuse ; aucun classement réel validé.  
R-03/R-09/R-10 : données insuffisantes, notamment §3/19 et revenu non conforme, limites et licences des sources gratuites.  
R-08/R-12 : propriété, règlement, prêt de titres et exécution ; pas de courtier, pas de preuve de détention réelle.  
Risque additionnel : double purification ou base de titres incohérente ; registre et revue nécessaires.

### Backlog phase 3

1. Créer le référentiel d'instruments (ID/ISIN/ticker/place/devise) et la base SQLite.
2. Qualifier les conditions d'accès et l'historique des sources officielles de documents/cours ; choix du fournisseur gratuit conditionnel.
3. Développer un premier collecteur et conserver l'heure réelle de disponibilité et les versions (pas de connaissance future).
4. Pour un petit échantillon de dossiers réels, vérifier la possibilité d'extraire ou qualifier chaque fait du catalogue ; publier la couverture, les inconnues, les divergences et les coûts.
5. Établir le processus de revue humaine des classifications et les cas nécessitant revue religieuse experte ; **ne pas transformer à la chaîne les données brutes en attestations « verified »**.
6. Concevoir historique de conformité, notifications de nouvelle publication et registre des obligations de purification.
7. Documenter les droits d'accès, sauvegardes et contraintes de réutilisation/licences. Aucune dépense sans autorisation.

## 10. Sources vérifiées

Consultation : 21 décembre 2026. Aucune source ci-dessous ne certifie ce logiciel ni ne valide une stratégie d'investissement.

- [S1] AAOIFI, **SS 21 Financial Paper (Shares and Bonds)**, émis le 20 mai 2004, indiqué actif. https://estandards.aaoifi.com/aaoifi-standards/ss-21-financial-paper-shares-and-bonds
- [S2] AAOIFI, SS21, §2/1 (recueil PDF anglais, p. 560 imprimée). https://aaoifi.com/download/24233/#page=561
- [S3] AAOIFI, SS21, §2/6–§3/2 (p. 561–562 imprimées). https://aaoifi.com/download/24233/#page=562 et https://aaoifi.com/download/24233/#page=563
- [S4] AAOIFI, SS21, §3/4/1–4 (p. 563 imprimée). https://aaoifi.com/download/24233/#page=564
- [S5] AAOIFI, SS21, §3/4/5–6 (p. 564 imprimée). https://aaoifi.com/download/24233/#page=565
- [S6] AAOIFI, SS21, §3/4/6/6–§3/7 (p. 565 imprimée). https://aaoifi.com/download/24233/#page=566
- [S7] AAOIFI, SS21, §3/8–16 (p. 566 imprimée). https://aaoifi.com/download/24233/#page=567
- [S8] AAOIFI, SS21, §3/17–20 et §4–6 (p. 567–568 imprimées). https://aaoifi.com/download/24233/#page=568
- [S9] AAOIFI, **SS 27 Indices**, 2006, §6 et annexe B (recueil officiel). https://aaoifi.com/download/24233/#page=710 ; https://aaoifi.com/download/24233/#page=715. Autres normes à approfondir : SS1, SS17 et SS18, listées officiellement ici : https://estandards.aaoifi.com/aaoifi-standards
- [S10] Autorité des marchés financiers, **Ce qu'il faut savoir sur les ETF avant d'investir**, page officielle consultée le 21 décembre 2026 (réplication et risques). https://www.amf-france.org/fr/espace-epargnants/comprendre-les-produits-financiers/placements-collectifs/trackers-etf
- [S11] U.S. Securities and Exchange Commission, **EDGAR Application Programming Interfaces (APIs)**, 6 juin 2024, dernière mise à jour indiquée : 8 avril 2025. https://www.sec.gov/search-filings/edgar-application-programming-interfaces
