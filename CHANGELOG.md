# Journal des modifications

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet respecte le
[versionnage sémantique](https://semver.org/lang/fr/). Avant la version 1.0, l'API Python et le
schéma de configuration peuvent encore évoluer.

## [0.1.0] - 2026-12-15

Première version du moteur de surveillance, utilisable en ligne de commande et en bibliothèque.

### Ajouté

- Surveillance de sources HTTP(S) : API JSON, fichiers JSON et CSV, points d'accès simples.
- Contrôles de disponibilité, de latence, de structure, de volumétrie, de fraîcheur et de contenu.
- Détection des mutations de schéma par rapport à l'observation précédente et à une référence
  approuvée, avec hypothèses de renommage.
- Incidents dédupliqués avec ouverture, acquittement, aggravation et résolution.
- Service de surveillance continue avec reprise après interruption et périodes non observées.
- Protocoles prédéfinis et personnalisés, configuration YAML validée.
- Historique SQLite avec migrations et durée de conservation.
- Rapports Markdown, exports JSON et CSV.
- Protection contre les requêtes vers des adresses locales, privées ou réservées.
- Serveur de démonstration local et scénarios reproductibles.
