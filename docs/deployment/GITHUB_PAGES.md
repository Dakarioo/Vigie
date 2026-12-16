# Démonstration sur GitHub Pages

Adresse : <https://dakarioo.github.io/Vigie/>

La démonstration est un site statique : la même interface que `vigie app`, avec des réponses enregistrées à la place du
serveur. Le moteur Python calcule ces réponses pendant la construction. Aucun code Python ne s'exécute en ligne et
aucune source n'est surveillée.

## Activer la publication

Déjà fait sur ce dépôt le 16 décembre 2026. Ces étapes servent à une copie du projet ou après un retrait du site. Elles
reviennent au propriétaire du dépôt, car le jeton d'un workflow n'a pas le droit de les faire.

1. Ouvrir [Settings > Pages](https://github.com/Dakarioo/Vigie/settings/pages).
2. Dans « Build and deployment », choisir la source **GitHub Actions**.
3. Ouvrir [le workflow](https://github.com/Dakarioo/Vigie/actions/workflows/deploy-pages.yml), puis
   **Run workflow** sur `main`.

Une fois le site publié, chaque modification de `main` qui touche l'interface, le moteur ou les scénarios le met à
jour. Avant cela, ces modifications sont seulement construites et testées.

## Ce que fait le workflow

[deploy-pages.yml](../../.github/workflows/deploy-pages.yml) comporte trois étapes. Une erreur arrête les suivantes.

| Étape | Contenu | Droits |
| --- | --- | --- |
| Générer, construire et tester | Scénarios, contrôles, tests, construction, parcours dans un navigateur | Lecture du dépôt |
| Publier | Envoi du site déjà contrôlé | `pages: write`, `id-token: write` |
| Vérifier le site publié | Attente de la nouvelle version, puis les mêmes parcours sur l'adresse publique | Lecture du dépôt |

Il ne s'exécute pas selon un calendrier et n'interroge aucune API publique.

## Construire le site sur son ordinateur

```shell
uv run python scripts/generate_demo_data.py    # environ 35 secondes
cd frontend
npm ci
npm run build:demo
uv run python ../scripts/check_demo_build.py
node ../scripts/serve_demo.mjs                 # http://127.0.0.1:8780/Vigie/
```

`serve_demo.mjs` reproduit ce qui compte dans GitHub Pages : le sous-dossier `/Vigie/`, les noms sensibles à la casse et
les vraies erreurs 404.

```shell
npm run e2e:demo                                                  # site construit
DEMO_URL=https://dakarioo.github.io/Vigie/ npm run e2e:demo       # site publié
```

## Scénarios

Douze états sont enregistrés. Sept servent de point de départ et les autres sont leurs suites.

| Scénario | Ce qu'il montre | Suites enregistrées |
| --- | --- | --- |
| Horizon stable | Six sources conformes, un incident passé | |
| Mutation de schéma | Un prix devient un texte, un champ apparaît | Acquitter, approuver ou rétablir |
| Source indisponible | Trois échecs consécutifs, incident critique | Rétablir |
| Baisse de volumétrie | Volume réduit par rapport à la référence | Rétablir |
| Ralentissement | Latence au-delà du seuil | Rétablir |
| Retour à la normale | Un incident ouvert puis résolu | |
| Période non observée | Surveillance interrompue, ni succès ni échec | |

Chaque état prolonge une copie du même historique. Le générateur refuse d'écrire un scénario dont les incidents, les
mutations ou les disponibilités ne sont pas ceux attendus.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| L'étape « Publier » est ignorée | Pages n'a encore rien publié : lancer le workflow à la main |
| « Publier » échoue avec une erreur 404 | Pages n'est pas activé, ou sa source n'est pas GitHub Actions |
| « Vérifier » attend l'ancienne version | Cache de GitHub, de l'ordre de dix minutes : relancer cette étape |
| Page blanche | Site construit sans `npm run build:demo`, donc pour une autre adresse |

Pour retirer le site : **Settings > Pages > Unpublish site**.

## Confidentialité

Vigie n'ajoute au site ni cookie, ni stockage, ni mesure d'audience. Aucune requête ne sort de
`dakarioo.github.io`. [GitHub indique](https://docs.github.com/fr/pages/getting-started-with-github-pages/what-is-github-pages)
enregistrer l'adresse IP des visiteurs à des fins de sécurité.

GitHub Pages ne permet pas de choisir ses en-têtes HTTP. La politique de contenu est donc inscrite dans la page, sans
protection contre son intégration dans un autre site : la démonstration n'a ni compte ni action à détourner.

## Présentation du dépôt

Ces réglages se font aussi à la main, depuis la [page du dépôt](https://github.com/Dakarioo/Vigie) (roue dentée « About »)
et dans Settings > General > Social preview.

| Réglage | Valeur |
| --- | --- |
| Description | Logiciel open source de surveillance des sources de données, de détection des mutations et de gestion des incidents. |
| Website | `https://dakarioo.github.io/Vigie/` |
| Topics | `data-observability` `data-engineering` `api-monitoring` `data-quality` `schema-drift` `monitoring` `incident-management` `python` `fastapi` `react` `sqlite` `open-source` |
| Social preview | [social-preview.jpg](social-preview.jpg) (195 Ko). L'original dépasse la limite de 1 Mo |
