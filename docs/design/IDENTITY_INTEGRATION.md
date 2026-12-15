# Intégration de l'identité visuelle

L'application reprend la proposition principale du dossier d'identité de Vigie, « La Vigie des données »,
étude 01 du 15 décembre 2026. Ce dossier est local et distinct du dépôt. Il reste la source de référence et n'a
pas été modifié. Seules les ressources utilisées par l'interface sont copiées ici.

Les chemins de la première colonne des tableaux sont relatifs au dossier d'identité, ceux de la deuxième à
`frontend/`.

## Ressources utilisées

| Original | Dans l'application | Adaptation | Emploi |
| --- | --- | --- | --- |
| `logos/proposition-principale/logo-primary.svg` | `src/assets/brand/` | Aucune | Accueil, menu |
| `logos/proposition-principale/logo-symbol.svg` | `src/assets/brand/` | Aucune | Centre de l'Horizon, À propos |
| `logos/proposition-principale/favicon.svg` et `.ico` | `public/brand/` | Aucune | Onglet du navigateur |
| `iconographie/*.svg` (12 icônes) | `src/assets/brand/icons.json` | Tracés extraits, couleur héritée du texte | Menu et états |
| `motifs/rose.svg` | `src/assets/motifs/` | Aucune | Bandeau supérieur |
| `motifs/relevements.svg` | `src/assets/motifs/` | Aucune | Pied de l'accueil |
| `illustrations/principale/la-vigie.png` | `src/assets/illustrations/la-vigie.webp` | WebP, qualité 84 | Accueil seulement |
| `illustrations/etats/*.png` (6 vignettes) | `src/assets/illustrations/*.webp` | WebP, 480 px, qualité 82 | États vides, erreurs, menu |
| `typographies/fonts/` : Cinzel, Source Sans 3, IBM Plex Mono | `src/assets/fonts/*.woff2` | WOFF2, tous les caractères conservés | Marque, interface, données |
| `licenses/` : notices des trois polices | `public/licences/` | Aucune | Distribuées avec les polices |
| `design-system/tokens.css` | `src/styles/tokens.css` | Copie avec un commentaire d'en-tête | Couleurs, espaces, rayons, durées |

[scripts/import-identity.py](../../scripts/import-identity.py) effectue toutes ces conversions. Les chartes, les
règles graphiques, le ton rédactionnel et les sept maquettes ont servi de référence sans être copiés.

Les trois autres pistes de logo, les cinq autres familles de polices, les textures, le moodboard, le fichier
Blender et les visuels GitHub restent dans le dossier d'origine. Ils ne sont pas nécessaires à l'interface.

## Des variables à l'interface

Les feuilles de style n'utilisent que les variables de l'identité. Les quelques fonds ajoutés dans `base.css` en
sont dérivés par transparence.

| Variables d'origine | Emploi |
| --- | --- |
| `--vigie-fond`, `--vigie-noir`, `--vigie-surface` | Page, menu, panneaux |
| `--vigie-filet`, `--vigie-contour` | Séparateurs, limites des champs et des boutons |
| `--vigie-texte`, `--vigie-secondaire` | Texte principal, texte d'appui |
| `--vigie-accent`, `--vigie-action` | Action principale, page active, liens |
| `--vigie-succes`, `--vigie-alerte`, `--vigie-erreur`, `--vigie-info`, `--vigie-inconnu` | États, toujours avec un signe et un mot |
| `--vigie-courbe`, `--vigie-ecume` | Séries des graphiques |
| `--vigie-police-marque` | Titre de l'accueil seulement |
| `--vigie-police-ui`, `--vigie-police-data` | Interface, valeurs et dates |
| `--vigie-rail`, `--vigie-marge`, `--vigie-gouttiere` | Grille des écrans |
| `--vigie-anneau` | Focus du clavier |
| `--vigie-rapide`, `--vigie-panneau`, `--vigie-signal`, `--vigie-brumeDuree` | Quatre durées de mouvement |

