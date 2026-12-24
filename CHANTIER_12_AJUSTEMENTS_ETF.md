# Chantier 12 — Diagnostic hors ligne des ajustements ETF

Documentation consultée le 24/12/2026. Aucune nouvelle collecte ni modification des données. Cet audit reste un contrôle local, non une qualification.

## Sources et méthode

[EODHD, méthode des données](https://eodhd.com/help/methodology) et [API EOD](https://eodhd.com/financial-apis/api-for-historical-data-and-volumes) : OHLC bruts, clôture ajustée des splits et des distributions, volume ajusté des splits. Le fournisseur explique la formule de reconstitution dans [Adjusted Close vs Close](https://eodhd.com/financial-academy/financial-faq/adjusted-close-and-close-whats-the-difference), et décrit précisément les variations adjacentes dans [Audit the adjusted column](https://course.eodhd.com/lessons/bt-audit-adjusted).

Soit F(t) = clôture ajustée(t) / clôture brute(t). Le diagnostic calcule le facteur rétroactif observé F(t-1) / F(t) entre deux séances consécutives du même snapshot :

- Sans événement reçu sur t : facteur théorique 1.
- Distribution isolée : facteur théorique 1 - D / C(t-1), avec D montant non ajusté fourni et C clôture brute précédente, **uniquement si les devises de D et C sont identiques** et 0 ≤ D < C.
- Fractionnement isolé : ancien / nouveau selon le ratio nouveau/ancien documenté par EODHD.
- Plusieurs événements à la même date : non tranchés, aucun cumul supposé.
- Événement à la première séance : non testable faute de clôture précédente dans la fenêtre.

On signale comme compatible un écart relatif du facteur observé à l'attendu au plus égal à 0,0001 (1 point de base). Il s'agit d'un **seuil diagnostique choisi pour le laboratoire**, pas d'une précision attestée par EODHD, ni d'une garantie comptable. Si les intervalles de tolérance autour du facteur attendu et de 1 se chevauchent, la compatibilité n'est pas discriminante : classée trop faible. Aucun événement n'est réécrit et aucune série de prix ajustée n'est créée. Une valeur inférieure au seuil ou un résultat stable n'établit pas l'absence d'événements ni la couverture du flux.

## Option 14

- Bases ETF historiques et événements ouvertes en lecture seule. Dernières lignes uniquement ; pas de repli sur une archive plus ancienne.
- Vérification des identifiants, schémas, empreintes SHA-256, fenêtres, horodatages et calendriers via les audits existants. Historique intégral concordant et au seuil brut requis ; distributions et splits capturés pour cette même fenêtre de requête. Pas d'exigence de fraîcheur actuelle pour un audit rétrospectif.
- Le contrôle compte seulement les transitions stables et non expliquées hors dates d'événements reçus, ainsi que les cas compatibles, divergents, non comparables ou non calculables. Aucune valeur brute, date d'événement, montant ou facteur affiché.
- Le cas World sur Xetra reste distinct : la devise de cotation EUR peut différer de celle de la distribution. On ne compare pas des unités différentes ; même si le contre-test USD London a concordé avec les annonces, il ne corrige pas la réponse Xetra et ne constitue pas un second fournisseur.
- Aucune mise à jour des cours, aucune nouvelle consommation API, aucune qualification de la purification, de la couverture, des cours d'exécution ou de l'éligibilité. Les autres contrôles restent nécessaires.
