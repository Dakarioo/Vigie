import{ct as e,et as t,rt as n,st as r,tt as i,w as a}from"./index-BEvmvZ3V.js";import{n as o}from"./project-BmOey3Z-.js";var s=e(r(),1),c=`# Méthodologie

Ce document définit ce que Vigie mesure, comment une alerte est décidée et ce que les résultats ne
permettent pas d'affirmer. Les valeurs par défaut et leur réglage sont dans
[docs/configuration.md](docs/configuration.md).

## Résultat d'une vérification

Chaque vérification aboutit à un seul résultat.

| Résultat | Signification | Compte dans la disponibilité |
| --- | --- | --- |
| Disponible | Statut accepté et contenu exploitable | oui, en succès |
| Disponible, contenu invalide | La source répond, mais la réponse est illisible, d'un autre format ou trop volumineuse | oui, en succès |
| Indisponible | Erreur DNS, TLS ou réseau, délai dépassé, statut refusé, redirections en boucle | oui, en échec |
| Non réalisée | Vérification reportée, interrompue, concurrente, ou cible locale refusée | non |
| Indéterminée | La source redirige vers une destination que Vigie refuse de contacter | non |

Une réponse HTTP 200 contenant une page de maintenance est donc « disponible, contenu invalide » :
la disponibilité n'est pas touchée, mais un incident de contenu s'ouvre.

## Disponibilité

\`disponibilité = vérifications joignables / vérifications évaluables\`

Les vérifications non réalisées et indéterminées sont exclues des deux termes : elles ne disent rien
de la source. Sans aucune vérification évaluable, la disponibilité est inconnue et non égale à zéro.

Il s'agit d'une proportion de vérifications, pas d'une durée. Une panne survenue entre deux
vérifications n'est pas vue. C'est pourquoi une interruption est décrite par deux bornes :

- la durée observée, du premier au dernier échec ;
- la durée maximale, du dernier succès précédent au premier succès suivant.

La durée réelle se situe entre les deux, sous réserve que la source ne se soit pas rétablie entre
deux échecs.

## Latence

La latence va de l'envoi de la requête à la lecture du dernier octet de la réponse. Elle comprend la
résolution DNS, la connexion et la négociation TLS lorsqu'une nouvelle connexion est nécessaire,
ainsi que les redirections suivies. Elle exclut les tentatives précédentes, les attentes entre
tentatives, le temps d'attente dans la file de Vigie et l'analyse du contenu. Une horloge monotone
est utilisée.

Les connexions inactives sont conservées 30 secondes. Une vérification isolée paie donc une
connexion complète, ce qu'un intervalle plus court peut éviter.

Seules les réponses obtenues entrent dans les statistiques. Une source souvent en délai dépassé peut
ainsi afficher une latence médiane correcte : lisez toujours la latence avec la disponibilité.

### Percentiles

La méthode est l'interpolation linéaire entre rangs (type 7 de Hyndman et Fan, valeur par défaut de
NumPy, \`PERCENTILE.INC\` dans Excel). Pour \`n\` mesures triées, le percentile \`p\` se lit au rang \`(n - 1) × p / 100\`.

Un percentile élevé calculé sur peu de mesures se confond avec le maximum. Vigie le marque comme
« indicatif » en dessous de 20 mesures pour P95 et de 100 mesures pour P99.

## Empreintes

Trois empreintes SHA-256 sont calculées. Le contenu lui-même n'est jamais conservé.

| Empreinte | Portée | Usage |
| --- | --- | --- |
| Brute | Octets de la réponse décompressée | Comparaison pour le format \`http\` |
| Normalisée | Document JSON canonique ou valeurs CSV | Savoir si les données ont changé |
| Structurelle | Chemins et types du schéma | Savoir si la structure a changé |

La normalisation JSON trie les clés et supprime les espaces, mais conserve l'ordre des tableaux, car
il peut avoir un sens. En CSV, le séparateur, les guillemets et les fins de ligne n'ont pas d'effet.
Les champs listés dans \`volatile_paths\` sont retirés avant le calcul, par exemple une date de
génération qui change à chaque appel.

## Normalisation des schémas

### JSON

Chaque valeur est rattachée à un chemin : \`$.products[].price\` désigne le champ \`price\` de tous les
éléments de \`products\`. Tous les éléments sont examinés, sans échantillonnage. Pour chaque chemin,
Vigie retient :

- les types observés hors valeurs nulles. Un champ vu comme entier et comme décimal est un nombre ;
- la présence, c'est-à-dire la part des objets parents qui contiennent ce champ ;
- la part de valeurs nulles parmi ses apparitions.

| Cas | Traitement |
| --- | --- |
| Types multiples | Tous conservés : \`entier ou texte\` |
| Champ optionnel | Présence inférieure à 100 %, sans alerte si elle était déjà partielle |
| Champ toujours nul | Type inconnu. Le premier type observé ensuite n'est pas un changement de type |
| Tableau vide | Le contenu n'est pas observé. Ses champs ne sont jamais déclarés supprimés |
| Objet servant de dictionnaire | À déclarer dans \`map_paths\` : \`$.rates{}\` remplace une clé par devise |
| Document très profond ou très large | Analyse limitée à 20 niveaux, refusée au-delà de 2 000 champs |

### CSV

Le séparateur est choisi parmi la virgule, le point-virgule, la tabulation et la barre verticale. Les
types sont déduits de toutes les valeurs d'une colonne : booléen, entier, nombre, date ISO, date et
heure ISO, sinon texte. Une valeur comme \`07100\` reste du texte, car un zéro initial indique un code
et non une quantité. Les dates d'un autre format sont traitées comme du texte.

Une ligne dont le nombre de cellules diffère de l'en-tête est mal formée. Au-delà de 5 % de lignes
mal formées, le contenu est invalide.

### Ce que contient l'empreinte structurelle

Elle ne couvre que les chemins et les types. La présence et les valeurs nulles dépendent des données
du jour : elles sont comparées séparément, sinon l'empreinte ne serait jamais stable.

## Détection des mutations

Chaque observation valide est comparée à deux références.

1. **L'observation valide précédente** répond à « qu'est-ce qui vient de changer ? ». La mutation est
   historisée une seule fois.
2. **La référence approuvée** répond à « la source est-elle conforme à ce que mes traitements
   attendent ? ». L'écart reste signalé tant qu'il dure. Lui seul ouvre des incidents.

| Mutation | Gravité par défaut |
| --- | --- |
| Structure modifiée (un objet ou un tableau devient autre chose, ou l'inverse) | critique |
| Champ supprimé, présent dans toutes les observations de la référence | élevée |
| Champ supprimé, déjà optionnel | faible |
| Type modifié | élevée |
| Entier devenu décimal | faible |
| Toutes les valeurs deviennent nulles | élevée |
| Type supplémentaire | moyenne |
| Séparateur ou encodage CSV modifié | moyenne |
| Premières valeurs nulles, présence devenue partielle, ordre des colonnes modifié | faible |
| Champ ajouté | faible |
| Type disparu, champ découvert dans une partie auparavant vide, variation de présence | information |

Les mutations de gravité moyenne ou plus ouvrent un incident (\`incident_min_severity\`). Les gravités
se modifient par type de mutation.

Trois règles limitent les fausses alertes :

- un champ n'est supprimé que si son parent a réellement été observé ;
- les champs situés sous un élément ajouté, supprimé ou restructuré sont couverts par cette seule
  mutation ;
- un renommage est une hypothèse, ajoutée à la suppression et à l'ajout. Elle exige le même parent,
  les mêmes types et un nom proche ou, en CSV, la même position.

Au-delà de 10 écarts, un seul incident groupé est ouvert.

## Références approuvées

La première observation valide et non vide devient la référence initiale. Ensuite, la référence ne
change que sur décision de l'utilisateur (\`vigie schemas approve\`), avec une note facultative. Les
anciennes références restent consultables.

Une réponse invalide, vide ou interrompue ne remplace jamais ni la référence, ni la dernière
observation valide. Une réponse vide ne confirme ni n'infirme un écart : l'incident en cours reste
ouvert sans nouvelle occurrence.

Approuver une version résout les incidents de structure qu'elle explique. Une version ancienne peut
être approuvée ; les écarts restants avec la dernière observation sont alors signalés.

Conséquence à connaître : si la source était déjà défectueuse lors de la première vérification, ce
défaut fait partie de la référence initiale. Consultez-la avec \`vigie schemas show\`.

## Volumétrie

Le volume est le nombre d'enregistrements **reçus** dans la réponse. Le total **annoncé** par une API
paginée est une mesure distincte (\`total_path\`). Sans \`records_path\`, Vigie ne compte que les cas sans
ambiguïté : un tableau à la racine, ou un objet contenant un seul tableau. Sinon le volume est
inconnu, jamais deviné.

La référence est la médiane des 5 derniers volumes acceptés. Un volume en anomalie n'entre pas dans
cette fenêtre : une baisse durable reste donc visible au lieu de devenir la nouvelle norme. Si elle
est légitime, \`vigie volumes approve\` l'accepte.

\`variation = (volume - référence) / référence\`

Depuis une référence nulle, la variation relative n'existe pas. Seul l'écart absolu est affiché et les
seuils en pourcentage ne s'appliquent pas. \`min_records\` et \`max_records\` restent utilisables.

Un changement progressif, sous le seuil à chaque étape, déplace lentement la référence et n'est pas
détecté. \`min_records\` couvre ce cas.

## Fraîcheur

La fraîcheur est l'âge des données selon une date fournie **par la source** : l'en-tête
\`Last-Modified\`, un champ du document, ou la date la plus récente parmi les enregistrements. Vigie
n'utilise jamais la date de collecte comme substitut. Sans date exploitable, la fraîcheur est « non
évaluable ».

Une date située plus de 5 minutes dans le futur n'est pas utilisée. Une date sans fuseau suit le
réglage \`timezone\` (UTC par défaut). Sans seuil configuré, l'âge est affiché et n'alerte pas.

\`Last-Modified\` décrit souvent le fichier et non les données : un fichier régénéré chaque nuit avec
des données anciennes paraît récent. Préférez un champ des données quand il existe.

## Contenu

Un contenu modifié est une information, pas un incident. Un contenu inchangé n'alerte que si
\`unchanged_alert_after_seconds\` est défini, et l'alerte parle d'une « absence potentielle
d'actualisation » : beaucoup de référentiels restent légitimement identiques pendant des mois.

## Réponses 304

Vigie renvoie les validateurs HTTP (\`ETag\`, \`Last-Modified\`) de la dernière réponse valide. Une
réponse 304 certifie que le contenu n'a pas changé : les contrôles sont réévalués sur la dernière
observation, l'âge des données continue de croître et les incidents de structure restent ouverts.
Aucune nouvelle mesure de volume n'est enregistrée.

## Incidents

Un incident correspond à une règle, sur une source, pour un défaut précis. Une contrainte d'unicité en
base empêche deux incidents actifs identiques.

| Événement | Condition |
| --- | --- |
| Ouverture | \`consecutive_failures\` échecs consécutifs : 2 pour la disponibilité, 3 pour la latence, 1 ailleurs |
| Mise à jour | Le défaut est de nouveau observé : le compteur d'occurrences augmente |
| Acquittement | Décision de l'utilisateur. L'incident reste actif |
| Retour à l'état ouvert | Un incident acquitté s'aggrave |
| Résolution | \`consecutive_successes\` succès consécutifs (1 par défaut), approbation ou clôture manuelle |

La date de détection est celle du premier échec de la série, pas celle de l'ouverture. Après une
résolution, une récidive ouvre un nouvel incident, ce qui conserve l'historique de chaque épisode.

Une vérification non réalisée ou non évaluable ne modifie aucun compteur : elle ne peut ni ouvrir, ni
résoudre un incident. Ainsi, une panne ne résout pas une mutation de schéma en cours.

## Tentatives et limites de débit

Seules les erreurs temporaires sont retentées : délai dépassé, DNS, connexion, protocole, statuts 408,
429 et 5xx. L'attente double à chaque tentative, avec une part aléatoire. Un succès après une nouvelle
tentative est disponible, mais signalé.

L'en-tête \`Retry-After\` est respecté. S'il dépasse \`max_retry_after_seconds\`, la vérification
s'arrête et les suivantes sont reportées jusqu'à l'échéance, dans la limite de 24 heures.

## Périodes sans observation

Quand une vérification planifiée a plus d'un intervalle et demi de retard, la période est enregistrée
avec le nombre de vérifications manquées. Vigie ne les rejoue pas et ne suppose rien de l'état de la
source pendant ce temps.

## Limites d'interprétation

- Les vérifications partent d'une seule machine. Une panne de votre connexion ressemble à une panne de
  toutes vos sources.
- Vigie décrit des écarts, pas des causes. Les impacts indiqués sont des possibilités.
- Seule la page reçue est analysée : Vigie ne parcourt pas la pagination.
- Une structure identique ne garantit pas des valeurs justes. Un changement d'unité, par exemple de
  euros à centimes, n'est pas détecté.
- Les seuils par défaut sont des points de départ raisonnables, pas des valeurs calibrées sur vos
  sources.
`,l=t(),u=e=>e.normalize(`NFD`).replace(/[̀-ͯ]/g,``).toLowerCase().replace(/[^a-z0-9 -]/g,``).trim().replace(/ +/g,`-`),d=e=>e.replace(/^\||\|$/g,``).split(`|`).map(e=>e.trim());function f(e){let t=[];for(let n of e.replace(/\r\n/g,`
`).split(/\n{2,}/)){let e=n.split(`
`).filter(Boolean),r=e[0];if(r===void 0)continue;let i=/^(#{1,3}) (.+)$/.exec(r),a=/^(- |\d+\. )/;if(i?.[1]&&i[2])t.push({kind:`title`,level:i[1].length,text:i[2],id:u(i[2])});else if(r.startsWith(`|`)){let[n=``,,...r]=e;t.push({kind:`table`,header:d(n),rows:r.map(d)})}else if(a.test(r)){let n=[];for(let t of e)a.test(t)?n.push(t.replace(a,``)):n.push(`${n.pop()??``} ${t.trim()}`);t.push({kind:`list`,ordered:/^\d/.test(r),items:n})}else t.push({kind:`paragraph`,text:e.join(` `)})}return t}var p=/`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]+)\)/g;function m({text:e}){let t=[],n=0;for(let r of e.matchAll(p)){let[i,a,s,c,u]=r;if(t.push(e.slice(n,r.index)),a)t.push((0,l.jsx)(`code`,{children:a},r.index));else if(s)t.push((0,l.jsx)(`strong`,{children:s},r.index));else if(c&&u){let e=/^https?:/.test(u)?u:`${o}/blob/main/${u}`;t.push((0,l.jsx)(`a`,{href:e,target:`_blank`,rel:`noreferrer`,children:c},r.index))}n=r.index+i.length}return t.push(e.slice(n)),(0,l.jsx)(l.Fragment,{children:t})}function h({blocks:e}){return e.map((e,t)=>{switch(e.kind){case`title`:{let n=e.level===3?`h3`:`h2`;return(0,l.jsx)(n,{id:e.id,tabIndex:-1,children:e.text},t)}case`paragraph`:return(0,l.jsx)(`p`,{children:(0,l.jsx)(m,{text:e.text})},t);case`list`:{let n=e.ordered?`ol`:`ul`;return(0,l.jsx)(n,{children:e.items.map(e=>(0,l.jsx)(`li`,{children:(0,l.jsx)(m,{text:e})},e))},t)}case`table`:return(0,l.jsx)(`div`,{className:`table-scroll`,tabIndex:0,role:`region`,"aria-label":`Tableau : ${e.header.join(`, `).replaceAll("`",``)}`,children:(0,l.jsxs)(`table`,{className:`table`,children:[(0,l.jsx)(`thead`,{children:(0,l.jsx)(`tr`,{children:e.header.map(e=>(0,l.jsx)(`th`,{scope:`col`,children:(0,l.jsx)(m,{text:e})},e))})}),(0,l.jsx)(`tbody`,{children:e.rows.map(e=>(0,l.jsx)(`tr`,{children:e.map((e,t)=>(0,l.jsx)(`td`,{className:`cell-wrap`,children:(0,l.jsx)(m,{text:e})},t))},e[0]))})]})},t)}})}var[g,..._]=f(c);function v(){let{hash:e}=n();return(0,s.useEffect)(()=>{let t=e&&document.getElementById(e.slice(1));t&&(t.scrollIntoView(),t.focus({preventScroll:!0}))},[e]),(0,l.jsxs)(l.Fragment,{children:[(0,l.jsx)(a,{title:g?.kind===`title`?g.text:`Méthodologie`}),(0,l.jsxs)(`div`,{className:`columns methodology`,children:[(0,l.jsx)(`article`,{className:`column-main prose`,children:(0,l.jsx)(h,{blocks:_})}),(0,l.jsxs)(`nav`,{className:`column-side contents`,"aria-label":`Sommaire`,children:[(0,l.jsx)(`h2`,{children:`Sommaire`}),(0,l.jsx)(`ul`,{children:_.map(e=>e.kind===`title`&&e.level===2&&(0,l.jsx)(`li`,{children:(0,l.jsx)(i,{to:{hash:e.id},children:e.text})},e.id))})]})]})]})}export{v as MethodologyPage};