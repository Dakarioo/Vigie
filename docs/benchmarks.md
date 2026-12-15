# Mesures de performance

Mesures réalisées le 15 décembre 2026 avec [scripts/benchmark.py](../scripts/benchmark.py), sur des sources
simulées locales. Aucun service public n'a été sollicité.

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
