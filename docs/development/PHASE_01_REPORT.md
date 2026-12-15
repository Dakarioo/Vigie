# Rapport de la phase 01 : fondations et moteur de surveillance

Rapport établi le 15 décembre 2026. Les chiffres proviennent d'exécutions réelles, sur la machine décrite en
section 19 sauf mention contraire.

## 1. Résumé exécutif

Le moteur de Vigie est fonctionnel. Il surveille des API JSON, des fichiers CSV et JSON et des points d'accès
HTTP, détecte les mutations de structure, les anomalies de volume, de fraîcheur et de contenu, gère des
incidents et conserve l'historique dans SQLite. Il s'utilise en ligne de commande ou comme bibliothèque Python.

307 tests réussissent avec une couverture de 96 %. Le paquet s'installe dans un environnement vierge. Quatre
sources publiques réelles ont été vérifiées avec succès. Aucune relecture humaine ni surveillance de longue
durée n'a encore eu lieu.

## 2. Objectifs initiaux

Construire un moteur fiable, explicable, reproductible et indépendant de toute interface, qui ne se limite pas
à une surveillance HTTP : la structure, le volume et l'actualisation des données comptent autant que le statut
de la réponse. La sécurité réseau et la qualité de l'historique étaient prioritaires.

## 3. Périmètre réalisé

| Domaine | Réalisé |
| --- | --- |
| Sources | API REST JSON, fichiers JSON et CSV distants, points d'accès HTTP |
| Contrôles | Disponibilité, latence, structure, volumétrie, fraîcheur, contenu |
| Suivi | Références approuvées, incidents, périodes non observées, conservation |
| Exécution | Vérification ponctuelle, surveillance continue |
| Sorties | Terminal, JSON, CSV, rapport Markdown |
| Qualité | Tests, CI, mesures de performance, documentation |

Conformément au cahier des charges, aucune interface graphique, API web, notification, gestion d'utilisateurs ou
connecteur SQL n'a été développée. Les phases 02 et 03 ne sont pas commencées.

## 4. Skills réellement utilisés

| Skill | Usage |
| --- | --- |
| `github-project-architect` | Organisation du dépôt, contrôle avant publication (`publish_check.py`) |
| `web-security-compliance-guardian` | Référence sur les attaques SSRF, analyse statique (`guardian.mjs scan`) |
| `reportwriter-pro` | Règles de rédaction et contrôle de la documentation (`report_linter.py`) |

Les skills globaux n'ont pas été modifiés.

## 5. Architecture finale

Le moteur (`engine`) orchestre la collecte, les contrôles, les incidents et l'enregistrement. La ligne de
commande et le planificateur sont ses clients. Les règles de contrôle, la comparaison de structures et la
décision d'incident sont des fonctions sans réseau ni base. Les diagrammes sont dans
[docs/architecture](../architecture/README.md).

Écarts par rapport à l'organisation suggérée :

- les migrations sont dans le paquet (`src/vigie/storage/migrations`), pour qu'une installation par `pip`
  puisse mettre sa base à jour ;
- un module `demo` regroupe le serveur simulé, utilisé par la démonstration, les tests et les mesures ;
- la distribution s'appelle `vigie-data`, car `vigie` est pris sur PyPI. La commande et l'import restent
  `vigie`.

## 6. Technologies et versions

Versions verrouillées dans `uv.lock` et utilisées pour les tests locaux.

| Composant | Version | Rôle |
| --- | --- | --- |
| Python | 3.12.16 | Langage, 3.12 au minimum |
| HTTPX, httpcore | 0.29.0, 1.0.9 | Requêtes asynchrones et contrôle des connexions |
| AnyIO | 4.16.0 | Couche réseau asynchrone |
| Pydantic | 2.14.4 | Configuration et résultats typés |
| SQLAlchemy, Alembic | 2.1.10, 1.20.1 | Accès à SQLite et migrations |
| APScheduler | 3.11.3 | Planification |
| Typer, Rich | 0.29.3, 15.0.0 | Ligne de commande |
| PyYAML | 6.0.5 | Lecture de la configuration |
| pytest, Ruff | 9.2.0, 0.17.7 | Tests, analyse et format |

## 7. Fonctionnement général du moteur

