# Contribuer

Les signalements et les propositions passent par les
[tickets GitHub](https://github.com/Dakarioo/Vigie/issues). Pour une vulnérabilité, suivez plutôt
[SECURITY.md](SECURITY.md).

## Préparer l'environnement

Python 3.12 ou plus récent et [uv](https://docs.astral.sh/uv/) sont nécessaires.

```shell
git clone https://github.com/Dakarioo/Vigie.git
cd Vigie
uv sync
```

L'interface demande aussi [Node.js](https://nodejs.org/) 22.22 ou plus récent :

```shell
cd frontend
npm ci
```

## Développer l'interface

`scripts/start-dev.sh`, ou `scripts/start-dev.ps1` sous Windows, lance le serveur et l'interface rechargée à
chaque modification. Ouvrez l'adresse affichée par Vigie. Les options sont transmises à `vigie app`, par exemple
`--demo`. Avec un autre port que 8710, indiquez aussi l'adresse du serveur dans `VIGIE_SERVER`.

L'interface livrée est compilée dans `src/vigie_server/static` et versionnée. Après une modification de
`frontend/` ou de `METHODOLOGY.md`, lancez `npm run build` et ajoutez le résultat au commit.

La même interface existe en deux versions, choisies à la compilation par `VITE_APP_MODE` :

| Commande | Données | Résultat |
| --- | --- | --- |
| `npm run build` | Serveur local | `src/vigie_server/static`, versionné et inclus dans le paquet |
| `npm run build:demo` | Fichiers enregistrés | `frontend/dist-demo`, jamais versionné, publié sur GitHub Pages |

Les fichiers enregistrés se créent avec `uv run python scripts/generate_demo_data.py`, à la racine. Cette commande est
nécessaire avant `npm test`, `npm run build:demo` et `npm run dev:demo`. Voir la
[démonstration en ligne](docs/deployment/GITHUB_PAGES.md).

Après une modification de l'API :

```shell
uv run python scripts/export_contracts.py     # contrat et libellés
uv run python scripts/record_fixtures.py      # réponses utilisées par les tests de l'interface
cd frontend && npm run contracts              # types TypeScript
```

## Vérifier une modification

```shell
uv run ruff check .
uv run ruff format .
uv run pytest --cov
```

Dans `frontend/` :

```shell
npm run lint
npm run format:check
npm run typecheck
npm run test:coverage
npx playwright install chromium   # une seule fois
npm run e2e                       # application locale
npm run build:demo
npm run e2e:demo                  # démonstration en ligne
```

Les parcours `e2e` ouvrent l'application compilée, avec le vrai serveur et le vrai moteur, sur une source simulée.
Les parcours `e2e:demo` ouvrent le site statique, servi comme par GitHub Pages.

La CI exécute ces contrôles sous Linux et Windows et refuse une couverture inférieure à 85 % pour Python, et à 85 % des lignes pour l'interface. macOS n'en fait
pas partie : un retour d'exécution des tests sur ce système est bienvenu.

## Conventions

- Code, commentaires et messages de commit en anglais ; messages affichés et documentation en
  français.
- Une règle de détection se documente dans [METHODOLOGY.md](METHODOLOGY.md) et se teste avec au moins
  un cas qui doit alerter et un cas qui ne doit pas alerter.
- Les tests n'appellent aucun service externe. Le serveur de démonstration (`vigie.demo.server`)
  simule les réponses, une horloge contrôlée simule le temps.
- Les protections réseau ne se désactivent pas pour faire passer un test.

## Publier une version

1. Mettre à jour `src/vigie/__init__.py`, `frontend/package.json`, [CHANGELOG.md](CHANGELOG.md) et créer
   `docs/releases/vX.Y.Z.md`.
2. Vérifier que la CI du commit est verte.
3. Pousser le tag `vX.Y.Z`. Le workflow « Version » construit le paquet, l'essaie dans un environnement vierge et crée la
   version sur GitHub. Il ne remplace jamais une version existante et n'envoie rien à PyPI.

## Modifier le schéma de la base

Les migrations sont incluses dans le paquet, pour qu'une installation existante se mette à jour
seule.

1. Modifiez `src/vigie/storage/tables.py`.
2. Générez la migration à partir d'une base de développement à jour :

   ```shell
   export VIGIE_DATABASE=dev.db   # PowerShell : $env:VIGIE_DATABASE = "dev.db"
   uv run alembic upgrade head
   uv run alembic revision --autogenerate -m "describe the change"
   ```

3. Relisez le fichier généré, puis lancez les tests : l'un d'eux compare le modèle aux migrations.
