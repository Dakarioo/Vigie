# Utilisation de l'intelligence artificielle

Les trois phases de Vigie ont été développées avec Claude Code (modèle Claude Opus 5.5, Anthropic), à partir
de trois cahiers des charges fournis par le propriétaire du projet. Les commits concernés portent la mention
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
| Code, tests, exemples, scripts de mesure et documentation | IA |
| Modules, parcours, stack de base et exigences de l'application web | Propriétaire |
| Identité visuelle : direction maritime, nom et domaine | Propriétaire |
| Identité visuelle : logo, icônes, palette et maquettes | Produits avec l'assistance d'une IA, à la demande du propriétaire |
| Illustrations | Images générées par ChatGPT (gpt-image), à la demande du propriétaire |
| Architecture web, protections du serveur local, composants, adaptation des maquettes | IA |
| Démonstration en ligne : principe, scénarios attendus et limites | Propriétaire |
| Démonstration en ligne : générateur, lecture des fichiers, publication | IA |

L'origine et les droits de chaque ressource graphique sont dans
[ASSET_LICENSES.md](docs/design/ASSET_LICENSES.md).

## Validations automatisées réellement exécutées

- Analyse statique et format avec Ruff.
- Tests unitaires et d'intégration avec mesure de couverture. Les requêtes passent par de vraies connexions
  vers un serveur local simulé.
- Scénario de démonstration et session réelle de `vigie watch`, arrêtée par un signal.
- Deux vérifications réelles de chacune des quatre sources publiques d'exemple.
- Construction du paquet et installation dans un environnement vierge.
- Mesures de performance.
- Interface : analyse statique, types, tests de composants et parcours complets dans un navigateur, avec le
  serveur et le moteur réels.
- Règles automatiques d'accessibilité (axe) sur chaque écran.
- Démonstration en ligne : contrôle de chaque scénario, comparaison de ses réponses à celles de la vraie API et
  parcours dans un navigateur.

L'IA a aussi examiné des captures de chaque écran et les a comparées aux maquettes. **Cet examen n'est pas une
validation humaine.**

Les résultats chiffrés sont dans les rapports des phases [01](docs/development/PHASE_01_REPORT.md) et
[02](docs/development/PHASE_02_REPORT.md) et dans le [rapport final](docs/development/FINAL_REPORT.md). Les tests ont été écrits par la même IA que le code : ils peuvent partager ses erreurs d'interprétation.

## Validations humaines restantes

Aucune relecture humaine du code n'était terminée lors de la rédaction de ce document. Restent à faire :

- relire les règles de détection et leurs gravités au regard d'un usage réel ;
- relire le module `security`, en particulier `network.py`, et celui du serveur local ;
- valider l'identité visuelle et choisir la licence du logo et des illustrations ;
- essayer l'interface avec un lecteur d'écran et avec des personnes qui ne la connaissent pas ;
- surveiller quelques sources réelles pendant plusieurs semaines et évaluer les fausses alertes ;
- vérifier le texte français de l'interface et de la documentation ;
- consulter les conditions d'utilisation de chaque source publique avant de l'activer.
