# Rapport de la phase 02 : application web et observatoire des données

Rapport établi le 15 décembre 2026. Les chiffres proviennent d'exécutions réelles. Sauf mention contraire, elles
ont eu lieu sous Windows 11, sur la machine décrite dans [les mesures de performance](../benchmarks.md).

## 1. Résumé exécutif

Vigie possède une application web locale, ouverte par `vigie app`. Ses six modules utilisent le moteur de la
phase 01 et le même historique. Un mode démonstration séparé permet de l'essayer sans configuration ni Internet.

Les 384 tests Python, les 64 tests d'interface et les 11 parcours dans un navigateur réussissent. Les 307 tests
de la phase 01 en font partie et n'ont pas été modifiés. L'application s'installe avec `pip`, sans Node.js.

Aucune validation humaine n'a encore eu lieu. L'identité visuelle, les droits de ses ressources et l'usage avec un
lecteur d'écran restent à examiner.

## 2. Objectifs initiaux

Donner au moteur une interface qui réponde rapidement à quelques questions : que se passe-t-il, depuis quand,
pourquoi, que faire. L'interface devait suivre le dossier d'identité existant, rester locale, conserver toutes les
protections réseau et ne dupliquer aucune règle de détection.

## 3. Fonctionnalités développées

| Domaine | État | Contenu |
| --- | --- | --- |
| Six modules | Terminé | Voir la [section 12](#12-description-des-six-modules) |
| Accueil, configuration, méthodologie, à propos | Terminé | Import et export YAML avec aperçu, règles de calcul lisibles dans l'application |
| Surveillance | Terminé | Démarrage, arrêt, vérification d'une source ou de toutes |
| Démonstration | Terminé | Six sources simulées, quatre événements à provoquer |
| Actualisation | Terminé | Flux d'événements, sans vérification déclenchée par l'affichage |
| Exports | Terminé | Vérifications, mutations, incidents (CSV et JSON), rapport Markdown, configuration |
| Protection du serveur | Terminé | Session, hôte, origine, CSP, limites. Pas d'audit indépendant |
| Accessibilité | Partiel | Contrôles automatiques et clavier. Lecteur d'écran non essayé |
| GitHub Pages | Préparé | Séparation documentée, rien de publié, comme demandé |

Restent volontairement absents : notifications, comptes, hébergement, connecteurs SQL, prédiction et application
mobile native.

## 4. Skills réellement utilisés

| Skill | Usage pendant la phase 02 |
| --- | --- |
| `dataviz` | Règles des graphiques et contrôle de la palette par son script de validation |
| `design-replica` | Méthode de lecture des maquettes et d'intégration. Ses scripts de comparaison n'ont pas servi |
| `motioncraft` | Principes : mouvements rares, variante réduite. Ses scripts de mesure n'ont pas servi |
| `web-security-compliance-guardian` | Règles du serveur local, analyse statique finale |
| `github-project-architect` | Contrôle des fichiers avant publication |
| `reportwriter-pro` | Règles de rédaction et contrôle de la documentation |

Les skills globaux n'ont pas été modifiés.

## 5. Analyse du dossier d'identité

Le dossier local contient une étude complète : charte, quatre pistes de logo, palette, polices, icônes,
illustrations, jetons CSS, règles graphiques, sept maquettes en 1440 × 900 et deux adaptations de
l'Observatoire. Il recommande la piste A, « Nid-de-pie », et la direction « La Vigie des données ».

Il présente ces choix comme une **proposition à valider** et demande de vérifier les droits avant publication. La
proposition principale a été utilisée, conformément à la demande. Le dossier n'a pas été modifié et les autres
pistes y restent.

## 6. Ressources graphiques intégrées

Logo et symbole, favicon, douze icônes, deux motifs, sept illustrations, trois polices avec leurs licences et les
variables CSS. La liste complète, avec chemins et adaptations, est dans
[l'intégration de l'identité](../design/IDENTITY_INTEGRATION.md#ressources-utilisées).

## 7. Fidélité aux maquettes

La structure, les couleurs, les polices, les icônes et la hiérarchie suivent les maquettes. Les écarts viennent
des fonctions réelles : filtres, actions, bandeau de démonstration, menu secondaire, données réelles. Ils sont
[listés par écran](../design/IDENTITY_INTEGRATION.md#différences-avec-les-maquettes).

La comparaison a été visuelle. Aucune mesure de ressemblance n'a été faite.

## 8. Architecture frontend

React 19.3, TypeScript 5.9, Vite 8.4, React Router 8.5 et TanStack Query 5. Les types viennent du contrat de l'API.
Les graphiques SVG et les styles sont propres au projet. Chaque page est chargée à la demande et les filtres sont
conservés dans l'adresse.

## 9. Architecture backend

FastAPI 0.168 et Uvicorn 0.57, dans le paquet `vigie_server`. Un seul processus sert l'interface, l'API et la
surveillance. Les diagrammes sont dans [WEB_ARCHITECTURE.md](../architecture/WEB_ARCHITECTURE.md).

## 10. Intégration du moteur existant

L'API appelle `VigieEngine` et les lectures de `vigie.analytics`. Les règles de détection n'ont pas été dupliquées.
Le moteur a reçu ce qui lui manquait :

- séries par créneau, vue d'ensemble, journal et lectures paginées ;
- création, remplacement et suppression de protocoles et de sources, aperçu d'un import ;
- export de la configuration sans secret ;
- session de surveillance unique par base (migration 0002).

La ligne de commande garde toutes ses fonctions. Seul changement de comportement : `vigie watch` refuse de démarrer
si la base est déjà surveillée.

## 11. Gestion du planificateur

La surveillance démarre sur demande et dure autant que le processus. Son état est visible partout : arrêtée, en
démarrage, active, en arrêt ou en erreur. Un index unique en base empêche deux planificateurs simultanés. Une
session sans signe de vie pendant 45 secondes peut être reprise, par exemple après un arrêt brutal.

## 12. Description des six modules

| Module | Contenu |
| --- | --- |
| Observatoire | Chiffres clés, Horizon des sources, disponibilité par source, journal filtrable, contrôle de la surveillance |
| Sources | Liste avec recherche, filtres et actions ; fiche détaillée ; formulaire avec essai avant enregistrement |
| Signaux | Disponibilité, latence et percentiles, volume et référence, fraîcheur, contenu, tableaux associés |
| Mutations | Comparaison champ par champ, détail d'un écart, approbation motivée, anciennes références, historique |
| Incidents | Journal filtrable, preuves, chronologie, recommandation, acquittement et clôture |
| Protocoles | Règles effectives, sources utilisatrices, création et modification de protocoles personnels |

## 13. Mode de démonstration

Le vrai moteur vérifie six sources simulées dans une base temporaire. Deux heures d'historique sont rejouées à
l'ouverture, avec une interruption volontaire pour montrer une période non observée. Quatre événements peuvent
être provoqués : changement de type, coupure, baisse de volume, ralentissement. Le bandeau rappelle que les données
sont simulées. Un test vérifie que les sources de l'utilisateur ne sont pas touchées.

## 14. Actualisation des informations

Le serveur détecte les écritures dans la base, y compris celles d'un terminal, et envoie un signal aux pages. Elles
relisent alors ce qu'elles affichent, au plus toutes les deux secondes. Une coupure est annoncée et les dernières
valeurs restent visibles avec leur date. Afficher une page ne déclenche jamais de requête vers une source.

## 15. Sécurité

Le serveur n'écoute que sur `127.0.0.1`. Il exige un jeton renouvelé à chaque démarrage et contrôle l'hôte,
l'origine et la taille de chaque requête. Les protections SSRF du moteur sont inchangées, y compris pour l'essai
d'une source. Le modèle de menace et les risques restants sont dans
[SECURITY.md](../../SECURITY.md#application-web-locale).

L'analyse statique finale signale trois points élevés, examinés et écartés : un secret factice dans un test, un
chargeur dérivé de `SafeLoader` et un `PRAGMA` construit avec une constante. `npm audit` ne signale aucune
vulnérabilité connue. **Il ne s'agit pas d'un audit indépendant.**

## 16. Confidentialité

Aucune donnée ne quitte la machine, hormis les requêtes vers les sources configurées. L'interface ne charge aucune
ressource externe et la télémétrie de FastAPI est désactivée. Les exports contiennent les noms des variables
d'environnement, jamais leurs valeurs. Un test de bout en bout recherche un secret factice dans les exports.

## 17. Accessibilité

L'objectif est WCAG 2.2 AA. Ce qui a été vérifié :

- règles automatiques d'axe (A et AA, versions 2.0 à 2.2) sur 13 pages, en 1440 et 390 pixels : aucune violation ;
- actions principales au clavier seul, retour du focus après une fenêtre ;
- aucun mouvement quand la réduction des animations est demandée ;
- aucun débordement horizontal sur cinq tailles d'écran.

Les outils automatiques ne détectent qu'une partie des problèmes. **Aucun lecteur d'écran n'a été essayé et la
conformité n'est pas établie.** Deux couleurs de graphiques sont proches pour certaines personnes daltoniennes ; des
signes, des hachures et des tableaux compensent.

## 18. Performances

Historiques synthétiques, médianes, Chrome avec cache vidé :

| Sources | Vérifications | Démarrage | Ouverture de l'Observatoire | Signaux sur 30 jours | Mémoire maximale |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 2 880 | 1,9 s | 277 ms | 280 ms | 127 Mo |
| 50 | 14 400 | 1,4 s | 289 ms | 290 ms | 132 Mo |
| 100 | 28 800 | 1,5 s | 324 ms | 412 ms | 138 Mo |
| 10 | 86 400 | 1,7 s | 394 ms | 883 ms | 140 Mo |
| 50 | 100 800 | 1,4 s | 294 ms | 893 ms | 136 Mo |

Pendant la vérification de 100 sources (2,5 s), la liste des sources répond en 107 ms en médiane et 188 ms au
maximum. Le JavaScript commun pèse 400 Ko (125 Ko compressé). Conditions, détail et limites :
[mesures de l'application web](../benchmarks.md#application-web).

## 19. Résultats des tests historiques

Les 307 tests de la phase 01 réussissent, en 26 secondes. Aucun de leurs fichiers n'a été modifié ni supprimé.

## 20. Nouveaux tests

| Ensemble | Tests | Couverture |
| --- | ---: | --- |
| Python, total | 384, dont 77 nouveaux | 96 %, branches comprises |
| Serveur local (`tests/server`) | 57 | compris dans le total |
| Interface (Vitest) | 64 | 86 % des lignes, 85 % des instructions, 79 % des fonctions, 70 % des branches |

Les tests de l'interface utilisent des réponses enregistrées depuis la véritable API. La couverture de l'interface
n'a pas de seuil imposé en CI. La commande `vigie app` elle-même n'est couverte qu'à 46 % par pytest ; les parcours
et l'essai du paquet installé l'exécutent réellement.

## 21. Tests end-to-end

Onze tests Playwright ouvrent l'application compilée avec le serveur et le moteur réels. Tous réussissent dans
Chrome, en 37 secondes.

1. Ajouter une source, la surveiller puis arrêter.
2. Détecter une mutation, la comparer et approuver la structure.
3. Suivre un incident de son ouverture à sa résolution.
4. Appliquer le seuil d'un protocole personnel.
5. Explorer la démonstration sans toucher aux sources de l'utilisateur.
6. Retrouver l'historique après un redémarrage.
7. Exporter l'historique et la configuration sans secret.
8. Refuser les accès étrangers et les adresses interdites.

Les trois autres portent sur l'accessibilité, le clavier et la réduction des animations.

La deuxième exécution de la CI a montré que ces parcours étaient instables. Après correction, la série complète a été
répétée sans échec : 4 fois sous Windows avec Chrome, 6 fois sous Linux avec Chromium sur quatre cœurs et 3 fois
sur deux cœurs.

## 22. Linting

Ruff (analyse et format), ESLint sans avertissement toléré, Prettier et le compilateur TypeScript : aucune erreur.

## 23. Compilation

`npm run build` réussit. Le résultat, 1,4 Mo, est versionné dans `src/vigie_server/static`. La CI le recompile et
échoue s'il diffère. Le paquet Python pèse 1,1 Mo. Il a été installé dans un environnement vierge, où `vigie app`
a servi l'interface et l'API.

## 24. Audit visuel

Trois passes ont été faites par l'IA sur des captures, dans un vrai navigateur.

| Passe | Objet | Corrections principales |
| --- | --- | --- |
| 1. Fidélité | Comparaison avec les maquettes | Densité, alignements, noms tronqués sur l'Horizon |
| 2. Ergonomie | Six tailles d'écran, fenêtres, formulaires | Tableaux en blocs sur mobile, comparateur, lisibilité de l'accueil sur tablette, source proposée par défaut |
| 3. Finition | Contrastes, focus, console | Badges des lignes sélectionnées, focus après une fenêtre, espaces insécables |

Tailles examinées : 1440 × 900, 1920 × 1080, 1280 × 720, 1024 × 768, 768 × 1024 et 390 × 844. À la dernière passe,
aucune erreur de console ni de réseau n'apparaissait. **Cet audit ne remplace pas un regard humain.**

## 25. Captures

Neuf captures de la démonstration sont dans [docs/screenshots](../screenshots/) : `home`, `observatory`, `sources`,
`source-detail`, `signals`, `mutations`, `incidents`, `protocols` et `demo`. Elles se refont avec
`scripts/capture_screens.mjs`. La capture de l'accueil a été réduite à 256 couleurs pour alléger le dépôt.

## 26. Difficultés rencontrées

- **Envois refusés par Chrome.** Les requêtes avec un contenu échouaient dans le navigateur, alors que les tests de
  composants réussissaient. Le client transmettait un flux, ce que Chrome n'accepte pas en HTTP/1.1. Seul l'essai
  dans un vrai navigateur l'a révélé.
- **Sortie de la démonstration.** Les pages continuaient de lire des données en cours de suppression, et la
  démonstration pouvait être préparée à nouveau juste avant le changement de page. Une CI devenue rouge par
  intermittence l'a révélé. Les pages sont désormais fermées d'abord. Deux tests échouent avec l'ancien code.
- **Héritage des protocoles.** Une source modifiée dans l'interface risquait de figer les valeurs de son protocole.
  Seules les valeurs choisies sont désormais enregistrées.
- **Focus perdu** à la fermeture d'une fenêtre. Corrigé et testé.
- **Licences absentes du paquet.** Les notices des polices et des bibliothèques n'étaient pas distribuées avec
  l'interface compilée. Elles sont maintenant sous `/licences/` et accessibles depuis À propos.
- **Exemple incorrect.** L'exemple YAML de la page Configuration oubliait la clé `version`, obligatoire.

## 27. Décisions techniques

- Session par jeton plutôt qu'un serveur local ouvert, même en lecture.
- Un seul planificateur par base, garanti dans la base elle-même.
- Flux d'événements fondé sur `PRAGMA data_version`, pour suivre aussi la ligne de commande.
- Interface compilée versionnée, pour une installation sans Node.js.
- Démonstration sous ses propres adresses, pour ne jamais mélanger deux jeux de données.

Les raisons sont dans [les choix techniques](../architecture/WEB_ARCHITECTURE.md#choix-techniques).

## 28. Décisions graphiques

- Grande illustration réservée à l'accueil, écrans de travail sobres.
- Cinzel limité au titre de l'accueil.
- Un état a toujours un signe, une couleur et un mot.
- Palette d'origine conservée malgré les réserves du contrôle des couleurs.
- Protocoles en lecture seule, modification dans un écran séparé.

## 29. Limites connues

- Une seule personne, sur un seul ordinateur. La surveillance s'arrête avec l'application.
- Les programmes lancés sous le même compte peuvent lire la base sans passer par l'application.
- Les sources d'un réseau privé restent impossibles à surveiller.
- Les heures sont affichées en UTC, sans choix du fuseau.
- Les historiques de 90 jours et les bases de plus de 180 Mo n'ont pas été mesurés.
- Les parcours ont été exécutés dans Chrome et Chromium. Firefox et Safari n'ont pas été essayés.
- macOS n'a pas été essayé.
- Aucune surveillance de longue durée n'a été faite avec l'application.

## 30. Validations humaines restantes

- Identité visuelle, droits et licence des ressources graphiques :
  [liste des décisions](../design/IDENTITY_INTEGRATION.md#décisions-à-valider).
- Relecture du code, en priorité `vigie_server/security` et `vigie/security`.
- Essai avec un lecteur d'écran et avec des personnes qui ne connaissent pas Vigie.
- Surveillance de sources réelles pendant plusieurs semaines.
- Relecture des textes français.

Les validations de la [phase 01](PHASE_01_REPORT.md#25-validations-humaines-restantes) restent aussi à faire.

## 31. Installation

```shell
pip install git+https://github.com/Dakarioo/Vigie.git
```

Python 3.12 ou plus récent suffit. Une base de la version 0.1.0 est mise à jour à la première ouverture.

## 32. Commandes de lancement

```shell
vigie app                  # http://127.0.0.1:8710
vigie app --demo           # ouvre la démonstration
vigie app --monitor        # démarre aussitôt la surveillance
vigie app --port 8800 --no-browser
```

Pour développer : `scripts/start-dev.sh` ou `scripts/start-dev.ps1`. Les deux ont été essayés sous Windows, le
premier avec Git Bash. Voir [CONTRIBUTING.md](../../CONTRIBUTING.md#développer-linterface).

## 33. État de Git

Branche `main`, sans réécriture d'historique. Le travail est découpé par fonctionnalité, de `450942b` au commit qui
contient ce rapport. Aucun autre dépôt n'a été modifié.

## 34. Statut du push

Publié sur la branche `main` de <https://github.com/Dakarioo/Vigie> le 15 décembre 2026, sans push forcé. Le
commit distant a été comparé au commit local après l'envoi. L'installation par `pip` depuis le dépôt public a été
vérifiée dans un environnement vierge, sur le commit `c20cc03`.

## 35. Statut réel de la CI

| Exécution | Commit | Résultat |
| --- | --- | --- |
| [Première](https://github.com/Dakarioo/Vigie/actions/runs/49647597498) | `c20cc03` | Échec : 4 tâches sur 10 |
| [Deuxième](https://github.com/Dakarioo/Vigie/actions/runs/49649557410) | `796d2a7` | Échec : parcours sous Linux |
| [Troisième](https://github.com/Dakarioo/Vigie/actions/runs/49655890546) | `110f3aa` | Réussite des 10 tâches |

- **Première.** Les trois tâches de tests Python ne trouvaient pas un module du dossier `tests`, car la CI lance
  `pytest` et non `python -m pytest`. Sous Linux, l'essai du paquet cherchait la commande par un chemin relatif.
- **Deuxième.** Les parcours avaient réussi à la première exécution. L'instabilité a été reproduite sous Linux : 9
  échecs sur 66. Elle venait du défaut de sortie de la démonstration, d'un sélecteur ambigu et d'un banc de test
  qui arrêtait le serveur avant d'examiner la page.
- **Troisième.** Analyse, tests Python (Ubuntu en 3.12 et 3.14, Windows en 3.12), interface, parcours et paquet
  (Ubuntu et Windows) réussissent.

Aucun test n'a été supprimé ni désactivé, et les parcours ne sont jamais relancés automatiquement. macOS n'est pas
testé. Les exécutions suivantes sont dans l'onglet [Actions](https://github.com/Dakarioo/Vigie/actions).

## 36. Préparation de la phase 03

La phase 03 n'est pas commencée. Les points utiles pour la suite :

- trancher les décisions graphiques et la licence des ressources avant toute communication publique ;
- faire relire la sécurité du serveur local et essayer un lecteur d'écran ;
- décider si la présentation sur GitHub Pages utilisera des réponses enregistrées, seule option sans serveur ;
- fixer un seuil de couverture pour l'interface.

La [feuille de route](../../ROADMAP.md) résume ces intentions.
