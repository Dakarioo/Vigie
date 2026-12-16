# Rapport final

Phase 03 : vérification, démonstration en ligne et publication. Travaux des 15 et 16 décembre 2026, réalisés par Claude
Code à la demande du propriétaire. Les résultats ci-dessous ont été obtenus pendant cette phase, sauf mention contraire.
Les rapports des phases [01](PHASE_01_REPORT.md) et [02](PHASE_02_REPORT.md) restent la référence pour le moteur et
l'application.

## 1. Résumé

L'application locale est inchangée dans son périmètre et entièrement revérifiée. Une démonstration statique, construite à
partir de la même interface et de résultats calculés par le vrai moteur, est prête pour GitHub Pages.

La mise en ligne attend l'activation de GitHub Pages par le propriétaire. La version 0.2.0 sera publiée ensuite.

## 2. État initial du dépôt

Commit `0b3e5ae` sur `main`, identique sur GitHub. 358 fichiers suivis, 40 commits, une seule branche, aucun tag, aucune
version publiée. CI verte (10 tâches). Les suites existantes ont été relancées avant toute modification : 384 tests Python
et 64 tests de l'interface réussis.

## 3. Fichiers publiés

Contrôle des fichiers suivis et de tout l'historique Git : aucun secret, aucune clé privée, aucune base, aucun
chemin personnel ni adresse électronique dans les fichiers. Les valeurs signalées par les outils sont des secrets factices
utilisés par les tests.

## 4. Installation depuis un clone vierge

Sur `0b3e5ae`, dans un environnement neuf et sans Node.js : clone, puis `pip install git+https://…`, puis
`vigie --version`, `--help`, `init`, `status`, `demo run` et ouverture de l'application. Aucun échec.

Même essai sur `a167c9d`, avec en plus tous les contrôles de la partie 19 : aucun échec.

## 5. Corrections

| Défaut | Correction |
| --- | --- |
| L'interface locale attendait le retour d'Internet pour relire ses données | Requêtes indépendantes de l'état du réseau, avec un test |
| Entrées du journal omises quand plusieurs vérifications partagent le même instant, en limite de page. Révélé par la comparaison de la démonstration avec l'API, sous Windows en CI | Lecture complète du dernier instant, avec un test à toutes les tailles de page |
| Deux filtres modifiés très vite : le premier changement était perdu. Révélé par la CI sur une machine lente | Modification à partir de l'adresse réelle, avec un test |
| Noms des sources superposés dans l'Horizon en 390 px | Affichés seulement si la largeur le permet |
| Trace d'erreur dans le terminal Windows à la fermeture d'une page | Cette erreur précise est ignorée, les autres restent signalées, avec un test |
| Lien vers une définition de la méthodologie : le focus revenait au titre de la page | Focus placé sur la définition |
| Date interne des polices modifiée à la conversion | Conversion refaite, compression seule |
| Droits des ressources graphiques incomplets | Inventaire, notice dans le paquet et dans la page À propos |

## 6. Ressources graphiques

Inventaire complet dans [ASSET_LICENSES.md](../design/ASSET_LICENSES.md). Aucune ressource d'origine inconnue. Les polices
sont sous OFL 1.1 et leurs notices sont distribuées. Les illustrations portent la signature d'un générateur d'images,
dont les conditions attribuent le résultat à l'utilisateur. Le logo et les illustrations n'ont pas de licence de
réutilisation : ce choix revient au propriétaire. Ce contrôle n'est pas un avis juridique.

## 7. Architecture Local et Demo

