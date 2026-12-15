# Configuration

Vigie lit `vigie.yaml` dans le dossier courant, ou le fichier indiqué par `vigie --config`. Deux usages
à distinguer :

- la section `settings` de ce fichier est relue à chaque commande ;
- les sections `protocols` et `sources` sont enregistrées dans la base par `vigie config import`.
  Ensuite, la base fait foi. Une source absente du fichier n'est jamais supprimée.

`vigie config validate FICHIER` contrôle un fichier sans rien enregistrer. Une clé inconnue est une
erreur, pour qu'une faute de frappe ne soit pas ignorée en silence. Des exemples complets sont dans
[examples/](../examples/).

L'application web (`vigie app`) lit la même section `settings` au démarrage et modifie la même base. Son port se
choisit avec `--port` (8710 par défaut). La page Configuration importe un fichier après avoir montré ce qui
changerait.

Les durées s'écrivent en secondes ou avec une unité : `30s`, `5m`, `1h`, `7d`.

## settings

| Clé | Défaut | Limites | Rôle |
| --- | --- | --- | --- |
| `database` | `data/vigie.db` | | Base SQLite. Remplacée par `VIGIE_DATABASE`, puis par `--database` |
| `max_concurrent_checks` | 5 | 1 à 200 | Vérifications simultanées |
| `max_concurrent_per_host` | 2 | 1 à 200 | Vérifications simultanées vers un même hôte |
| `default_timeout_seconds` | 10 | jusqu'à 300 | Durée maximale d'une tentative, lecture comprise |
| `max_response_size_mb` | 10 | jusqu'à 500 | Taille maximale, avant et après décompression |
| `max_redirects` | 5 | 0 à 20 | Redirections suivies |
| `retention_days` | 90 | 1 à 3650 | Conservation des résultats |
| `user_agent` | `Vigie/0.2` | 200 caractères | Identification auprès des sources |
| `log_file` | `data/logs/vigie.log` | | Logs JSON, 5 archives de 2 Mo. `null` pour désactiver |
| `log_level` | `INFO` | | `DEBUG`, `INFO`, `WARNING` ou `ERROR` |
| `demo_server_port` | aucun | 1024 à 65535 | Autorise `127.0.0.1` sur ce port, pour la démonstration |

## sources

| Clé | Défaut | Rôle |
| --- | --- | --- |
| `name` | obligatoire | Nom affiché |
| `id` | déduit du nom | Lettres minuscules, chiffres et tirets, 63 caractères au plus |
| `url` | obligatoire | `http` ou `https`, sans identifiants intégrés |
| `format` | selon `type` | `json`, `csv` ou `http` |
| `type` | selon `format` | `rest_api`, `json_file`, `csv_file` ou `http_endpoint` |
| `description` | vide | Texte libre |
| `method` | `GET` | `HEAD` est réservée au format `http` |
| `enabled` | `true` | Une source inactive n'est pas planifiée |
| `protocol` | aucun | Protocole dont la source hérite |
| `interval_seconds` | 300 | De 10 secondes à 30 jours |
| `timeout_seconds` | réglage général | Jusqu'à 300 |
| `headers` | aucun | En-têtes HTTP, 30 au plus |
| `conditional_requests` | `true` | Utiliser `ETag` et `Last-Modified` pour économiser les transferts |

L'un des deux champs `type` ou `format` suffit.

### Secrets

Les en-têtes et l'URL acceptent des références `${NOM_DE_VARIABLE}`, remplacées au moment de la requête
par la variable d'environnement correspondante. Une clé écrite en clair dans un en-tête ou un paramètre
sensible (`Authorization`, `api_key`, `token`, etc.) est refusée.

```yaml
headers:
  Authorization: Bearer ${CATALOGUE_TOKEN}
```

### retry

| Clé | Défaut | Rôle |
| --- | --- | --- |
| `max_attempts` | 3 | Nombre total de tentatives, 5 au plus |
| `base_delay_seconds` | 1 | Première attente, doublée ensuite |
| `max_delay_seconds` | 30 | Attente maximale |
| `jitter` | `true` | Part aléatoire, pour ne pas synchroniser les tentatives |
| `max_retry_after_seconds` | 60 | Au-delà, la source est laissée en paix jusqu'à l'échéance demandée |

