# Vigie

**Gardez un œil sur vos données.**

Vigie surveille les sources de données dont dépendent vos traitements : API JSON, fichiers CSV et JSON,
points d'accès HTTP. Il signale qu'une source ne répond plus, mais aussi qu'elle répond avec un champ en
moins, un type différent, quatre fois moins de lignes ou des données périmées.

## Le problème

Une API peut répondre 200 en 50 ms et casser un pipeline : le champ `price` est devenu un texte, la liste
est passée de 20 à 5 produits, le fichier n'est plus mis à jour depuis trois jours. Une surveillance HTTP
classique ne voit rien. Vigie compare chaque réponse à une structure et à un volume de référence, puis
explique l'écart.

Extrait condensé de la sortie de `vigie demo run` :

```text
Catalogue simulé  Disponible  HTTP 200, 3 ms, structure modifiée
  Disponibilité  Conforme       Source disponible.
  Structure      Anomalie       2 écart(s) avec la référence, dont 1 à traiter.
  Volumétrie     Conforme       20 enregistrements reçus (+0,0 % par rapport à la référence).

  $.products[].price     Élevée  Le type de $.products[].price passe de nombre à texte.
  $.products[].currency  Faible  Champ $.products[].currency : première apparition, de type texte.

  Incident 1 ouverture : Type modifié : $.products[].price
```

## Fonctionnalités

- **Disponibilité et latence**, avec tentatives, respect de `Retry-After` et percentiles.
- **Mutations de schéma** JSON et CSV : champs ajoutés ou supprimés, types, valeurs nulles, renommages
  probables. La structure de référence ne change que si vous l'approuvez.
- **Volume, fraîcheur et contenu**, avec des seuils réglables par source.
- **Incidents** dédupliqués, acquittables, résolus quand le défaut disparaît.
- **Surveillance continue** qui reprend après une interruption et signale les périodes non observées.
- **Historique local** dans SQLite, rapports Markdown, exports JSON et CSV.

L'interface est une ligne de commande. Le moteur s'utilise aussi
[depuis Python](examples/use_as_library.py).

## Installation

Python 3.12 ou plus récent est nécessaire. Vigie est testé sous Linux et Windows. Il n'a pas été testé sous
macOS.

```shell
pip install git+https://github.com/Dakarioo/Vigie.git
vigie demo run
```

La démonstration fonctionne sans Internet, sur des sources simulées. Vigie n'est pas publié sur PyPI : le
paquet nommé `vigie` qui s'y trouve est un autre projet.

## Premiers pas

```shell
vigie init
vigie sources add --name "Départements" --url https://geo.api.gouv.fr/departements --interval 1d
vigie check departements
vigie watch
```

Les sources peuvent aussi être décrites dans un fichier YAML, importé par `vigie config import` :

```yaml
version: 1
sources:
  - name: Catalogue produits
    url: https://api.example.org/v1/products
    format: json
    protocol: complet
    interval_seconds: 15m
    headers:
      Authorization: Bearer ${CATALOGUE_TOKEN} # variable d'environnement
    parsing:
      records_path: $.items
    checks:
      volume:
        min_records: 100
        max_decrease_percent: 30
```

Toutes les options sont décrites dans [docs/configuration.md](docs/configuration.md). Le dossier
[examples/](examples/) contient des sources simulées et des sources publiques, désactivées par défaut.

## Commandes principales

| Commande | Rôle |
| --- | --- |
| `vigie check ID` ou `--all` | Vérifier maintenant. Code de sortie 1 en cas d'anomalie |
| `vigie watch` | Surveiller en continu jusqu'à Ctrl+C |
| `vigie status` | Dernier état de chaque source |
| `vigie history ID --period 7d --by day` | Disponibilité, latence, volume |
| `vigie schemas diff ID` | Écarts avec la structure de référence |
| `vigie schemas approve ID` | Accepter la nouvelle structure |
| `vigie incidents list` | Incidents actifs |
| `vigie report ID -o rapport.md` | Rapport Markdown |
| `vigie export --format csv --dataset metrics` | Export des données |

`vigie --help` et `vigie COMMANDE --help` donnent la liste complète.

## Fonctionnement

```mermaid
flowchart LR
    C[Ligne de commande] --> M[Moteur]
    P[Planificateur] --> M
    M --> H[Collecte HTTP protégée]
    H --> S[(Sources)]
    M --> R[Contrôles et mutations]
    R --> I[Incidents]
    R --> B[(SQLite)]
    I --> B
```

L'architecture est détaillée dans [docs/architecture](docs/architecture/README.md). Les définitions, les
règles d'alerte et leurs limites sont dans la [méthodologie](METHODOLOGY.md).

## Confidentialité

Tout reste sur votre machine, sans télémétrie. Les réponses des sources ne sont pas conservées : seuls les
mesures, les noms et types de champs et des empreintes le sont. Les secrets restent dans des variables
d'environnement. Le modèle de menace est décrit dans [SECURITY.md](SECURITY.md).

## Limites

- Les adresses locales et privées sont refusées, donc les API internes ne peuvent pas être surveillées.
- Seule la réponse reçue est analysée : Vigie ne parcourt pas les pages d'une API.
- Aucune notification n'est envoyée. Le code de sortie et les exports permettent d'en brancher une.
- La surveillance s'arrête avec le processus `vigie watch`. Un seul suffit par base.
- Une structure identique ne garantit pas des valeurs exactes.

## Projet

Vigie est un projet open source d'Antonin Cavory-Dupuis. La suite est décrite dans la
[feuille de route](ROADMAP.md) et les contributions dans [CONTRIBUTING.md](CONTRIBUTING.md).

Le code et la documentation ont été largement produits avec l'assistance d'une IA.
[AI_USAGE.md](AI_USAGE.md) précise la répartition des rôles et ce qui a été vérifié.

Licence [MIT](LICENSE).
