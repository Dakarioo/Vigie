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

## Vérifier une modification

```shell
uv run ruff check .
uv run ruff format .
uv run pytest --cov
```

La CI exécute ces contrôles sous Linux et Windows et refuse une couverture inférieure à 85 %. macOS n'en fait
pas partie : un retour d'exécution des tests sur ce système est bienvenu.

## Conventions

- Code, commentaires et messages de commit en anglais ; messages affichés et documentation en
  français.
- Une règle de détection se documente dans [METHODOLOGY.md](METHODOLOGY.md) et se teste avec au moins
  un cas qui doit alerter et un cas qui ne doit pas alerter.
- Les tests n'appellent aucun service externe. Le serveur de démonstration (`vigie.demo.server`)
  simule les réponses, une horloge contrôlée simule le temps.
- Les protections réseau ne se désactivent pas pour faire passer un test.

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
