# Mesures de performance

Mesures réalisées le 15 décembre 2026 sur des sources simulées locales. Aucun service public n'a été sollicité.
Les premières sections concernent le moteur et datent de la version 0.1.0. Les deux dernières concernent
[l'application web](#application-web) et la [démonstration en ligne](#démonstration-en-ligne), en version 0.2.0.

Le moteur est mesuré avec [scripts/benchmark.py](../scripts/benchmark.py).

```shell
uv run python scripts/benchmark.py
```

## Conditions

| Élément | Valeur |
| --- | --- |
| Machine | Intel Core Ultra 9 185H, 22 processeurs logiques, 31,7 Go de mémoire |
| Système | Windows 11 (26300) |
| Versions | Vigie 0.1.0, Python 3.12.16, SQLite 3.55.0 |
| Répétitions | 5 bases neuves, 2 cycles mesurés par base, médiane retenue |
| Limite de simultanéité | 20 vérifications, globalement et par hôte (5 et 2 par défaut) |
| Réponse | JSON de 20 produits, structure et volume analysés, aucun changement |

Le serveur simulé tourne dans un processus séparé. Chaque configuration est mesurée avec une latence
artificielle de 0 ms, pour isoler le coût du moteur, puis de 50 ms, plus proche d'une source réelle.

## Cycle complet

Un cycle comprend la requête, l'analyse, les contrôles et l'enregistrement de toutes les sources. La
dernière colonne donne le temps des mêmes requêtes envoyées l'une après l'autre avec HTTPX seul, sans
analyse ni enregistrement.

| Latence simulée | Sources | Cycle médian | Minimum et maximum | Vérifications par seconde | Simultanéité maximale | HTTPX séquentiel |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 ms | 1 | 15 ms | 14 à 17 ms | 65 | 1 | 3 ms |
| 0 ms | 10 | 162 ms | 158 à 174 ms | 62 | 3 | 35 ms |
| 0 ms | 50 | 668 ms | 581 à 800 ms | 75 | 3 | 115 ms |
| 0 ms | 100 | 1 240 ms | 1 101 à 1 329 ms | 81 | 3 | 226 ms |
| 50 ms | 1 | 76 ms | 68 à 77 ms | 13 | 1 | 65 ms |
| 50 ms | 10 | 189 ms | 173 à 201 ms | 53 | 10 | 626 ms |
| 50 ms | 50 | 631 ms | 591 à 690 ms | 79 | 20 | 3 135 ms |
| 50 ms | 100 | 1 801 ms | 1 648 à 1 902 ms | 56 | 15 | 6 256 ms |

## Analyse et comparaison

Durées d'une réponse, sans réseau ni base.

| Opération | Taille | Poids | Médiane |
| --- | ---: | ---: | ---: |
| Analyse JSON | 100 enregistrements | 11 Ko | 0,7 ms |
| Analyse JSON | 1 000 enregistrements | 113 Ko | 5,6 ms |
| Analyse JSON | 10 000 enregistrements | 1 165 Ko | 59 ms |
| Analyse CSV | 100 lignes | 3 Ko | 0,5 ms |
| Analyse CSV | 1 000 lignes | 32 Ko | 3,2 ms |
| Analyse CSV | 10 000 lignes | 352 Ko | 34 ms |
| Comparaison de structures | 10 champs | | 0,1 ms |
| Comparaison de structures | 100 champs | | 0,8 ms |
| Comparaison de structures | 1 000 champs | | 8,5 ms |

## Mémoire et stockage

- Mémoire résidente maximale du processus pendant les mesures de cycles : 114 Mo.
- Base de 100 sources après 3 cycles : 1,2 Mo. Une base d'une seule source pèse déjà 144 Ko, donc une
  vérification ajoute environ 4 Ko.

À raison d'une vérification toutes les 5 minutes pendant 90 jours, une source occuperait de l'ordre de
100 Mo. Cette extrapolation n'a pas été mesurée.

## Lecture des résultats

- **Le moteur coûte environ 12 à 16 ms par vérification.** Sur un profil ponctuel de 50 sources, environ
  60 % du cycle se passait dans les deux transactions SQLite, exécutées une par une. Le reste correspond
  aux requêtes et à l'orchestration.
- **Cette écriture en série plafonne le débit** vers 60 à 80 vérifications par seconde sur cette machine,
  quelle que soit la simultanéité autorisée.
- **La simultanéité devient utile dès que les sources sont lentes** : avec 50 ms de latence, 50 sources sont
  vérifiées 5 fois plus vite qu'en séquentiel, analyse et enregistrement compris.
- À l'échelle visée, quelques dizaines de sources vérifiées toutes les minutes ou plus, ce coût est
  négligeable. Vigie n'est pas conçu pour des milliers de sources.

## Limites

- Une seule machine et un seul système. Un disque ou un processeur plus lent change les valeurs.
- Le serveur et le moteur se partagent le même ordinateur.
- Avec 50 ms de latence, le débit baisse entre 50 et 100 sources (79 puis 56 vérifications par seconde).
  La cause n'a pas été recherchée.
- La connexion est locale et sans TLS.

## Application web

Mesures du 15 décembre 2026 avec [scripts/benchmark_web.py](../scripts/benchmark_web.py), version 0.2.0, sur la
même machine.

```shell
uv run python scripts/benchmark_web.py --browser
```

### Conditions

- L'application compilée tourne dans son propre processus, avec une base neuve pour chaque cas.
- Chaque source est vérifiée une fois pour de vrai, puis son résultat est copié dans le passé, toutes les 5
  minutes. **Seul le volume de l'historique est synthétique** : la forme des lignes est celle du moteur.
- API : médiane de 15 lectures successives, après une lecture ignorée.
- Pages : médiane de 5 ouvertures dans Chrome, cache vidé, jusqu'à l'apparition du premier graphique ou de
  l'Horizon. Fenêtre de 1440 × 900.
- 20 vérifications simultanées au maximum (5 par défaut).

### Résultats

| Sources | Jours | Vérifications | Base | Démarrage | Mémoire maximale |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 1 | 2 880 | 5 Mo | 1,9 s | 127 Mo |
| 50 | 1 | 14 400 | 26 Mo | 1,4 s | 132 Mo |
| 100 | 1 | 28 800 | 51 Mo | 1,5 s | 138 Mo |
| 10 | 30 | 86 400 | 154 Mo | 1,7 s | 140 Mo |
| 50 | 7 | 100 800 | 179 Mo | 1,4 s | 136 Mo |

Réponses de l'API, en médiane :

| Sources | Jours | Vue d'ensemble, 24 h | Liste des sources | Signaux, 24 h | Signaux, 30 jours | Page d'historique |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 1 | 19 ms | 18 ms | 19 ms | 19 ms | 10 ms |
| 50 | 1 | 27 ms | 32 ms | 16 ms | 15 ms | 7 ms |
| 100 | 1 | 38 ms | 41 ms | 16 ms | 15 ms | 7 ms |
| 10 | 30 | 108 ms | 103 ms | 26 ms | 249 ms | 16 ms |
| 50 | 7 | 50 ms | 69 ms | 21 ms | 67 ms | 11 ms |

Ouverture des pages, en médiane et au maximum :

| Sources | Jours | Observatoire | Signaux sur 30 jours |
| ---: | ---: | ---: | ---: |
| 10 | 1 | 277 ms (290) | 280 ms (292) |
| 50 | 1 | 289 ms (389) | 290 ms (378) |
| 100 | 1 | 324 ms (391) | 412 ms (885) |
| 10 | 30 | 394 ms (407) | 883 ms (913) |
| 50 | 7 | 294 ms (380) | 893 ms (903) |

Lecture de la liste des sources pendant la vérification de toutes les sources :

| Sources | Jours | Durée du passage | Lectures effectuées | Médiane | Maximum |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 1 | 0,3 s | 3 | 43 ms | 78 ms |
| 50 | 1 | 1,1 s | 8 | 78 ms | 100 ms |
| 100 | 1 | 2,5 s | 13 | 107 ms | 188 ms |
| 10 | 30 | 0,4 s | 1 | 207 ms | 207 ms |
| 50 | 7 | 1,2 s | 4 | 140 ms | 152 ms |

### Taille de l'interface

| Élément | Poids | Compressé (gzip) |
| --- | ---: | ---: |
| JavaScript commun | 400 Ko | 125 Ko |
| Page chargée à la demande | 3 à 17 Ko | 2 à 7 Ko |
| Trois polices | 257 Ko | déjà compressées |
| Illustration de l'accueil | 275 Ko | déjà compressée |

Une première ouverture transfère 740 à 920 Ko, sans compression puisque le serveur est local.

### Lecture

- Aux volumes mesurés, l'Observatoire s'ouvre en moins d'une demi-seconde.
- **Le temps de lecture dépend surtout du nombre de vérifications dans la période demandée**, pas du nombre de
  sources. Trente jours d'une source à 5 minutes représentent 8 640 mesures.
- L'interface répond pendant une vérification générale, deux à trois fois plus lentement qu'au repos dans la
  plupart des cas. Le petit nombre de lectures rend ces valeurs indicatives.
- Chaque vérification copiée occupe environ 1,9 Ko. Une source vérifiée toutes les 5 minutes pendant 90 jours
  occuperait donc de l'ordre de 50 Mo. Cette extrapolation n'a pas été mesurée. Elle est plus basse que celle du
  moteur plus haut, car une première vérification enregistre aussi la structure et la référence.

### Limites

- Une seule machine, un seul navigateur, une connexion locale.
- Toutes les sources répondent de la même façon et n'ont ni mutation ni incident. Un historique varié coûterait
  davantage au journal.
- Les historiques de 90 jours et les bases de plus de 180 Mo n'ont pas été mesurés.

## Démonstration en ligne

Mesures du 15 décembre 2026 avec [scripts/measure_demo.mjs](../scripts/measure_demo.mjs), sur la même machine.

```shell
cd frontend
npm run build:demo
node ../scripts/serve_demo.mjs          # dans un premier terminal
node ../scripts/measure_demo.mjs
```

Conditions : sept navigateurs Chrome neufs et sans cache, fenêtre de 1440 × 900. Le site est mesuré deux fois : servi
avec compression sur la même machine, donc sans réseau, puis à son adresse publique le 16 décembre. **Les durées
publiques dépendent de la connexion utilisée** et changeront ailleurs.

| Mesure | Sans réseau, médiane | Maximum | Site public, médiane | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Accueil affiché | 182 ms | 227 ms | 531 ms | 1 127 ms |
| Accueil vers l'Observatoire | 136 ms | 160 ms | 268 ms | 308 ms |
| Première ouverture de Sources | 144 ms | 422 ms | 160 ms | 170 ms |
| Première ouverture de Signaux | 254 ms | 272 ms | 183 ms | 486 ms |
| Première ouverture de Mutations | 103 ms | 133 ms | 128 ms | 177 ms |
| Première ouverture d'Incidents et de Protocoles | 43 à 48 ms | 62 ms | 125 à 136 ms | 259 ms |
| Retour à l'Observatoire | 43 à 48 ms | 62 ms | 69 ms | 94 ms |
| Changement de scénario | 49 ms | 51 ms | 127 ms | 250 ms |
| Mémoire JavaScript après la visite | 6 Mo | 6 Mo | 6 Mo | 6 Mo |

| Transfert | Reçu | Requêtes |
| --- | ---: | ---: |
| Accueil | 670 Ko (672 Ko sur le site public) | 12 |
| Visite des six modules et d'un second scénario | 841 Ko (845 Ko sur le site public) | 48 |

| Contenu du site | Poids |
| --- | ---: |
| Total | 7,9 Mo |
| Données enregistrées, 109 fichiers | 6,6 Mo, soit 450 Ko compressés |
| JavaScript | 521 Ko, dont 399 Ko communs (126 Ko compressés) |
| Illustrations | 488 Ko |
| Polices | 256 Ko |
| Feuille de style | 36 Ko |

Seul l'état affiché est téléchargé. Les illustrations et les polices représentent l'essentiel du premier chargement.