1. Réserver la source dans une courte transaction, sauf si elle est déjà en cours ou reportée.
2. Envoyer la requête, avec les validateurs HTTP de la dernière réponse valide.
3. Décoder la réponse et en extraire la structure.
4. Appliquer les contrôles, comparer aux références et mettre à jour les incidents.
5. Enregistrer l'ensemble dans une seule transaction et libérer la source.

## 8. Modèle de données SQLite

Douze tables : `protocols`, `sources`, `source_states`, `check_runs`, `metrics`, `schema_versions`,
`schema_baselines`, `schema_changes`, `incidents`, `incident_events`, `rule_states` et `monitoring_gaps`.

Les contraintes portent les règles essentielles : une seule référence active par source, un seul incident actif
par défaut, états limités aux valeurs connues. Un test compare le modèle déclaré au résultat des migrations. La
base utilise le mode WAL et les clés étrangères.

## 9. Fonctionnement de la collecte

La collecte est asynchrone, avec une limite globale et une limite par hôte. Chaque tentative a une durée et une
taille maximales, vérifiées pendant la lecture et la décompression. Les erreurs temporaires sont retentées avec
une attente croissante ; `Retry-After` est respecté. Les redirections sont suivies une par une et contrôlées.

## 10. Fonctionnement du planificateur

`vigie watch` planifie chaque source active selon son intervalle et relit la configuration toutes les 30
secondes. Au redémarrage, une source en retard est vérifiée une seule fois et les départs sont étalés. Les
vérifications manquées sont enregistrées comme une période non observée. Une source lente ne retarde pas les
autres et ne se chevauche jamais elle-même.

## 11. Méthodes de détection des mutations

