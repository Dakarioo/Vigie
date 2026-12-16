# Journal des modifications

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet respecte le
[versionnage sémantique](https://semver.org/lang/fr/). Avant la version 1.0, l'API Python et le
schéma de configuration peuvent encore évoluer.

## [Non publié]

### Modifié

- Les illustrations passent sous licence CC BY 4.0. Les droits du logo sont réservés.

## [0.2.0] - 2026-12-16

Application web locale au-dessus du moteur. La ligne de commande reste entièrement utilisable.

### Ajouté

- Commande `vigie app` : serveur local sur `127.0.0.1`, protégé par une clé de session.
- Six modules : Observatoire, Sources, Signaux, Mutations, Incidents et Protocoles.
- Ajout, essai, modification, activation et suppression de sources depuis l'interface.
- Protocoles personnels, import et export de la configuration YAML avec aperçu des changements.
- Surveillance démarrée et arrêtée depuis l'interface, pages actualisées sans nouvelle vérification.
- Mode démonstration séparé, avec événements à provoquer.
- Exports de l'historique, des mutations et des incidents.
- Contrôle de l'unicité du planificateur : `vigie watch` et l'application ne surveillent jamais la même base
  en même temps.
- Identité visuelle du projet, avec l'inventaire de l'origine et des droits de ses ressources.
- Démonstration interactive pour GitHub Pages : sept scénarios calculés par le moteur, sans serveur.

### Modifié

- `vigie watch` refuse de démarrer si la base est déjà surveillée.
- La base est mise à jour à la première ouverture (migration 0002, table `monitor_sessions`).
- L'agent HTTP par défaut devient `Vigie/0.2`.

### Corrigé

- L'interface locale attendait le retour d'Internet pour relire ses données, alors que son serveur est sur la même
  machine.
- Le journal pouvait omettre des entrées quand plusieurs vérifications avaient lieu au même instant, en limite de page.
- Deux filtres modifiés très vite l'un après l'autre : le premier changement pouvait être perdu.
- La dernière colonne des sources et des incidents était coupée sur un petit écran d'ordinateur.
- Les noms des sources se chevauchaient dans l'Horizon sur un écran étroit.
- Sous Windows, fermer une page affichait une trace d'erreur dans le terminal.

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
