# HALAL QUANT AI — v0.7.3 · GitHub

Laboratoire de recherche quantitative islamique. **Aucun capital réel engagé, aucun courtier, aucune autorisation de trading réel ou de paper trading prospectif.** Les simulations synthétiques ne sont ni des performances réelles ni des prévisions. Le contrôle AAOIFI est une procédure de recherche, pas une certification.

## Tableau de bord web

Le site statique GitHub Pages est fourni dans `docs/index.html`. Il affiche quatre comptes fictifs (prudent, équilibré, dynamique, passif), trois scénarios, graphiques et journal synthétique, ainsi que l'état initial non qualifié de l'univers d'observation et des extraits de publications officielles datés. Aucun appel de fournisseur depuis le navigateur, aucun accès au poste, aucun secret, pas de calcul serveur.

La publication se configure dans Settings → Pages → Deploy from a branch → main → /docs. Lorsque GitHub confirme la publication, la vue web du projet est accessible à l'adresse https://ibradevweb.github.io/halal-quant-paper/ .

## Feuille de route et contrôles

Voir [FEUILLE_DE_ROUTE.md](FEUILLE_DE_ROUTE.md) pour les prochaines étapes. La CI du dépôt reconstruit la vue publique et vérifie les tests hors ligne ; aucune clé ni collecte financière, aucune publication de données locales ni transaction.

## Application locale — Windows, sans commandes

1. Cloner le dépôt une fois avec GitHub Desktop (Code → Open with GitHub Desktop).
2. Avant migration, fermer toutes les anciennes fenêtres du programme. Copier **le dossier runtime** entier de la V0.7.3 installée dans le clone, sans écraser un runtime déjà existant. Ce dossier et son registre de quotas restent ignorés par Git. Ne pas supprimer l'original.
3. En option, copier les archives documentaires locales depuis l'ancien dossier `examples` : `phase3_pilot.sqlite`, `phase3_public_evidence.json`, `phase6_readiness.json`, `phase6_annual_observations.json`, `phase6_annual_diagnostic.json`. Elles ne sont pas publiées, car les droits de republication ne sont pas établis. Une copie est uniquement destinée à l'usage personnel local déjà autorisé.
4. Double-cliquer sur `Lancer_HALAL_QUANT_AI.bat` pour ouvrir l'application locale dans le navigateur, ou `Lancer_COLLECTE_PROSPECTIVE.bat` pour la collecte volontaire. Les clés sont saisies localement et masquées.
5. Pour les mises à jour ultérieures : fermer l'application, ouvrir GitHub Desktop, Fetch origin puis Pull origin. Ne jamais commit/push runtime ou les pièces locales.

Option 6 : contrôle croisé Akinda + Halal Terminal + Zoya ; le registre de réservations repris du test initial est obligatoire. Pas de nouveau lot avant le 23 décembre 2026 à 01 h à Paris. Les réponses et clés restent éphémères. Aucune surveillance ou transaction de marché dans le site public.

**BCE sous Windows :** si la validation TLS échoue, un [correctif facultatif](CHANTIER_2_BCE.md) utilisant Truststore est disponible. Lancer `Installer_CORRECTIF_BCE.bat` (consentement demandé), puis choisir la validation native Windows lors du prochain cycle autorisé. Aucun autre fournisseur n’est modifié.

## Développement

Python 3.12+, bibliothèque standard (Truststore facultatif pour la BCE sous Windows). Le contrôleur local s'attache à 127.0.0.1 uniquement. Le repo public contient les sources, les tests, les scénarios synthétiques et les extraits SEC/BCE déjà relevés manuellement. Les fichiers d'intégration documentaire privée ne sont pas requis pour les scénarios publics ; les tests qui les nécessitent indiquent SKIP.
    
```sh
python -m dashboard.build
python -m unittest discover -v
node tests/check_dashboard.js
```

La commande de build produit `docs/index.html` uniquement à partir du bundle public, même si les archives privées sont présentes. `dashboard/supervision.html` généré localement est ignoré par Git. Voir GUIDE_COLLECTE.md pour les droits, quotas et limites.
    
Aucun workflow périodique boursier n'est activé dans cette version : les données et le filtre de conformité ne sont pas encore qualifiés. L'ancien code reste dans l'historique Git, hors de la branche courante.

## Chantiers complémentaires (22/12/2026)

- [1 — ETF](CHANTIER_1_ETF.md), [2 — BCE](CHANTIER_2_BCE.md), [3 — qualité de marché](CHANTIER_3_QUALITE.md).
- [4 — laboratoire distant](CHANTIER_4_CLOUD.md), [5 — automatisation synthétique](CHANTIER_5_AUTOMATISATION.md), [6 — tableau de bord](CHANTIER_6_TABLEAU_DE_BORD.md).
- [Exécutions GitHub Actions du laboratoire](https://github.com/IbraDevWeb/halal-quant-paper/actions/workflows/lab.yml).

Le workflow synthétique est distinct du collecteur ; il ne collecte ni ne traite de données de marché. L'option 7 du collecteur local fournit la checklist de qualification. Le numéro de protocole et le contrat du serveur demeurent V0.7.3.
