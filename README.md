<img src="frontend/src/assets/brand/logo-symbol.svg" alt="" width="72" align="right">

# Vigie

**[Découvrir la démonstration en ligne](https://dakarioo.github.io/Vigie/)**, sans installation. Ses données sont
simulées.

## Présentation

Vigie est un logiciel open source de surveillance des sources de données. Il interroge régulièrement des API et des
fichiers distants, puis signale les indisponibilités, les changements de structure, les volumes anormaux et les
données périmées. Chaque défaut devient un incident suivi de son ouverture à sa résolution.

## Origine du projet

Dans un projet Data, la fiabilité des analyses dépend aussi des sources utilisées. Une API indisponible, un
changement de structure ou des données qui ne sont plus actualisées peuvent perturber un pipeline ou un tableau de
bord. J'ai créé Vigie pour centraliser ces vérifications et suivre l'évolution des sources dans le temps.

Je l'ai développé avec l'assistance d'outils d'intelligence artificielle. [AI_USAGE.md](AI_USAGE.md) précise leur
rôle. Vigie lui-même n'utilise aucune IA.

## Fonctionnalités

- Surveillance automatisée d'API JSON, de fichiers JSON et CSV et de points d'accès HTTP.
- Mesure de la disponibilité et de la latence.
- Détection des champs ajoutés, supprimés ou dont le type change.
- Contrôle du volume et de la fraîcheur des données.
- Historique local des vérifications, avec les périodes non observées.
- Incidents regroupés, acquittables et résolus quand le défaut disparaît.
- Protocoles de surveillance réglables, par source ou partagés.
- Exports JSON et CSV, rapports Markdown.

## Modules

| Module | Contenu |
| --- | --- |
| Observatoire | Vue générale de la surveillance |
| Sources | Configuration et suivi des sources |
| Signaux | Disponibilité, latence, volume et fraîcheur |
| Mutations | Comparaison des structures |
| Incidents | Historique et gestion des incidents |
| Protocoles | Règles et seuils de surveillance |

![L'Observatoire de Vigie, sur des sources simulées](docs/screenshots/observatory.png)

D'autres captures sont dans [docs/screenshots](docs/screenshots/).

## Utilisation

- **En ligne** : une démonstration interactive. Ses sources sont simulées et ses résultats ont été calculés à
  l'avance par le moteur Python. Elle ne surveille rien en direct.
- **En local** : la surveillance complète de vos propres sources, avec le moteur Python et un historique SQLite.

## Installation

Python 3.12 ou plus récent et Git sont nécessaires, Node.js ne l'est pas. Vigie est testé sous Linux et Windows, pas
sous macOS.

```shell
pip install git+https://github.com/Dakarioo/Vigie.git
vigie app
```

L'application s'ouvre sur `http://127.0.0.1:8710` et s'arrête avec Ctrl+C. `vigie app --demo` l'ouvre sur six sources
simulées, sans Internet. Les mêmes fonctions existent en ligne de commande :

```shell
vigie sources add --name "Départements" --url https://geo.api.gouv.fr/departements --interval 1d
vigie check departements
vigie watch
```

`vigie --help` donne la liste des commandes et [docs/configuration.md](docs/configuration.md) celle des réglages. Vigie
n'est pas publié sur PyPI : le paquet nommé `vigie` qui s'y trouve est un autre projet.

## Technologies

Le moteur utilise Python, HTTPX, APScheduler, SQLite et SQLAlchemy. L'application web repose sur FastAPI, React,
TypeScript et Vite.

```text
src/vigie/         Moteur de surveillance et ligne de commande
src/vigie_server/  Serveur web local et interface compilée
frontend/          Application React, versions locale et en ligne
tests/             Tests automatisés
scripts/           Génération de la démonstration, contrôles et mesures
docs/              Documentation et captures
```

## Méthodologie et limites

Les règles d'alerte et leurs définitions sont dans [METHODOLOGY.md](METHODOLOGY.md).

- La disponibilité est mesurée par sondage, à la fréquence choisie. Entre deux vérifications, rien n'est connu.
- Une période sans surveillance n'est comptée ni comme un succès ni comme un échec.
- Les mutations concernent la structure des réponses reçues, pas l'exactitude des valeurs.
- La surveillance s'arrête avec le logiciel et aucune notification n'est envoyée.
- Les adresses locales et les réseaux privés sont refusés, par sécurité.

L'historique reste sur votre machine, sans télémétrie. Le modèle de menace est décrit dans [SECURITY.md](SECURITY.md).

## Développement et licence

Vigie est un projet d'Antonin Cavory-Dupuis. Voir [CONTRIBUTING.md](CONTRIBUTING.md), la [feuille de route](ROADMAP.md)
et l'architecture du [moteur](docs/architecture/README.md) et de l'[application](docs/architecture/WEB_ARCHITECTURE.md).

Le logiciel est sous licence [MIT](LICENSE). Les illustrations, générées par IA, sont sous licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fr) et les droits du logo sont réservés. Les
conditions de chaque ressource, polices comprises, sont dans [ASSET_LICENSES.md](docs/design/ASSET_LICENSES.md).
