# Chantier 4 — laboratoire Python distant
22 décembre 2026.

GitHub Actions exécute les 3 scénarios figés (base, frais doublés, crise) et leurs 4 profils (prudent, équilibré, dynamique, passif) sans PC allumé. Le moteur vérifie chaque résultat par comparaison à sa référence figée et rejoue les écritures. La base SQLite temporaire est détruite à la fin ; les journaux publics contiennent uniquement mode, empreintes des résultats fictifs et compteurs de sécurité. Ni secret, ni résultat d'API, ni données personnelles, ni courtier, ni publication d'artefact.

[GitHub, facturation et usage](https://docs.github.com/en/actions/concepts/billing-and-usage) : les runners standard des dépôts publics sont gratuits (consulté le 22/12/2026). Runner Ubuntu standard, aucun service payant ou abonnement ajouté. Ce n'est pas un serveur permanent ni une base persistante : la consultation Pages est statique et les collectes réelles demeurent locales en attendant de vérifier droits des fournisseurs et stockage sécurisé.

Le workflow est déclenchable manuellement dans GitHub > Actions. Les tests de la version courante s'exécutent aussi au push pertinent. Aucune API fournisseur n'est appelée.
