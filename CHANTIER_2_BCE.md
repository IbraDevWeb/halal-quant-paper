# Chantier 2 — adaptateur BCE
22 décembre 2026.

- Documentation [BCE — Data API](https://data.ecb.europa.eu/help/api/data), [formats CSV](https://data.ecb.europa.eu/help/download-data-refreshable-excel), [taux de référence et XML](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html).
- Le format CSV SDMX explicite utilise désormais le type Accept documenté. Le menu local propose aussi le flux XML officiel, choisi avant la requête.
- Les deux parseurs sont stricts, la provenance est enregistrée, et une seule tentative BCE par jour UTC reste autorisée : pas de contournement en changeant de format. Pas de redirection ni de nouvelle requête automatique en cas d'erreur. Le diagnostic HTTP 406/415 est explicite.
- L'échec historique n'a pas une cause établie. La réussite réseau reste à vérifier sur la machine utilisateur lors d'un prochain cycle autorisé. Les tests simulent les deux transports hors ligne ; un taux de référence ne devient pas un taux d'exécution.

## Correctif du 23 décembre 2026 : validation TLS native Windows

Un test local a reproduit une erreur de validation de la chaîne de certificats dans `urllib`, alors que le navigateur a téléchargé le XML. La cause exacte (chaîne intermédiaire, magasin de confiance, configuration réseau) n'est pas encore établie.

- Sous Windows, fermer le collecteur, mettre à jour le clone, puis double-cliquer sur `Installer_CORRECTIF_BCE.bat`. L'installation facultative demande un consentement et installe uniquement Truststore 0.10.5 depuis PyPI, avec l'empreinte du wheel publiée par PyPI ; aucune collecte BCE n'est déclenchée.
- Au prochain cycle autorisé, choisir XML puis répondre oui à « validation native des certificats Windows ». Si le paquet est absent, le collecteur affiche un rappel et conserve la validation standard. Aucun changement de TLS pour SEC/Twelve Data, aucune injection globale dans `ssl`.
- La chaîne et le nom d'hôte restent strictement vérifiés. Aucune désactivation de TLS, aucune redirection, aucune tentative supplémentaire dans la base le même jour UTC. Une erreur de certificat devient `TLS_CERTIFICATE_VERIFY_FAILED` ; les anciennes captures restent inchangées.
- [Documentation Truststore](https://truststore.readthedocs.io/en/latest/) ; [version et empreinte PyPI](https://pypi.org/project/truststore/0.10.5/). Le correctif est testé avec des doubles hors ligne ; succès réseau sous Windows à confirmer. Si le diagnostic persiste, conserver le blocage.