Une seule application React. `VITE_APP_MODE` choisit à la compilation l'origine des données : serveur local ou fichiers
enregistrés. Les deux résultats sont écrits dans des dossiers différents et un contrôle refuse tout mélange. Détails dans
[l'architecture web](../architecture/WEB_ARCHITECTURE.md#deux-distributions-une-interface).

## 8. Génération des scénarios

`scripts/generate_demo_data.py` lance le moteur sur six sources servies par `127.0.0.1`, puis enregistre les réponses de
l'API. Aucune adresse publique n'est contactée et les protections réseau restent actives. Durée : environ 35 secondes.
Résultat : 12 états, 109 fichiers, 6,6 Mo.

## 9. Fonctionnement de la démonstration

Sept scénarios : horizon stable, mutation de schéma, source indisponible, baisse de volumétrie, ralentissement, retour à
la normale, période non observée. Les six modules, les filtres, les tris, les graphiques, les exports et les liens
directs fonctionnent. Une mutation peut être acquittée, approuvée ou rétablie : chaque suite est un autre état calculé
par le moteur. Un bandeau permanent rappelle que les données sont simulées.

## 10. Vérification des résultats

- Le générateur compare chaque état à ce qui est attendu (incidents, mutations, disponibilités) et s'arrête au moindre
  écart.
- Chaque fichier est relu avec les modèles de l'API et une empreinte.
- 117 réponses de la vraie API sont comparées à celles de la démonstration : aucune différence.

## 11. README

Réécrit en 109 lignes : démonstration, présentation, origine, fonctionnalités, modules, une capture, installation,
technologies, limites et licence. Les détails sont restés dans `docs/`.

## 12 à 15. Tests et couverture

| Suite | Résultat | Couverture |
| --- | --- | --- |
| Python | 410 réussis, dont 384 antérieurs | 96,49 % |
| Interface | 208 réussis, dont 64 antérieurs | 88,25 % des lignes, 74,42 % des branches |
| Parcours sur l'application locale | 11 réussis | |
| Parcours sur le site statique | 22 réussis | |

Aucun test supprimé ou affaibli. Le seuil Python reste à 85 %. Un seuil a été ajouté pour l'interface : 85 % des lignes et
des instructions, 78 % des fonctions, 72 % des branches.

## 16. Sécurité

Contrôle réalisé par la même IA que le code. **Ce n'est pas un audit indépendant.**

- Protections locales inchangées : session, hôte, origine, refus des adresses privées. Elles ont été essayées de nouveau
  sur l'application lancée.
- `npm audit` et `pip-audit` : aucune vulnérabilité connue.
- Analyse statique : les signalements élevés ont été relus. Ce sont un chargeur YAML sûr, une valeur constante dans un
  réglage SQLite et des secrets factices de test.
- Site statique : aucune requête externe, aucun cookie, aucun stockage. Politique de contenu limitée à ses fichiers.
- Workflows : actions épinglées par empreinte, droit d'écriture limité aux tâches de publication.
- Mentions ajoutées à la page À propos du site : éditeur et hébergeur.

## 17. Audit visuel

Les deux versions ont été regardées en 1440 × 900, 1920 × 1080, 1280 × 720 et 390 × 844, par l'IA, sur des captures. Deux
défauts ont été trouvés et corrigés en 390 pixels. Sous 1500 pixels, la dernière colonne des sources ou des incidents
pouvait être coupée : elle tient maintenant, de 1280 à 1920 pixels, dans les deux versions.

Accessibilité : règles automatiques axe (WCAG 2.2 AA) sans erreur sur chaque écran des deux versions, parcours au clavier
et mouvement réduit testés. Aucune conformité complète n'est annoncée, et aucun lecteur d'écran n'a été utilisé.

## 18. Performances

Démonstration, sans compter le réseau : accueil en 182 ms, modules en 43 à 254 ms, changement de scénario en 49 ms.
L'accueil transfère 670 Ko. Conditions et détails dans [les mesures](../benchmarks.md#démonstration-en-ligne). Les mesures
de l'application locale n'ont pas été refaites.

## 19. Mode local

Essayé sur l'application lancée : version, aide, `demo run`, `app`, `app --demo`, `app --monitor`, création, désactivation
et suppression d'une source, exports, persistance après redémarrage, base commune avec la ligne de commande, refus d'un
second planificateur, refus d'une requête sans session ou d'une autre origine, refus de quatre adresses interdites, arrêt
propre en 0,5 seconde.

## 20. GitHub Pages

Pages n'est pas encore activé sur le dépôt : l'adresse publique répondait 404 au début de la phase. Cette activation
demande les droits du propriétaire, qu'aucun outil disponible ici ne possède. Les étapes sont dans
[GITHUB_PAGES.md](../deployment/GITHUB_PAGES.md#activer-la-publication).

## 21. Paquet

Wheel de 1,1 Mo et archive source de 2 Mo. Ni démonstration en ligne, ni données enregistrées, ni fichier de
correspondance dans leur contenu.

## 22. CI

[10 tâches sur 10 réussies](https://github.com/Dakarioo/Vigie/actions/runs/49735073058) sur `a167c9d` : Linux et Windows,
Python 3.12 et 3.14. La démonstration est aussi
[construite et testée](https://github.com/Dakarioo/Vigie/actions/runs/49735073075) par son propre workflow.

Trois passages précédents avaient échoué. Ils ont révélé deux défauts du produit (journal et filtres, partie 5) et trois
tests qui supposaient une machine rapide. Les suites ont ensuite été répétées sur une machine volontairement surchargée :
5 fois pour l'interface et les parcours en ligne, 4 fois pour les parcours locaux, sans échec.

## 23 et 24. Version et publication

La version déclarée est 0.2.0 dans le paquet, l'interface et le journal. Aucun tag ni aucune version GitHub n'existe
encore. La publication attend que la démonstration en ligne soit accessible.

## 25. Commits

| Commit | Contenu |
| --- | --- |
| `c1a3ee4` | Fermeture d'une page sous Windows |
| `fd8274b` | Origine et droits des ressources graphiques |
| `f3b08ea` | Génération des scénarios |
| `f8315ad` | Interface pour les données enregistrées |
| `a6cbd17` | Workflows de la démonstration et des versions |
| `c0f533b` | README et documentation |
| `35ec329` | Entrées simultanées du journal |
| `5d2ef5c`, `a167c9d` | Tests indépendants de la vitesse de la machine |
| `4c3b436` | Filtres modifiés très vite |

## 26. Limites connues

- La démonstration en ligne ne surveille rien et ne montre que les états enregistrés.
- GitHub Pages ne permet pas de choisir les en-têtes HTTP : la page peut être affichée dans un autre site.
- Vigie n'a pas été essayé sous macOS.
- L'écart entre le vert et le rose des graphiques est faible pour certaines formes de daltonisme. Un signe et un tableau
  doublent toujours la couleur.

## 27. Validations humaines restantes

- Relire le code, en priorité `security` et les règles de détection.
- Confirmer l'origine des illustrations et choisir la licence du logo et des images.
- Essayer l'application avec un lecteur d'écran et avec de nouveaux utilisateurs.
- Surveiller des sources réelles pendant plusieurs semaines.

## 28. Blocages

Activation de GitHub Pages et réglages de présentation du dépôt, réservés au propriétaire.

## 29. Statut final

Logiciel et démonstration prêts et testés. Mise en ligne et version publiée en attente.