## Deux niveaux d'expression

- **Immersif.** L'accueil montre la grande illustration, le titre en Cinzel et une brume qui se lève une fois.
- **Opérationnel.** Les écrans de travail gardent le menu, les couleurs, les icônes et les filets. La gravure n'y
  apparaît que dans le menu et dans les états sans contenu.

Les mouvements sont rares : la brume, l'ouverture d'un panneau et un halo pendant une vérification réelle. Ils
disparaissent quand le système demande de réduire les animations.

## Différences avec les maquettes

| Écran | Différence | Raison |
| --- | --- | --- |
| Tous | Données réelles ou simulées par le moteur à la place des exemples fictifs | Les exemples de l'étude ne doivent pas devenir des résultats |
| Tous | Bandeau en mode démonstration | Ne jamais confondre données simulées et sources surveillées |
| Tous | Menu secondaire : Configuration, Méthodologie, À propos | Écrans demandés, absents des maquettes |
| Tous | Heures en UTC | Même fuseau que la base et les exports |
| Accueil | Deux actions : l'Observatoire et la démonstration | Proposer un essai sans configuration |
| Observatoire | Boutons de surveillance, journal filtrable, disponibilité par source | Fonctions réelles |
| Sources, Incidents | Recherche, filtres, tri, pagination, actions | Usage au-delà de quelques lignes |
| Signaux | Contenu invalide distingué d'un échec, tableau sous chaque graphique | Exactitude et accessibilité |
| Mutations | Comparaison à la référence ou à la structure précédente, historique | Deux questions différentes |
| Protocoles | Lecture seule, édition dans un formulaire séparé | Éviter une modification accidentelle |
| Mobile | Menu repliable, tableaux présentés en blocs | Une seule maquette mobile existait, pour l'Observatoire |

La comparaison a été faite à l'œil, écran par écran, en 1440 × 900. Aucun pourcentage de ressemblance n'a été
calculé, car les contenus diffèrent.

## Couleurs des graphiques

Les couleurs de séries viennent de l'identité. Un outil de contrôle a été utilisé sur le fond des panneaux :

- le contraste des couleurs testées avec le fond est suffisant ;
- l'écart entre le vert « disponible » et le rose « échec » est **insuffisant** pour certaines formes de daltonisme ;
- plusieurs couleurs sortent des plages de clarté et de saturation recommandées par cet outil.

La palette a été conservée. Un échec porte donc toujours une croix, une période non observée des hachures, et
chaque graphique possède une légende et un tableau.

## Droits

- **Polices** : licence SIL Open Font 1.1. Les notices accompagnent l'application, sous `/licences/`.
- **Logo, icônes, motifs et illustrations** : créations du projet réalisées avec assistance d'une IA. Le dossier
  d'identité ne leur attribue **aucune licence propre** et demande de valider leurs droits de diffusion. Leur
  présence dans le dépôt répond à la demande du propriétaire pour la phase 02.
- **Nom et symbole** : leur disponibilité en tant que marque n'a pas été recherchée.

## Décisions à valider

Le dossier d'identité présente ses choix comme des propositions. Leur intégration ne vaut pas validation.

- [ ] La piste A (Nid-de-pie) et sa version réduite pour l'onglet.
- [ ] Le degré de présence de la gravure et des accents en laiton.
- [ ] Les trois familles de polices.
- [ ] La licence et les conditions d'usage du logo et des illustrations.
- [ ] Le vert et le rose des graphiques, au regard du contrôle ci-dessus.
- [ ] Les différences avec les maquettes listées plus haut.

## Mettre à jour les ressources

```shell
uv run --with pillow --with fonttools --with brotli python scripts/import-identity.py ../Identite_Vigie
cd frontend && npm run build
```

Le résultat est à relire avant d'être publié. Une nouvelle compression peut modifier un fichier sans changement
visible.
