# Feuille de route

| Phase | Contenu | État |
| --- | --- | --- |
| 01. Fondations et moteur | Collecte, contrôles, mutations, incidents, planification, historique, ligne de commande | Développée, voir le [rapport](docs/development/PHASE_01_REPORT.md) |
| 02. Application web | API locale et interface graphique au-dessus du moteur | Non commencée |
| 03. Audit et publication | Revue de sécurité et d'accessibilité, documentation finale, version publiée | Non commencée |

## Phase 02 : intentions

Rien de ce qui suit n'existe dans la version actuelle. Ces choix restent à confirmer.

- API HTTP locale (FastAPI envisagé) appelant le moteur sans dupliquer ses règles.
- Interface inspirée d'un observatoire : les sources seraient placées sur un radar selon leur état.
- Modules envisagés : Observatoire, Sources, Signaux, Mutations, Incidents, Protocoles.
- Palette envisagée : `#101B2A`, `#15283D`, `#63BAEA`, `#E0F2FF`, `#54CDA2`, `#E5AC52`, `#EF8087`.

Le moteur restera utilisable seul, en ligne de commande ou en bibliothèque.

## Hors périmètre à ce stade

Comptes utilisateurs, notifications externes, surveillance distribuée, connecteurs SQL, apprentissage
automatique et hébergement cloud ne sont pas prévus dans les trois phases.
