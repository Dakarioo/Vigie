# Architecture

Vigie est une bibliothèque Python. La ligne de commande et l'[application web](WEB_ARCHITECTURE.md) en sont les
clients. Le moteur ne dépend ni de l'affichage, ni du planificateur.

## Vue générale

```mermaid
flowchart TB
    subgraph Clients
        CLI[cli]
        WEB[vigie_server]
        SCH[scheduling]
        LIB[Code Python]
    end
    CLI --> ENG[engine]
    WEB --> ENG
    WEB --> SCH
    SCH --> ENG
    LIB --> ENG
    ENG --> REG[sources : registre]
    ENG --> COL[collectors : HTTP, JSON, CSV]
    COL --> SEC[security : adresses, secrets]
    ENG --> CHK[checks : règles]
    CHK --> MUT[mutations : comparaison]
    ENG --> INC[incidents : cycle de vie]
    REG --> STO[storage : SQLite, migrations]
    ENG --> STO
    INC --> STO
    CLI --> ANA[analytics et reporting]
    WEB --> ANA
    ANA --> STO
```

| Module | Responsabilité |
| --- | --- |
| `engine` | Orchestre une vérification de bout en bout, dans une transaction |
| `collectors` | Échange HTTP, tentatives, limites, décodage et extraction de la structure |
| `security` | Validation des URL, contrôle des adresses IP, références de secrets |
| `checks` | Une fonction par contrôle : une observation en entrée, un constat en sortie |
| `mutations` | Empreintes et comparaison de deux structures |
| `incidents` | Décision pure (`lifecycle`) et application en base (`manager`) |
| `sources`, `protocols`, `config` | Sources enregistrées, protocoles, lecture du YAML |
| `scheduling` | Service de surveillance continue |
| `analytics`, `reporting` | Indicateurs, rapports et exports, en lecture seule |
| `storage` | Tables, requêtes et migrations |
| `demo` | Serveur local de sources simulées |

Les contrôles, la comparaison de structures et la décision d'incident sont des fonctions sans accès au
réseau ni à la base. Elles se testent donc sans simulation.

## Cycle d'une vérification

```mermaid
sequenceDiagram
    participant A as Appelant
    participant E as Moteur
    participant D as SQLite
    participant S as Source
    A->>E: check_source(id)
    E->>D: Réserver la source (transaction 1)
    alt déjà en cours ou reportée
        E-->>A: Non réalisée
    end
    E->>S: Requête conditionnelle, tentatives si erreur temporaire
    S-->>E: Réponse, ou 304
    Note over E: Décodage et structure, hors boucle asynchrone
    E->>D: Contrôles, mutations, incidents, mesures (transaction 2)
    E-->>A: CheckResult
```

La première transaction est courte et aucune n'est ouverte pendant l'attente réseau. La seconde enregistre
tout ou rien : un arrêt brutal ne laisse jamais un résultat sans ses incidents.

La réservation possède une échéance, calculée d'après la durée maximale d'une vérification. Elle empêche
deux processus de vérifier la même source en même temps et expire seule si l'un d'eux disparaît.

## Cycle de vie d'un incident

```mermaid
stateDiagram-v2
    [*] --> Surveille: premier échec
    Surveille --> [*]: succès
    Surveille --> Ouvert: seuil d'échecs atteint
    Ouvert --> Ouvert: défaut encore observé
    Ouvert --> Acquitte: acquittement
    Acquitte --> Acquitte: défaut encore observé
    Acquitte --> Ouvert: aggravation
    Ouvert --> Resolu: succès, approbation ou clôture
    Acquitte --> Resolu: succès, approbation ou clôture
    Resolu --> [*]
```

« Surveille » n'est pas un incident visible : ce sont les compteurs de `rule_states`. Une récidive après
résolution crée un nouvel incident.

## Modèle relationnel

```mermaid
erDiagram
    protocols ||--o{ sources : "est appliqué à"
    sources ||--o| source_states : "mémoire de travail"
    sources ||--o{ check_runs : "vérifications"
    sources ||--o{ schema_versions : "structures observées"
    sources ||--o{ schema_baselines : "références"
    sources ||--o{ schema_changes : "mutations"
    sources ||--o{ incidents : "incidents"
    sources ||--o{ rule_states : "compteurs"
    sources ||--o{ monitoring_gaps : "périodes non observées"
    check_runs ||--o{ metrics : "mesures"
    check_runs }o--o| schema_versions : "structure"
    check_runs ||--o{ schema_changes : "constatées par"
    incidents ||--o{ incident_events : "événements"
```

La table `monitor_sessions`, indépendante des sources, garantit qu'un seul planificateur travaille sur la base.

- Les dates sont en UTC. Une date sans fuseau est refusée à l'écriture.
- Supprimer une source supprime tout son historique.
- Trois index uniques partiels garantissent une seule référence active par source, un seul écart actif et
  un seul incident actif par défaut.
- Les listes de constats et de tentatives sont stockées en JSON : elles se lisent toujours avec leur
  vérification. Les mesures ont leur propre table, car elles s'agrègent.
- La durée de conservation ne supprime ni les références, ni la dernière structure, ni les incidents
  ouverts.

## Planification

```mermaid
flowchart TB
    D[Démarrage] --> L{Échéance de chaque source}
    L -- à venir --> G[Garder l'horaire prévu]
    L -- dépassée --> U[Une seule vérification, départs étalés sur 30 s]
    G --> T[Vérification à l'échéance]
    U --> T
    T --> C{Déjà en cours ?}
    C -- oui --> I[Passage ignoré et journalisé]
    C -- non --> V[Limite globale, puis limite par hôte]
    V --> T
    R[Toutes les 30 s] --> M[Relire les sources en base]
    M --> L
```

APScheduler décide seulement du moment. L'état est dans la base, ce qui évite de maintenir deux vérités :
un redémarrage repart de la dernière vérification de chaque source.

Les vérifications manquées ne sont pas rejouées : interroger dix fois une source maintenant ne dit rien des
dix heures passées. La période manquée est enregistrée comme telle.

À l'arrêt, les vérifications en cours ont 10 secondes pour finir, puis sont interrompues et enregistrées
comme non réalisées. Un second Ctrl+C interrompt immédiatement.

## Choix techniques

| Choix | Raison |
| --- | --- |
| Transport HTTPX réduit, construit sur `httpcore` | Contrôler l'adresse IP au moment de la connexion. Un contrôle préalable laisserait une faille de type DNS rebinding |
| Redirections suivies manuellement | Vérifier chaque destination et retirer les en-têtes d'une autre origine |
| SQLite en mode WAL | Consulter l'historique pendant que le service écrit, sans serveur à installer |
| Transactions d'écriture ouvertes en mode immédiat | Attendre son tour au début plutôt qu'échouer au milieu |
| Accès à la base dans des fils d'exécution, écritures en série | Ne pas bloquer les requêtes en cours. SQLite n'admet qu'un écrivain |
| Migrations Alembic dans le paquet | Une installation par `pip` met sa base à jour seule |
| APScheduler 3 | La version 4 est encore une préversion |
| Seules les valeurs explicites sont enregistrées | Une source hérite des évolutions de son protocole |
| Nom de distribution `vigie-data` | Le nom `vigie` est pris sur PyPI par un projet sans rapport |

WAL suppose un disque local : la base ne doit pas être placée sur un partage réseau.

Les mesures de performance sont dans [benchmarks.md](../benchmarks.md).