Chaque observation est résumée par ses chemins, leurs types, leur présence et leurs valeurs nulles. Elle est
comparée à l'observation précédente, pour dater le changement, et à la référence approuvée, pour savoir si la
source reste conforme. Un champ n'est déclaré supprimé que si son parent a été observé, ce qui évite les fausses
alertes sur les tableaux vides. Un renommage n'est présenté que comme une hypothèse. Les règles complètes sont
dans la [méthodologie](../../METHODOLOGY.md#détection-des-mutations).

## 12. Gestion des références

La première réponse valide et non vide crée la référence initiale. Seule une approbation explicite la remplace,
et les anciennes restent consultables avec leur note. Une réponse invalide ou vide ne modifie aucune référence.

## 13. Méthodes de calcul des métriques

La disponibilité est la part des vérifications évaluables ayant obtenu une réponse acceptée. La latence couvre
une tentative réussie, du départ de la requête au dernier octet. Les percentiles utilisent l'interpolation
linéaire et sont signalés comme indicatifs sous 20 (P95) ou 100 (P99) mesures. Le volume est comparé à la
médiane des cinq derniers volumes acceptés.

## 14. Cycle de vie des incidents

Un incident s'ouvre après un nombre configurable d'échecs consécutifs, se met à jour sans doublon, peut être
acquitté, redevient ouvert s'il s'aggrave et se résout quand la règle est respectée. Une vérification non
réalisée ne l'ouvre ni ne le résout. Une récidive crée un nouvel incident.

## 15. Fonctionnalités de la ligne de commande

`init`, `check`, `watch`, `status`, `history`, `report`, `export`, `purge`, `sources`, `protocols`, `config`,
`schemas`, `volumes`, `incidents` et `demo`. L'aide et les erreurs sont en français. Les codes de sortie
distinguent une anomalie (1), une commande incorrecte (2), une configuration invalide (3), un élément inconnu (4)
et une erreur de stockage (5).

## 16. Sécurité

Les adresses locales, privées et réservées sont refusées au moment de la connexion, y compris après une
redirection ou un changement de réponse DNS. TLS est toujours vérifié. Les secrets restent dans des variables
d'environnement : un test vérifie qu'un secret factice n'apparaît ni dans la base, ni dans les logs, ni dans les
sorties. Le modèle de menace et ses limites sont dans [SECURITY.md](../../SECURITY.md).

L'analyse statique du skill de sécurité a relevé deux points de niveau élevé, examinés et écartés : un chargeur
YAML dérivé de `SafeLoader` et une instruction `PRAGMA` construite avec une constante interne. Ces contrôles ne
remplacent pas un audit.

## 17. Résultats des tests

307 tests réussis sur 307 en 31 secondes sous Windows 11. Ils couvrent la collecte sur de vraies connexions
locales (dont TLS), les analyses JSON et CSV, les mutations, les règles, les incidents, la planification, le
stockage, la sécurité et la ligne de commande. Aucun n'appelle un service externe.

Ruff : aucune erreur d'analyse ni de format sur `src`, `tests`, `scripts` et `examples`.

Validations complémentaires :

- session réelle de `vigie watch` sur deux sources, intervalles respectés, arrêt par signal en 0,2 seconde avec
  le code 0 ;
- deux vérifications de chacune des quatre sources publiques d'exemple ;
- installation du paquet avec `pip` dans un environnement vierge, hors du dépôt.

## 18. Couverture réelle

96 % en comptant les branches (97 % des lignes) pour l'ensemble du paquet. Le seuil de 85 % est imposé par la
CI. Les parties les moins couvertes sont l'environnement de développement d'Alembic (0 %, jamais exécuté par
une installation), le rapport Markdown (82 %), le point d'entrée de la ligne de commande (82 %) et
l'affichage (88 %).

## 19. Résultats des benchmarks

Intel Core Ultra 9 185H, 31,7 Go de mémoire, Windows 11, médiane de 5 répétitions.

| Sources | Cycle, sources à 0 ms | Cycle, sources à 50 ms | Requêtes seules en séquentiel, 50 ms |
| ---: | ---: | ---: | ---: |
| 1 | 15 ms | 76 ms | 65 ms |
| 10 | 162 ms | 189 ms | 626 ms |
| 50 | 668 ms | 631 ms | 3 135 ms |
| 100 | 1 240 ms | 1 801 ms | 6 256 ms |

Une vérification coûte 12 à 16 ms au moteur, dont une majorité d'écriture dans SQLite. Le débit plafonne vers 60 à
80 vérifications par seconde. L'analyse de 10 000 enregistrements prend 59 ms en JSON et 34 ms en CSV. Le détail
et les limites sont dans [docs/benchmarks.md](../benchmarks.md).

## 20. Exemples de surveillance

Vérifications réelles du 15 décembre 2026 :

| Source | Première vérification | Seconde vérification |
| --- | --- | --- |
| API Géo, départements | 200, 68 ms, référence créée | 304, contenu identique |
| USGS, séismes GeoJSON | 200, 46 ms, 35 séismes, données âgées de 34 s | 304, contenu identique |
| USGS, séismes CSV | 200, 155 ms, référence créée | 304, contenu identique |
| Open-Meteo, Paris | 200, 102 ms, 24 valeurs horaires | 200, contenu identique hors durée de calcul |

Scénario simulé (`vigie demo run`) :

- mutation : `$.products[].price` passe de nombre à texte, gravité élevée, incident 1 ouvert puis résolu après 2
  occurrences ;
- volume : 5 enregistrements pour une référence de 20, soit une baisse de 75 %, incident 2 ouvert puis résolu.

## 21. Difficultés rencontrées

- **Contrôler l'adresse réellement contactée.** HTTPX résout le nom lui-même. Un transport réduit a été construit
  sur `httpcore` pour valider l'adresse puis se connecter à cette même adresse.
- **Première latence surestimée d'environ 45 ms**, à cause du chargement tardif d'une bibliothèque pendant la
  mesure. Ce chargement a lieu désormais avant le chronométrage.
- **Défauts révélés par les tests** : un CSV sans ligne signalait une baisse de présence des colonnes ;
  `vigie schemas diff` échouait après la fermeture de la lecture ; un double arrêt du planificateur provoquait une
  erreur. Les trois sont corrigés et testés.
- **Exemple incohérent** : une source de démonstration annonçait une alerte de volume que son protocole ne
  contrôlait pas. L'exemple est corrigé et un test vérifie désormais les incidents annoncés.

## 22. Décisions techniques

- Deux comparaisons distinctes, observation précédente et référence approuvée, pour dater un changement sans
  perdre un écart durable.
- Un volume anormal n'entre pas dans sa propre référence.
- Une réponse 304 réévalue les contrôles : la fraîcheur continue de se dégrader et les incidents restent ouverts.
- Aucune relance des vérifications manquées.
- Aucun contenu de réponse conservé.

Les autres choix sont justifiés dans [docs/architecture](../architecture/README.md#choix-techniques).

## 23. Limites connues

- Les sources d'un réseau privé et les environnements à proxy obligatoire ne sont pas pris en charge.
- La pagination n'est pas parcourue.
- Les vérifications partent d'une seule machine.
- Un changement progressif sous les seuils ou un changement d'unité n'est pas détecté.
- Aucune notification n'est envoyée.
- Vigie n'est pas conçu pour des milliers de sources.
- La compatibilité avec macOS n'est pas vérifiée.

## 24. Dette technique éventuelle

- Les écritures SQLite représentent la plus grande part du coût d'une vérification. Aucune optimisation n'a été
  faite, car l'usage visé ne la demande pas.
- La traduction des messages de Typer dépend de ses textes internes et peut devoir suivre ses évolutions.
- APScheduler 4 changera d'interface. La dépendance est limitée à la version 3.
- Le typage est déclaré, mais aucun vérificateur de types n'est exécuté en CI.

## 25. Validations humaines restantes

- Relecture du code, en priorité de `security/network.py` et des règles de mutation.
- Évaluation des gravités et des seuils par défaut sur des sources réelles, pendant plusieurs semaines.
- Relecture des textes français.
- Vérification des conditions d'utilisation des sources publiques avant activation.
- Exécution des tests sous macOS.

## 26. Instructions d'installation

```shell
pip install git+https://github.com/Dakarioo/Vigie.git
```

Pour développer : `git clone`, puis `uv sync`. Voir [CONTRIBUTING.md](../../CONTRIBUTING.md).

## 27. Commandes de lancement

```shell
vigie demo run                  # scénario simulé, sans Internet
vigie init                      # configuration et base
vigie sources add --name "Départements" --url https://geo.api.gouv.fr/departements
vigie check departements        # vérification ponctuelle
vigie watch                     # surveillance continue
```

## 28. Préparation de la phase 02

Une interface pourra s'appuyer sur `VigieEngine`, sur les fonctions de lecture de `analytics` et sur les modèles
Pydantic, déjà sérialisables en JSON. La base accepte des lectures pendant les écritures et une réservation
protège les sources contre deux vérifications simultanées. Restent à décider : le lancement du service par
l'interface et la protection d'une API locale. Les intentions visuelles sont dans la
[feuille de route](../../ROADMAP.md).

## 29. État de Git

Branche `main`, sans réécriture d'historique. Les commits sont listés par `git log`.

## 30. Statut du push

Publié sur la branche `main` de <https://github.com/Dakarioo/Vigie> le 15 décembre 2026, sans push forcé. Le
commit distant `c2492c2` a été comparé au commit local : ils sont identiques. L'installation par `pip` depuis le
dépôt public a ensuite été vérifiée dans un environnement vierge.

## 31. Statut réel de la CI

[Première exécution](https://github.com/Dakarioo/Vigie/actions/runs/49587257363), sur le commit `c2492c2` :

| Tâche | Résultat |
| --- | --- |
| Analyse et format | Réussie |
| Tests, Ubuntu, Python 3.12 | Réussie |
| Tests, Ubuntu, Python 3.14 | Réussie |
| Tests, Windows, Python 3.12 | Réussie |
| Paquet, Ubuntu et Windows | Réussie |
| Tests, macOS, Python 3.12 | Non exécutée |

GitHub n'a pas attribué de machine macOS dans le délai de 15 minutes et signale un manque de capacité. La tâche a
été annulée sans exécuter aucune étape, ce qui marque l'exécution entière comme échouée. Cette première exécution
ne dit donc rien de la compatibilité avec macOS.

La [deuxième exécution](https://github.com/Dakarioo/Vigie/actions/runs/49590738332), sur le commit `6e09024`, a
donné les mêmes réussites sous Linux et Windows, avec la tâche macOS de nouveau en attente d'une machine. Le
propriétaire du projet a alors décidé de retirer macOS de la CI, pour qu'un échec signale toujours un vrai
problème. Aucun test n'a été supprimé.

Les exécutions suivantes sont visibles dans l'onglet [Actions](https://github.com/Dakarioo/Vigie/actions) du
dépôt.
