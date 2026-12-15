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
| Un site ouvert dans le navigateur appelle l'application locale | Hôte, origine et session contrôlés |
| Un autre programme ou utilisateur de la machine appelle l'application | Jeton aléatoire exigé, même en lecture |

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

## Application web locale

`vigie app` écoute uniquement sur `127.0.0.1`. Aucune option ne permet d'écouter sur une autre adresse. Une
adresse locale n'est pas une protection suffisante : tout programme de la machine peut s'y connecter, et toute
page web peut essayer. Chaque requête passe donc par ces contrôles :

- **Session.** Un jeton aléatoire de 256 bits est créé à chaque démarrage. L'adresse affichée dans le terminal
  l'échange contre un cookie `HttpOnly` et `SameSite=Strict`. Toute l'API l'exige, sauf la sonde `health`, qui ne
  donne que la version.
- **Hôte.** Seuls `127.0.0.1` et `localhost`, avec le bon port, sont acceptés. Un domaine hostile qui pointe vers
  la machine est refusé.
- **Origine.** Une requête envoyée par un autre site ou un autre port est refusée. Une modification sans origine
  connue l'est aussi. Aucun en-tête CORS n'est émis.
- **Contenu.** La politique de sécurité (CSP) n'autorise que les fichiers de l'application, sans script en ligne
  ni intégration dans une autre page. Les textes reçus des sources sont toujours affichés comme du texte.
- **Limites.** Taille des requêtes, nombre de flux et fréquence des vérifications, des essais et des exports.

Les adresses saisies dans l'interface suivent les mêmes règles réseau que la ligne de commande, y compris le bouton
d'essai d'une source. Le moteur de la démonstration peut contacter son propre serveur simulé, sur un seul port. Le
moteur principal n'hérite pas de cette autorisation.

L'interface n'affiche et n'exporte que les noms des variables d'environnement. Une valeur en clair reconnue comme
sensible est refusée à la saisie.

### Risques restants

- **Les programmes lancés sous votre compte** peuvent lire la base et les fichiers sans passer par l'application.
  Le jeton ne protège pas contre eux.
- **L'adresse d'ouverture contient le jeton.** Elle apparaît dans le terminal et peut être visible dans la liste
  des processus au moment où le navigateur s'ouvre. Sur une machine partagée, utilisez `--no-browser` et ouvrez
  l'adresse vous-même. Le jeton cesse d'être valable à l'arrêt.
- **Les extensions du navigateur** autorisées sur toutes les pages peuvent lire l'application.
- La connexion locale n'est pas chiffrée. Un administrateur de la machine peut l'observer.
- Rediriger le port vers un réseau (tunnel, proxy, conteneur) sort de l'usage prévu et n'est pas protégé.
- L'option de développement `--dev-origin`, absente de l'aide, autorise une origine supplémentaire. Ne l'utilisez
  pas en usage normal.

## Démonstration en ligne

La démonstration publiée sur GitHub Pages est un ensemble de fichiers statiques. Elle n'a ni serveur, ni compte, ni
secret, et n'accepte aucune modification.

- Elle ne contient pas le code qui parle au serveur local, et le paquet ne contient pas la démonstration. Un contrôle
  le vérifie avant chaque publication.
- Sa politique de contenu n'autorise que ses propres fichiers. Elle ne peut contacter ni une source, ni `vigie app`
  sur l'ordinateur du visiteur.
- Ses données viennent de sources simulées. Le générateur refuse les adresses publiques, les chemins de la machine et
  les valeurs qui ressemblent à un secret.
- Les protections du serveur local n'ont pas été modifiées pour elle.

GitHub, qui l'héberge, enregistre l'adresse IP des visiteurs à des fins de sécurité. GitHub Pages ne permet pas de
choisir les en-têtes HTTP : la page peut donc être affichée dans un autre site.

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

Le logiciel n'envoie aucune télémétrie et ne contacte que les sources configurées.

## Limites connues

- Les sources d'un réseau privé ne peuvent pas être surveillées : il n'existe pas de liste d'exceptions.
- Derrière un proxy d'entreprise obligatoire, Vigie ne fonctionne pas.
- Une source peut orienter les messages affichés par le choix de ses noms de champs. Ils sont neutralisés
  à l'affichage mais restent des textes non fiables.
- Aucun audit de sécurité indépendant n'a été réalisé, ni du moteur, ni de l'application web.

## Bonnes pratiques

- Donnez aux jetons les droits de lecture les plus réduits possibles.
- Ne versionnez pas `vigie.yaml` s'il décrit des adresses confidentielles.
- Respectez les conditions d'utilisation et les limites de débit des sources.
- Relisez un export ou un rapport avant de le partager.
