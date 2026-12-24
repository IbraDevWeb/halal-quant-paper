# Chantier 10 — Rapprochement documentaire des événements ETF

Consultation documentaire : 24 décembre 2026. Qualification partielle, aucun ordre, aucun achat, aucune certification.

## Documents indépendants des données EODHD

Quatre annonces réglementaires de l'émetteur iShares II plc, publiées via RNS (London Stock Exchange) et consultées dans leur texte original reproduit par les sites indiqués. Extraits factuels limités, pas de copie des annonces.

| ISIN | Annonce | Détachement | Enregistrement | Paiement annoncé | Taux déclaré par part | Source |
|---|---|---|---|---|---|---|
| IE00B27YCN58 | 07/05/2026 | 21/05/2026 | 22/05/2026 | 29/05/2026 | 0,3174 USD | [RNS 2957D, iShares II plc](https://www.lse.co.uk/rns/ISDW/dividend-declaration-i2079t6rxrt333m.html) |
| IE00B27YCN58 | 12/11/2026 | 19/11/2026 | 20/11/2026 | 30/11/2026 | 0,3161 USD | [RNS 8068C, iShares II plc](https://www.lse.co.uk/rns/ISDW/dividend-declaration-670u8d561l58w2j.html) |
| IE00B296QM64 | 07/05/2026 | 21/05/2026 | 22/05/2026 | 29/05/2026 | 0,3132 USD | [iShares II plc via RNS](https://www.investegate.co.uk/announcement/rns/ishares-ii-plc--isdu/dividend-declaration/9555963) |
| IE00B296QM64 | 12/11/2026 | 19/11/2026 | 20/11/2026 | 30/11/2026 | 0,2709 USD | [RNS 8067C, iShares II plc](https://www.tradingview.com/news/reuters.com,2026-11-12:newsml_RSL8067Ca:0-reg-ishares-ii-usa-islm-dividend-declaration/) |

Ces déclarations concernent la part USD de distribution (même ISIN), pas nécessairement les modalités locales de versement sur chacune des places. Les pages [iShares World](https://www.ishares.com/uk/individual/en/products/251394/ishares-msci-usa-islamic-ucits-etf) et [iShares USA](https://www.ishares.com/uk/individual/en/products/251393) indiquent une distribution semestrielle. World IUSD Xetra est coté en EUR ; USA ISDU London est coté en USD. Ne pas confondre devise de cotation et de distribution.

HSBC Asset Management, [DIC du 07/04/2026, IE000X9FTI22](https://www.assetmanagement.hsbc.fr/api/v1/download/document/ie000x9fti22/fr/fr/priips), indique le réinvestissement des revenus. [Fiche du 31/10/2026](https://www.assetmanagement.hsbc.fr/api/v1/download/document/ie000x9fti22/fr/fr/factsheet) : capitalisation. Cela décrit la politique de la part et non une liste exhaustive d'événements.

EODHD, [documentation Corporate Actions](https://eodhd.com/financial-apis/api-splits-dividends), [champ date et dates complémentaires](https://eodhd.com/financial-apis-blog/new-field-to-dividends-api), [currency et unadjustedValue](https://eodhd.com/financial-apis-blog/dividends-api-unadjusted-value-and-currency), consultées le 24/12/2026. Le verdict principal compare le montant non ajusté, jamais le champ ajusté. Pas de tolérance ou conversion inventée.

## Option 12 — Contrôle hors ligne

- Dernier snapshot de chaque type pour chaque ISIN ; aucune substitution par une réponse plus ancienne. Lecture seule, limite de taille, empreinte SHA-256, identité et fenêtre, horodatage UTC et schéma.
- Rapprochement du dernier historique local du même jour de capture, au seuil brut atteint et calendrier concordant. Ce contrôle historique reste possible après le jour de capture ; il ne certifie pas la fraîcheur d'aujourd'hui.
- Pour chaque annonce dont le détachement est dans la fenêtre, vérifier l'existence d'une ligne non ambiguë, la devise et le montant non ajusté exacts, puis les dates complémentaires si elles existent. Les dates absentes restent partielles. Une autre date ou une différence est à examiner, pas automatiquement une erreur du fournisseur.
- Pour la part HSBC, une réponse vide est cohérente avec la politique de capitalisation mais ne prouve pas l'absence de distribution exceptionnelle. Une réponse non vide appelle revue.
- Aucune référence exhaustive indépendante de fractionnements n'a été établie ; une réponse vide ne prouve rien. Aucun ajustement ou calcul comptable.

Les seules sorties sont des catégories techniques, sans dates, montants, devises ou lignes du fournisseur. Les quatre annonces ne démontrent ni versement effectif, ni couverture exhaustive (y compris les événements sur titres), ni conformité AAOIFI. Pas de qualification automatique des prix, pas de purification calculée, pas de modification de la porte de marché. Les bases restent privées.

## Diagnostic détaillé (même option 12)

Sources primaires de renforcement : registre National Storage Mechanism de la FCA, déclarations de l'émetteur iShares II plc. Les références retrouvées confirment les mêmes valeurs, dates et devises que celles retenues ci-dessus : [World mai](https://data.fca.org.uk/artefacts/NSM/RNS/406460e2-eb13-4e74-b378-f2e10f1c862b.html), [USA mai, RNS 2958D](https://data.fca.org.uk/artefacts/NSM/RNS/8017a409-b348-4313-b7f5-ffab41c48840.html) et [World & USA novembre, RNS 7665C](https://data.fca.org.uk/artefacts/NSM/RNS/5bec6323-aa28-427e-aa12-9d8953ed0759.html). Les résultats indexés de la FCA confirmaient les références ; l'ouverture directe des pages FCA testées n'était pas disponible dans l'outil de recherche. Les textes RNS republiés déjà cités restent les pièces de comparaison effectivement consultées.

Le contrôle initial renvoyait le premier motif d'écart. Le complément compte maintenant tous les rapprochements, indépendamment de ce premier motif. Pour chaque classe distributive, il distingue les détachements manquants ou ambigus, les devises discordantes, les montants non ajustés exacts, ceux compatibles avec un arrondi arithmétique du taux officiel à deux ou trois décimales (arrondi au plus proche, demi-vers-le-haut) et les autres écarts. Cette compatibilité est une **hypothèse**, non une règle d'arrondi documentée par EODHD : elle ne modifie aucun verdict. Le champ ajusté est diagnostiqué séparément si lui seul est exact, sans remplacer le montant non ajusté. Les dates complémentaires présentes/exactes, manquantes et divergentes sont comptées indépendamment. Aucun montant ni date privé n'est affiché. Aucun événement n'est réécrit, ni converti, ni imputé. La qualification des fractionnements et le versement effectif restent à établir.
