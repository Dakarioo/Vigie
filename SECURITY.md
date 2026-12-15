# Sécurité

## Signaler une vulnérabilité

Utilisez un [avis de sécurité privé](https://github.com/Dakarioo/Vigie/security/advisories/new) si cette
fonction est proposée sur le dépôt. Sinon, ouvrez un ticket demandant un contact, **sans décrire la
faille**. Seule la dernière version est corrigée. Aucun délai de réponse n'est garanti.

## Modèle de menace

Vigie envoie des requêtes vers des adresses configurées et traite des réponses qu'il ne maîtrise pas.

| Menace | Protection |
| --- | --- |
| Une URL ou une redirection vise un service interne (SSRF) | Adresses IP vérifiées au moment de la connexion |
| Une source renvoie une réponse énorme ou une archive piégée | Taille limitée pendant la lecture et la décompression |
| Une source renvoie un document conçu pour épuiser la mémoire | Profondeur et nombre de champs limités |
| Un secret fuit par les logs, les rapports ou la base | Seul le nom de la variable est enregistré, messages masqués |
| Un nom de champ contient du code (terminal, Markdown, tableur) | Caractères de contrôle retirés, texte échappé |
| Une configuration YAML contient du code | Chargement sûr, schéma strict, taille limitée à 1 Mo |

La personne qui modifie la configuration et celle qui a accès au compte système sont considérées comme
de confiance. Vigie n'a pas de gestion d'utilisateurs.

## Réseau

- Protocoles `http` et `https` uniquement, sans identifiants dans l'URL.
- Sont refusées les adresses de boucle locale, privées, de lien local, réservées et multidiffusion, y
  compris sous forme IPv6 encapsulant une adresse IPv4, ainsi que l'adresse de service d'Azure. Les
  services de métadonnées cloud (`169.254.169.254`) sont couverts.
- La vérification porte sur l'adresse réellement utilisée : le nom est résolu une fois, toutes les
  adresses obtenues sont contrôlées, puis la connexion s'ouvre vers l'une d'elles. Un changement de
  réponse DNS entre le contrôle et la connexion n'a pas d'effet.
- Chaque redirection est contrôlée de la même façon. Le passage de `https` à `http` est refusé et les
  en-têtes configurés ne sont pas transmis à une autre origine.
- Les certificats TLS sont toujours vérifiés. Aucune option ne permet de désactiver ce contrôle.
- Les variables d'environnement de proxy sont ignorées, car un proxy contournerait ces contrôles.
- Seules les méthodes `GET` et `HEAD` existent. Aucun cookie n'est conservé.

**Exception unique.** `demo_server_port` autorise l'adresse littérale `127.0.0.1` sur un port précis, pour
le serveur de démonstration. Un nom qui se résout en `127.0.0.1` reste refusé. Retirez ce réglage en usage
normal : il permettrait de contacter tout service local écoutant sur ce port.

## Secrets

Les secrets se placent dans des variables d'environnement, référencées par `${NOM}`. Ils sont lus au
moment de la requête et ne sont écrits ni dans la base, ni dans les logs, ni dans les exports. Des tests
automatisés recherchent la valeur d'un secret factice dans tous ces fichiers.

Une valeur en clair est refusée quand le nom de l'en-tête ou du paramètre est reconnu comme sensible.
**Cette reconnaissance repose sur le nom** : un secret placé sous un nom inhabituel ou dans le chemin de
l'URL ne peut pas être détecté.

## Stockage

La base SQLite contient la configuration, les résultats, les structures (noms de champs et types) et des
empreintes. Elle ne contient pas les données reçues. Deux points restent à considérer :

- les noms de champs, et ceux des clés de dictionnaires non déclarés dans `map_paths`, peuvent être
  révélateurs ;
- la base, les logs et les exports ne sont pas chiffrés. Protégez-les par les droits du système.

Ces fichiers sont exclus de Git par le `.gitignore` fourni.

Vigie n'envoie aucune télémétrie et ne contacte que les sources configurées.

## Limites connues

- Les sources d'un réseau privé ne peuvent pas être surveillées : il n'existe pas de liste d'exceptions.
- Derrière un proxy d'entreprise obligatoire, Vigie ne fonctionne pas.
- Une source peut orienter les messages affichés par le choix de ses noms de champs. Ils sont neutralisés
  à l'affichage mais restent des textes non fiables.
- Aucun audit de sécurité externe n'a été réalisé.

## Bonnes pratiques

- Donnez aux jetons les droits de lecture les plus réduits possibles.
- Ne versionnez pas `vigie.yaml` s'il décrit des adresses confidentielles.
- Respectez les conditions d'utilisation et les limites de débit des sources.
- Relisez un export ou un rapport avant de le partager.
