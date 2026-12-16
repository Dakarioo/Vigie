# Ressources graphiques : origine et droits

Inventaire de toutes les ressources distribuées avec Vigie, dans le paquet Python, sur la démonstration en ligne ou
dans le dépôt. Contrôle du 15 décembre 2026, effectué par l'IA qui assiste le projet à partir des fichiers, de leurs
métadonnées et des registres du dossier d'identité. **Ce n'est ni un avis juridique ni une validation humaine.**

La licence MIT du dépôt couvre le logiciel et sa documentation. Elle ne s'étend pas aux ressources de ce document, qui
suivent les conditions indiquées ici.

## Synthèse

| Famille | Nature | Conditions | Statut |
| --- | --- | --- | --- |
| Polices | Open source, tierces | SIL Open Font License 1.1 | Redistribution permise, notices jointes |
| Logo, symbole, icônes, motifs | Dessins SVG propres au projet, assistés par IA | Droits réservés | Décidé par le propriétaire pour le logo |
| Illustrations | Images générées par IA | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fr) | Décidé par le propriétaire |
| Captures, image de partage | Compositions des éléments précédents | Celles de leurs éléments | Conforme |
| Bibliothèques JavaScript | Logiciels tiers | MIT | Notices jointes |

Aucune ressource d'origine inconnue n'est distribuée. Les images du moodboard, les textures, les cinq autres familles
de polices et les pistes de logo écartées ne sont pas dans le dépôt.

## Polices

| Fichier dans `frontend/src/assets/fonts/` | Auteurs | Source | Notice distribuée |
| --- | --- | --- | --- |
| `cinzel.woff2` | The Cinzel Project Authors | Google Fonts, `ofl/cinzel` | `licences/cinzel-OFL.txt` |
| `source-sans-3.woff2` | Adobe, nom réservé « Source » | Google Fonts, `ofl/sourcesans3` | `licences/source-sans-3-OFL.txt` |
| `ibm-plex-mono.woff2` | IBM Corp., nom réservé « Plex » | Google Fonts, `ofl/ibmplexmono` | `licences/ibm-plex-mono-OFL.txt` |

Emplois : titre de l'accueil, interface, données.

L'OFL permet d'inclure ces polices dans un logiciel et dans une page, avec leur notice, et interdit de les vendre
seules. Une version modifiée ne peut pas garder un nom réservé. La
[FAQ de l'OFL](https://openfontlicense.org/ofl-faq/) (question 2.2) admet le format WOFF2 sous le même nom quand les
données d'origine restent inchangées hors compression.

Les trois fichiers ont été comparés aux originaux table par table : mêmes glyphes, mêmes tracés, mêmes noms et mêmes
métadonnées. Seules diffèrent la somme de contrôle, l'indicateur de compression et la représentation des contours, et
la signature DSIG est retirée, comme le demande ce format. La date interne, que la première conversion changeait, est
désormais conservée.

## Logo, icônes et motifs

| Ressource | Emploi |
| --- | --- |
| `frontend/src/assets/brand/logo-primary.svg` | Accueil, menu |
| `frontend/src/assets/brand/logo-symbol.svg` | Centre de l'Horizon, À propos, README |
| `frontend/public/brand/favicon.svg` et `favicon.ico` | Onglet du navigateur |
| `frontend/src/assets/brand/icons.json` (12 icônes) | Menu et états |
| `frontend/src/assets/motifs/rose.svg` et `relevements.svg` | Bandeau supérieur, pied de l'accueil |

- **Origine** : dossier d'identité de Vigie, étude du 15 décembre 2026.
- **Création** : formes vectorielles écrites en SVG avec l'assistance d'une IA, sur un brief du propriétaire. Les
  lettres du mot « VIGIE » sont des tracés propres au projet, pas une police convertie.
- **Influences** : vocabulaire maritime commun (nid-de-pie, rose des vents). Les registres n'indiquent aucun
  logo ni site pris pour modèle.
- **Droits** : réservés, par décision du propriétaire le 16 décembre 2026 pour le logo et son symbole. Les icônes et les
  motifs n'ont pas reçu de licence de réutilisation et suivent la même règle.
- **Non vérifié** : la disponibilité du nom et du signe comme marque.

## Illustrations

| Fichier dans `frontend/src/assets/illustrations/` | Emploi |
| --- | --- |
| `la-vigie.webp` | Accueil |
| `nouvelle-expedition.webp` | Menu, première utilisation |
| `horizon-degage.webp`, `signal-repere.webp`, `veille-en-cours.webp`, `journal-vierge.webp` | États sans contenu |
| `navigation-interrompue.webp` | Erreurs, page introuvable |

- **Origine** : les deux images d'origine portent une signature C2PA qui indique « ChatGPT », « gpt-image » et la
  mention IPTC d'un contenu créé par un modèle. Les instructions utilisées sont conservées dans le dossier d'identité
  et n'indiquent aucune image fournie en entrée.
- **Compte utilisé** : celui du propriétaire du projet, qui l'a confirmé le 16 décembre 2026.
- **Adaptation** : découpe en six vignettes, réduction et conversion en WebP, qui ne conserve pas la signature.
- **Droits** : les [conditions d'OpenAI pour l'Europe](https://openai.com/policies/eu-terms-of-use/), mises à jour le
  16 janvier 2026, attribuent à l'utilisateur les droits éventuels sur le résultat. Elles préviennent qu'un résultat
  peut ressembler à celui d'une autre personne et interdisent de le présenter comme une œuvre humaine.
- **Licence** : [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/deed.fr), par décision du propriétaire le 16 décembre
  2026. Elle couvre les sept fichiers ci-dessus, y compris ceux de la version 0.2.0, dans la limite des droits qui
  existent sur ces images.
- **Présentation** : la page À propos et ce document indiquent que ces images sont générées par IA.
- **Incertitude** : la protection d'une image générée par le droit d'auteur n'est pas acquise dans tous les pays.

## Captures et image de partage

`docs/screenshots/*.png` montre l'application sur des données simulées. `docs/deployment/social-preview.jpg` est une
copie compressée de l'image du dossier d'identité : symbole, illustration principale et textes en Cinzel et Source
Sans 3.

## Bibliothèques JavaScript

L'interface compilée contient sept bibliothèques sous licence MIT. Leurs notices sont rassemblées à la compilation dans
`licences/bibliotheques.txt`, servi par l'application et par la démonstration en ligne.

## Réutiliser ces ressources

- Les polices se réutilisent selon l'OFL.
- Les illustrations se partagent et s'adaptent, même à des fins commerciales, en citant leur auteur, la licence et les
  modifications éventuelles. Par exemple : « Illustration de Vigie, Antonin Cavory-Dupuis, générée par IA,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fr) ».
- Une copie du dépôt peut contenir le logo, les icônes et les motifs comme partie de Vigie. Aucune autre autorisation
  n'est donnée. Une version dérivée devrait utiliser son propre nom et son propre logo.
- Les captures et l'image de partage montrent le logo : la licence des illustrations ne s'étend pas à lui.

## Décisions du propriétaire

- [x] Confirmer que le compte utilisé pour les illustrations est bien le sien (16 décembre 2026).
- [x] Choisir les conditions du logo (droits réservés) et des illustrations (CC BY 4.0), le 16 décembre 2026.
- [ ] Faire rechercher la disponibilité du nom et du signe avant un usage commercial.
