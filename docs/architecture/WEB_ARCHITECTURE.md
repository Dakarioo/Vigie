# Architecture de l'application web

L'application web est un client du moteur, comme la ligne de commande. Elle n'ajoute aucune règle de
détection : elle lit l'historique, demande des vérifications et transmet des décisions.

## Vue générale

```mermaid
flowchart LR
    subgraph Navigateur
        UI[Interface React]
    end
    subgraph P[Processus « vigie app »]
        G[LocalGuard] --> R[Routes FastAPI]
        G --> F[Fichiers compilés]
        R --> W[Espace de travail]
        W --> MON[Surveillance]
        W --> E[VigieEngine]
        MON --> E
        FEED[Flux de changements] --> R
    end
    UI -- "JSON, 127.0.0.1" --> G
    FEED -. "événements SSE" .-> UI
    E --> DB[(SQLite)]
    DB -. "data_version" .-> FEED
    E --> S[(Sources)]
```

Un seul processus sert l'interface, l'API et la surveillance. Rien d'autre n'est à installer : l'interface
compilée est incluse dans le paquet Python. Node.js ne sert qu'au développement.

## Côté serveur : `src/vigie_server`

| Module | Responsabilité |
| --- | --- |
| `launcher` | Réserver le port, ouvrir la base, démarrer et arrêter le serveur |
| `main` | Assembler l'API, les protections, les erreurs et l'interface compilée |
| `security` | Contrôle de chaque requête, session locale, limites de débit |
| `routes` | Traduire une requête HTTP en appel du moteur ou des lectures |
| `schemas` | Formes des réponses propres à l'API |
| `services/views` | Assembler les vues (source, protocole, surveillance) |
| `runtime/workspace` | Un moteur, sa surveillance et son flux, pour une base |
| `runtime/monitor` | Démarrer, superviser et arrêter la surveillance |
| `runtime/feed` | Prévenir les pages ouvertes d'un changement |
| `runtime/demo` | Espace de démonstration, séparé |

Le moteur ne dépend pas de ce paquet. Les indicateurs communs (taux de disponibilité, séries, journal) sont
dans `vigie.analytics`, pour que l'interface, les rapports et Python donnent les mêmes valeurs.

### API

Toutes les routes sont sous `/api/v1`. Le contrat complet est dans
[openapi.json](../../frontend/src/api/openapi.json).

| Groupe | Routes principales |
| --- | --- |
| Système | `system/health`, `system/info`, `events` |
| Surveillance | `monitoring`, `monitoring/start`, `stop`, `check-all` |
| Vue d'ensemble | `overview`, `journal` |
| Sources | `sources`, `sources/probe`, `sources/{id}` et ses actions `check`, `enable`, `disable` |
| Historique | `sources/{id}/checks`, `signals`, `report`, `checks/{id}` |
| Structures | `sources/{id}/schema`, `schema/comparison`, `schema/approve`, `volume/approve`, `mutations` |
| Incidents | `incidents`, `incidents/summary`, `incidents/{id}` et ses actions |
| Protocoles et configuration | `protocols`, `config/preview`, `config/import`, `config/export` |
| Exports | `exports/checks`, `exports/mutations`, `exports/incidents` |
| Démonstration | `demo`, `demo/start`, `reset`, `stop`, `events/{id}` |