### parsing

| Clé | Défaut | Rôle |
| --- | --- | --- |
| `records_path` | détection prudente | Tableau des enregistrements JSON, par exemple `$.data.items` |
| `total_path` | aucun | Total annoncé par l'API, par exemple `$.meta.total` |
| `map_paths` | aucun | Objets utilisés comme dictionnaires, par exemple `$.rates` |
| `ignored_paths` | aucun | Parties exclues du schéma |
| `max_depth` | 20 | Profondeur analysée |
| `max_fields` | 2000 | Nombre maximal de champs distincts |
| `csv.delimiter` | détection | `,`, `;`, `\t` ou tout autre caractère |
| `csv.encoding` | détection | UTF-8, sinon encodage annoncé, sinon Windows-1252 |
| `csv.has_header` | `true` | Sinon les colonnes s'appellent `colonne_1`, `colonne_2`, etc. |
| `csv.null_values` | vide, `null`, `NULL`, `NaN` | Valeurs considérées comme nulles |
| `csv.decimal` | `.` | `.` ou `,` |
| `csv.max_malformed_percent` | 5 | Au-delà, le contenu est invalide |

Un chemin commence par `$`. `[]` désigne les éléments d'un tableau, `{}` les valeurs d'un dictionnaire
et `['nom du champ']` un nom contenant des caractères spéciaux. Pour un CSV, les clés `path` et
`volatile_paths` attendent directement des noms de colonnes.

### checks

Chaque contrôle accepte `enabled`, `consecutive_failures` (échecs avant ouverture d'un incident) et
`consecutive_successes` (succès avant résolution, 1 par défaut).

| Contrôle | Clé | Défaut |
| --- | --- | --- |
| `availability` | `consecutive_failures` | 2 |
| | `accepted_statuses` | toute la classe 2xx |
| | `severity` | `critical` |
| `latency` | `consecutive_failures` | 3 |
| | `warning_ms`, `critical_ms` | 2000, 5000 |
| `schema` | `incident_min_severity` | `medium` |
| | `max_individual_incidents` | 10, puis un incident groupé |
| | `presence_tolerance` | 0.2, soit 20 points |
| | `severities` | gravités de la [méthodologie](../METHODOLOGY.md#détection-des-mutations) |
| `volume` | `measure` | `received`, ou `announced` avec `total_path` |
| | `min_records`, `max_records` | aucun |
| | `max_decrease_percent` | 50 |
| | `max_increase_percent` | aucun |
| | `reference_window` | 5 volumes acceptés |
| | `severity` | `high` |
| `freshness` | `enabled` | `false` |
| | `method` | `http_header`, `field` ou `records_max` |
| | `path` | obligatoire avec `field` et `records_max` |
| | `date_format` | `iso8601`, `unix`, `unix_ms` ou un format comme `%d/%m/%Y` |
| | `timezone` | `UTC`, utilisé pour les dates sans fuseau |
| | `warning_age_seconds`, `critical_age_seconds` | aucun |
| `content` | `volatile_paths` | aucun |
| | `unchanged_alert_after_seconds` | aucun |

Une valeur `null` désactive un seuil. Les gravités sont `info`, `low`, `medium`, `high` et `critical`.

## protocols

Un protocole regroupe des réglages `checks`, `retry` et `interval_seconds` partagés par plusieurs
sources. Quatre sont fournis :

| Protocole | Disponibilité | Latence | Structure | Volume | Fraîcheur | Contenu |
| --- | --- | --- | --- | --- | --- | --- |
| `disponibilite` | oui | oui | | | | |
| `structure` | oui | | oui | | | oui |
| `fraicheur` | oui | | | | oui | oui |
| `complet` | oui | oui | oui | oui | oui | oui |

Un protocole personnalisé peut en étendre un autre avec `extends`. Les valeurs de la source priment sur
celles du protocole, qui priment sur celles du protocole étendu, puis sur les valeurs par défaut. Seules
les valeurs écrites explicitement sont transmises. `vigie sources show ID` affiche le résultat final.

Les contrôles sans objet pour un format sont ignorés : une source `http` n'a ni structure ni volume.
