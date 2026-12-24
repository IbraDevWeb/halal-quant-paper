# Chantier 11 — Contre-test ponctuel World Islamic, ligne USD à Londres

Documentation vérifiée le 24/12/2026. Aucune requête authentifiée effectuée lors du développement.

## Objectif

La ligne suivie par le laboratoire reste IUSD sur Xetra (EUR), ISIN IE00B27YCN58. Une divergence de distributions doit être expliquée avant leur qualification. L'émetteur [iShares, fiche World Islamic, rubrique Listings](https://www.ishares.com/uk/individual/en/products/251394/ishares-msci-world-islamic-ucits-etf) documente également ISDW (USD) sur London Stock Exchange pour la même part. Une cotation en GBP (ISWD) n'est pas la même ligne.

Le contrôle documentaire [CHANTIER_10_RAPPROCHEMENT_ETF.md](CHANTIER_10_RAPPROCHEMENT_ETF.md) a deux annonces 2026 pour la part USD de distribution. On compare donc les données de l'autre ligne à ces mêmes annonces, et non à une conversion inventée. La source EODHD est commune : ce n'est pas un contrôle indépendant des données du fournisseur. Si Londres concorde et Xetra diverge, cela localise l'écart aux réponses de la ligne Xetra observées, mais ne permet pas de trancher la cause (convention de devise, conversion, source, ajustement ou autre).

## Procédure option 13

- Un dernier historique Xetra concordant et la dernière archive de distributions correspondante doivent présenter une divergence non ajustée et couvrir les deux références. On réutilise leur fenêtre sans refaire la collecte historique ni les événements Xetra.
- [EODHD, quotas et coûts](https://eodhd.com/financial-apis/api-limits) : 1 appel par recherche et 1 appel par distribution ; [offre gratuite](https://eodhd.com/help/plans) : 20 appels/jour, profondeur d'un an. Vérifier le compte gratuit réel, les droits et au moins 2 appels gratuits encore disponibles ; aucune facturation ou option payante. Aucune relance le même jour UTC.
- Recherche EODHD par ISIN [documentation](https://eodhd.com/financial-apis/search-api-for-stocks-etfs-mutual-funds) ; vérifier exactement ISIN, symbole ISDW, place LSE, USD et type ETF, unicité. Aucune recherche secondaire automatique.
- Si identification unique, un appel [dividendes](https://eodhd.com/financial-apis/api-splits-dividends) pour ISDW.LSE, intervalle borné par les deux détachements publiés (21/05/2026 à 19/11/2026). Pas d'appel si la fenêtre n'est plus dans la profondeur gratuite d'un an. Les données doivent respecter le schéma et le calendrier londonien documenté.
- Comparaison du montant non ajusté et de sa devise aux annonces, puis dates complémentaires si présentes ; arrondis seulement diagnostiques. Seuls compteurs et codes techniques affichés ; aucune réponse ou clé conservée, aucun calcul FX ou remplacement de données. Le seul fichier créé ici est le registre privé de réservation `runtime/etf_world_crosscheck_private.sqlite`. Ne pas le publier.

La cotation alternative n'est jamais introduite dans le catalogue actif, la supervision, le simulateur ou le site public. Le résultat ne prouve pas le versement, la couverture exhaustive ni la conformité islamique. Il ne rend pas les prix exécutables et n'autorise aucun ordre réel ou simulé prospectif.
