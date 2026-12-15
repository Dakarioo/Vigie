# Utilisation de l'intelligence artificielle

La phase 01 de Vigie a été développée avec Claude Code (modèle Claude Opus 5.5, Anthropic), à partir d'un
cahier des charges fourni par le propriétaire du projet. Les commits concernés portent la mention
`Co-Authored-By: Claude`.

Vigie lui-même n'utilise aucune IA. La détection repose sur des règles documentées et aucune donnée n'est
envoyée à un service d'IA.

## Répartition

| Élément | Origine |
| --- | --- |
| Objectif, identité, périmètre et découpage en trois phases | Propriétaire |
| Familles de contrôles, notion de référence approuvée, cycle de vie des incidents | Propriétaire |
| Exigences de sécurité, de confidentialité et de tests, technologies de base demandées | Propriétaire |
| Règles précises : seuils, gravités, fenêtre de volume, traitement des tableaux vides et des 304 | IA, à partir des exigences |
| Architecture détaillée, modèle de données, protection au niveau de la connexion | IA |
| Code, tests, exemples, script de mesure et documentation | IA |

## Validations automatisées réellement exécutées

- Analyse statique et format avec Ruff.
- Tests unitaires et d'intégration avec mesure de couverture. Les requêtes passent par de vraies connexions
  vers un serveur local simulé.
- Scénario de démonstration et session réelle de `vigie watch`, arrêtée par un signal.
- Deux vérifications réelles de chacune des quatre sources publiques d'exemple.
- Construction du paquet et installation dans un environnement vierge.
- Mesures de performance.

Les résultats chiffrés sont dans le [rapport de la phase 01](docs/development/PHASE_01_REPORT.md). Les tests
ont été écrits par la même IA que le code : ils peuvent partager ses erreurs d'interprétation.

## Validations humaines restantes

Aucune relecture humaine du code n'était terminée lors de la rédaction de ce document. Restent à faire :

- relire les règles de détection et leurs gravités au regard d'un usage réel ;
- relire le module `security`, en particulier `network.py` ;
- surveiller quelques sources réelles pendant plusieurs semaines et évaluer les fausses alertes ;
- vérifier le texte français de l'interface et de la documentation ;
- consulter les conditions d'utilisation de chaque source publique avant de l'activer.