Une erreur a toujours la même forme : `{"error": {"code", "message", "details"}}`. Les valeurs refusées ne
sont jamais répétées, car elles peuvent contenir un secret collé par erreur. La documentation interactive de
FastAPI est désactivée (elle chargerait des scripts d'un autre site), ainsi que toute sa télémétrie.

### Contrats partagés

```mermaid
flowchart LR
    M[Modèles Pydantic] --> X[scripts/export_contracts.py]
    X --> O[openapi.json]
    X --> C[contract.json : libellés, valeurs par défaut]
    O --> T[schema.d.ts]
    T --> UI[Client TypeScript]
    C --> UI
```

Les types de l'interface sont générés depuis l'API. La CI échoue si un fichier généré n'est plus à jour.

## Surveillance

La surveillance dure autant que `vigie app`. Elle démarre seulement sur demande, avec le bouton de
l'Observatoire ou l'option `--monitor`. Fermer l'onglet ne l'arrête pas, arrêter le processus l'arrête.

```mermaid
stateDiagram-v2
    [*] --> Arrêtée
    Arrêtée --> Démarrage: demande
    Démarrage --> Active
    Démarrage --> Arrêtée: base déjà surveillée
    Démarrage --> Erreur
    Active --> Arrêt: demande
    Arrêt --> Arrêtée
    Active --> Erreur: un autre processus a pris le relais
    Erreur --> Démarrage: nouvelle demande
```

Un seul planificateur travaille sur une base, quel que soit le processus. La table `monitor_sessions` porte un
index unique sur la session active. Le planificateur la renouvelle toutes les 10 secondes. Sans renouvellement
pendant 45 secondes, par exemple après un arrêt brutal, un autre peut la reprendre. `vigie watch` et
l'application s'excluent donc mutuellement, et l'interface indique quand la ligne de commande surveille déjà.

## Actualisation des pages

1. Chaque page ouvre un flux d'événements (Server-Sent Events).
2. Le serveur lit `PRAGMA data_version` chaque seconde. Cette valeur change dès qu'une autre connexion écrit,
   y compris une commande `vigie` lancée dans un terminal.
3. Il envoie un simple signal. La page relit ce qu'elle affiche, au plus toutes les 2 secondes.

Ouvrir ou actualiser une page ne déclenche jamais de vérification. Un onglet masqué ferme son flux, puis relit
tout à son retour. Après 40 secondes de silence, la page annonce la perte du lien et garde les dernières valeurs
datées. Le serveur accepte 30 flux simultanés.

## Côté interface : `frontend/src`

| Dossier | Contenu |
| --- | --- |
| `app` | Routes, espace courant, liaison avec le serveur, formats et libellés |
| `api` | Client, requêtes et contrats générés |
| `layouts`, `pages` | Cadre de l'application et un fichier par écran |
| `features` | Parties propres à un domaine : incidents, mutations, signaux, formulaires |
| `components`, `charts` | Éléments réutilisables et graphiques SVG |
| `styles` | Variables de l'identité et feuilles CSS |

- L'état du serveur est géré par TanStack Query. Il n'y a pas d'autre magasin de données.
- Les filtres et la période sont dans l'adresse : une vue se recharge et se partage entre onglets.
- Chaque page est chargée à la demande.
- Les heures sont affichées en UTC, comme dans la base et les exports.
- La page Méthodologie affiche [METHODOLOGY.md](../../METHODOLOGY.md), inclus à la compilation.

### Graphiques

Les graphiques sont des composants SVG du projet, sans bibliothèque. Une période non observée est hachurée, la
courbe s'interrompt et le taux l'exclut. Chaque graphique propose un tableau des mêmes valeurs. L'Horizon de
l'Observatoire place les sources par ordre alphabétique : leur position n'indique ni un lieu ni une distance, et
la page le précise.

## Démonstration locale

La démonstration locale utilise le vrai moteur sur six sources simulées, avec sa base, son dossier temporaire et son
serveur HTTP. Elle possède ses propres adresses (`/demo/…` et `/api/demo/v1/…`) : l'espace est choisi une fois par
page chargée, ce qui empêche de mélanger les données.

Les deux heures visibles à l'ouverture sont rejouées. Chaque vérification est réellement effectuée par le moteur,
avec une horloge décalée. Le bandeau de l'interface l'indique. Quitter la démonstration supprime ses données.

Seul le moteur de la démonstration peut contacter `127.0.0.1`, uniquement sur le port de son serveur. Le moteur
principal garde toutes ses protections.

## Protections

`LocalGuard` contrôle chaque requête avant les routes : hôte local, origine, session et taille. Les règles et les
risques restants sont décrits dans [SECURITY.md](../../SECURITY.md#application-web-locale).

## Choix techniques

| Choix | Raison |
| --- | --- |
| Serveur et surveillance dans un même processus | Un seul programme à lancer et à arrêter |
| Écoute sur `127.0.0.1`, sans option pour l'élargir | Vigie n'a pas de comptes : l'exposer donnerait accès à tout |
| Jeton de session renouvelé à chaque démarrage | Un serveur local reste accessible aux autres programmes de la machine |
| Server-Sent Events | Le flux ne va que du serveur vers la page et le navigateur sait le lire |
| `PRAGMA data_version` | Détecter aussi les écritures d'un autre processus, sans relire les tables |
| Interface compilée versionnée | `pip install` depuis GitHub fonctionne sans Node.js. La CI vérifie qu'elle est à jour |
| CSS simple avec les variables de l'identité | Une seule source pour les couleurs, aucune bibliothèque de composants à adapter |
| Graphiques internes | Hachures, interruptions et tableaux associés sans contourner une bibliothèque |

## Deux distributions, une interface

GitHub Pages n'exécute pas Python. La démonstration en ligne est donc la même application React, dont les requêtes
lisent des fichiers calculés à l'avance par le moteur.

```mermaid
flowchart TB
    UI[Pages et composants React] --> C[src/api/client.ts]
    C -- "VITE_APP_MODE=local" --> L[api/local.ts]
    C -- "VITE_APP_MODE=demo" --> D[api/demo/provider.ts]
    L --> A[Serveur vigie app]
    A --> E[Moteur et SQLite]
    D --> J[Fichiers JSON du site]
    G[scripts/generate_demo_data.py] -- "vrai moteur, vraie API" --> J
```

| | Version locale | Démonstration en ligne |
| --- | --- | --- |
| Construction | `npm run build` | `npm run build:demo` |
| Dossier | `src/vigie_server/static` | `frontend/dist-demo` |
| Données | API du serveur local | 12 états enregistrés, 109 fichiers |
| Adresses | `/observatoire` | `/Vigie/#/observatoire`, l'état dans `?scenario=` |
| Actualisation | Flux d'événements | Aucune, les heures sont celles des enregistrements |
| Écriture | Oui | Refusée, avec un lien vers l'installation |

- **Un seul point de choix.** `send()` envoie la requête au serveur ou aux enregistrements. Les pages ne connaissent
  pas la différence, sauf pour les textes et les boutons propres à un mode. Le code de l'autre mode est retiré à la
  compilation.
- **Aucun calcul métier dans le navigateur.** Les états, les taux, les percentiles, les ordres de tri et les lignes CSV
  viennent de l'API. La démonstration ne fait que filtrer, paginer et assembler.
- **Parité vérifiée.** Le générateur enregistre aussi 117 réponses de référence. Les tests exigent que la démonstration
  donne exactement les mêmes.
- **Scénarios indépendants.** Chaque état prolonge une copie du même historique et a ses propres fichiers. Les réponses
  identiques ne sont stockées qu'une fois. Une suite, comme l'acquittement d'un incident, est un autre état enregistré.
- **Exports marqués.** Leur nom commence par `vigie-demonstration` et leur contenu indique sa provenance.

La publication est décrite dans [GITHUB_PAGES.md](../deployment/GITHUB_PAGES.md).

## Voir aussi

- [Architecture du moteur](README.md)
- [Intégration de l'identité visuelle](../design/IDENTITY_INTEGRATION.md)
- [Mesures de performance](../benchmarks.md#application-web)
