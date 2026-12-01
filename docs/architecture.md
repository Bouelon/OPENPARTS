# Architecture

OpenParts est un catalogue de pièces imprimables en 3D, pensé comme un
« GitHub de l'impression 3D ». Une pièce est un dépôt git public qui
contient du code OpenSCAD et un manifeste [`piece.yaml`](../spec/README.md).
La plateforme indexe ces dépôts, compile les pièces, valide les fichiers
produits et les expose dans un site de consultation.

**Principe central : la source paramétrique est la vérité.** Les fichiers
STL, 3MF et les vignettes ne sont qu'un cache, régénérable à tout moment
depuis le dépôt git et le manifeste.

## Vue d'ensemble

```text
                         ┌───────────────┐
  navigateur ─────────── │ web (Angular) │  phase 4
                         └───────┬───────┘
                                 │ HTTP
                         ┌───────▼───────┐        ┌─────────────┐
                         │  api FastAPI  │───────▶│ Meilisearch │ phase 3
                         └──┬─────────┬──┘        └─────────────┘
               SQL (asyncpg)│         │ messages (id du job)
                   ┌────────▼──┐  ┌───▼────┐
                   │ PostgreSQL│  │ Valkey │
                   └────────▲──┘  └───▲────┘
                            │         │
                         ┌──┴─────────┴──┐  dépôts git publics (https)
                         │ worker        │─────────────────────────────▶
                         │ Dramatiq      │  clone isolé (dulwich)
                         └──┬─────────┬──┘
           STL, 3MF, PNG    │         │ HTTP + jeton : « lance openscad pour le job X »
                   ┌────────▼──┐  ┌───▼──────┐  réseau   ┌──────────────┐
                   │ Garage/R2 │  │ runner   │──interne─▶│ socket-proxy │──▶ Docker
                   │   (S3)    │  └──────────┘           └──────────────┘
                   └───────────┘        lance ▼
                                ┌────────────────────────────────────┐
                                │ conteneur de build jetable          │
                                │ OpenSCAD ou PrusaSlicer, sans réseau│
                                └────────────────────────────────────┘
```

| Service | Rôle | Image |
|---|---|---|
| `api` | API HTTP (FastAPI), documentation OpenAPI sur `/docs` | `infra/python.Dockerfile`, cible `api` |
| `worker` | Tâches Dramatiq : indexation, build, validation | `infra/python.Dockerfile`, cible `worker` |
| `scheduler` | Relit régulièrement les tags de chaque pièce (forges sans webhook, dépôts disparus) | image `worker` |
| `runner` | Exécute les builds dans des conteneurs jetables ; seul à parler à Docker | image `worker` |
| `socket-proxy` | Filtre l'API Docker : conteneurs uniquement | `linuxserver/socket-proxy:3.4.7` |
| `sandbox-openscad` | Image du conteneur de build (construite, puis arrêtée) | `infra/sandbox/openscad` |
| `sandbox-slicer` | Image du conteneur de tranchage (construite, puis arrêtée) | `infra/sandbox/slicer` |
| `sandbox-embed` | Image du calcul du vecteur de similarité (construite, puis arrêtée) | `infra/sandbox/embed` |
| `migrate` | Applique les migrations Alembic, puis s'arrête | image `api` |
| `postgres` | Pièces, versions, jobs, fichiers produits | `postgres:18` |
| `valkey` | File de tâches Dramatiq (protocole Redis) | `valkey/valkey:9.1` |
| `meilisearch` | Recherche plein texte et filtres (phase 3) | `getmeili/meilisearch:v1.57` |
| `garage` | Stockage objet compatible S3 (R2 en production) | `infra/garage/Dockerfile` |
| `garage-init` | Layout, clé S3 et bucket ; idempotent | image `garage` |
| `git-examples` | Dépôts d'exemple (profil `examples`, développement uniquement) | `infra/git-examples` |
| `web` | Site Angular, rendu côté serveur (Node) | `web/Dockerfile` |
| `caddy` | Point d'entrée unique : site, `/api`, téléchargements | `caddy:2.11`, `infra/caddy/Caddyfile` |

## Code

```text
api/src/openparts/
  config.py        configuration (variables OPENPARTS_*)
  manifest/        modèle du manifeste, lecture YAML sûre, erreurs, JSON Schema
  db/              modèles SQLAlchemy et sessions
  repo_url.py      validation des URL de dépôt, résolution DNS vérifiée
  search.py        index Meilisearch (réglages, mises à jour, recherche)
  queue.py         file Dramatiq partagée (envoi par nom d'acteur)
  services/        catalogue, enregistrement des pièces, vérifications, jobs, fichiers
  admin_cli.py     commande openparts-admin (retrait d'une pièce)
  auth/            OAuth2 avec les forges (GitHub, GitLab, Forgejo), jetons signés
  storage.py       stockage S3, URL signées
  health.py        vérifications de santé des dépendances
  api/             application FastAPI, routes et schémas
api/migrations/    migrations Alembic
worker/src/openparts_worker/
  actors.py        acteurs Dramatiq (index_piece, build_version, validate_version)
  jobs.py          cycle de vie d'un job : statut, journal, erreurs lisibles
  indexing.py      une version par tag git, source archivée, état du dépôt
  archive.py       archive reproductible de la source (tar.gz), extraction contrôlée
  building.py      build OpenSCAD depuis la source archivée, envoi des fichiers
  scheduler.py     vérification périodique des dépôts
  validation.py    trimesh, puis PrusaSlicer
  git.py           accès git (sous-processus isolé : gitfetch.py)
  sandbox.py       client du runner
  runner/          service runner : API, description des conteneurs, client Docker
infra/sandbox/     images et scripts des conteneurs de build
```

Le paquet `openparts` (dans `api/`) contient le code partagé : le worker en
dépend. L'API envoie les messages par nom d'acteur, sans importer le worker.
Les deux paquets forment un espace de travail [uv](https://docs.astral.sh/uv/)
avec un seul fichier de verrouillage, `uv.lock`.

## De l'URL aux fichiers

```text
POST /pieces ─┐
webhook ──────┼─▶ job index ──▶ une Version par nouveau tag ──▶ job build ──▶ job validate
planificateur ┘   (tags lus)    (manifeste validé,              (OpenSCAD,    (trimesh,
                                 source archivée)                sans réseau)  PrusaSlicer)
```

1. **`POST /pieces`** valide l'URL, crée la pièce si besoin et met en file un
   job `index`. Si une indexation est déjà en attente ou en cours, elle est
   renvoyée telle quelle (réponse 200 au lieu de 202).
2. **Indexation** (`index_piece`) : liste des tags distants ; le contact,
   réussi ou non, est enregistré sur la pièce (voir « Mémoire des pièces »).
   L'état du tag de chaque version connue est mis à jour (présent, déplacé,
   supprimé). Chaque tag de version (`v1.2.0` ou `1.2.0`) pas encore connu est
   cloné en profondeur 1. Le manifeste est validé, sa `version` doit être
   celle du tag et son point d'entrée doit exister. Chaque tag valide donne
   une `Version` (immuable), l'**archive de sa source** dans le stockage
   objet et un job `build`. Les erreurs sont rapportées tag par tag dans le
   résultat. Au plus `OPENPARTS_MAX_TAGS_PER_INDEX` nouveaux tags (les plus
   récents) par indexation.
3. **Build** (`build_version`) : la source archivée est extraite (empreinte
   SHA-256 vérifiée, mêmes contrôles qu'après un clone), puis OpenSCAD tourne
   dans le bac à sable avec les valeurs par défaut des paramètres. Le build ne
   contacte jamais le dépôt : il construit exactement l'arbre indexé, même si
   le tag a été déplacé ou le dépôt supprimé depuis. Le STL (moteur Manifold)
   est produit d'abord ; le 3MF et la vignette PNG (512 × 512, rendu sans
   écran) en sont dérivés. Les fichiers sont contrôlés (présence, taille),
   envoyés dans le stockage et enregistrés comme `Artifact`.
4. **Validation** (`validate_version`) : trimesh mesure le STL (étanchéité,
   orientation des faces, volume, surface, dimensions, triangles) et vérifie
   qu'il tient sur un plateau de 250 × 210 × 220 mm ; PrusaSlicer tranche
   avec les réglages recommandés du manifeste et estime temps et filament.
   Le job réussit dès que la validation a pu être menée ; le verdict
   (`passed`) et les problèmes sont dans son résultat.

Chaque job a un statut, un journal horodaté (tronqué au milieu au-delà de
64 Kio), une erreur lisible en cas d'échec et un résultat structuré :
`GET /jobs/{id}` et `GET /pieces/{id}/jobs`. `GET /jobs/{id}` liste aussi les
fichiers produits, avec une URL de téléchargement signée (15 min par défaut).

Les jobs ne sont pas relancés automatiquement : un job en échec se relance en
renvoyant `POST /pieces` (ou par le webhook).

## Forges et nouveaux tags

OpenParts n'héberge pas les dépôts : chaque auteur garde le sien sur la forge
de son choix (GitHub, GitLab, Codeberg, Forgejo ou Gitea auto-hébergé…).
Toute forge publique en https est acceptée (`OPENPARTS_ALLOWED_GIT_HOSTS=*`,
valeur par défaut) ; une liste restreint le choix, et
`OPENPARTS_BLOCKED_GIT_HOSTS` écarte une instance abusive (sous-domaines
compris). La forge doit être joignable depuis Internet : une instance visible
seulement chez soi ne peut pas être lue, l'auteur publie alors un miroir sur
une forge publique.

Les nouveaux tags sont détectés de deux façons, qui marchent pour toutes les
forges :

- **webhook** (`POST /hooks/{hôte}/{propriétaire}/{dépôt}`, adresse affichée
  sur la fiche) : instantané. Ce n'est qu'un signal « relis le dépôt » : son
  contenu n'est pas lu et n'a pas besoin d'être signé, puisque la plateforme
  relit elle-même les tags dans le dépôt, seule source de vérité. Un appel
  forgé ne peut rien publier. Les indexations ne s'empilent pas : une seule
  en attente par pièce ; une demande reçue pendant une indexation en cours
  est relancée à la fin de celle-ci (pour ne pas manquer un tag poussé
  entre-temps), et deux indexations déclenchées ainsi sont espacées d'au
  moins `OPENPARTS_HOOK_COOLDOWN_S` (message différé de Dramatiq) ;
- **vérification périodique** (service `scheduler`) : chaque pièce publiée
  sans indexation depuis `OPENPARTS_RECHECK_INTERVAL_H` (6 h) est relue, les
  moins récemment vérifiées d'abord, `OPENPARTS_RECHECK_BATCH` au plus par
  passage. Un verrou PostgreSQL garantit qu'une seule instance travaille. Le
  planificateur ne parle qu'à la base et à la file, jamais aux forges.

## Mémoire des pièces

La source reste chez l'auteur ; OpenParts en garde une copie pour que le
catalogue ne perde rien si un dépôt disparaît.

- **Archive de la source** : à l'indexation, l'arbre du dépôt au tag (sans
  historique git, après contrôles de taille et de liens) est archivé en
  `tar.gz` reproductible (ordre, dates et propriétaires fixes : même arbre,
  même empreinte). Clé : `pieces/<pièce>/<version>/source.tar.gz`, fichier de
  type `source`. Elle se télécharge depuis la fiche, et le build part d'elle.
  Les versions indexées avant l'archivage des sources sont archivées au
  passage suivant, si leur tag désigne toujours le même commit.
- **État du dépôt d'origine** : chaque indexation note le dernier contact
  réussi (`checked_at`) ou compte l'échec (`check_failures`,
  `unreachable_since`). Après `OPENPARTS_SOURCE_MISSING_AFTER` échecs de
  suite (3, soit 12 à 18 h sans réponse avec la vérification périodique), la
  fiche indique que le dépôt d'origine est introuvable. La pièce reste
  publiée, avec la source archivée de chaque version. Le premier contact
  réussi efface l'avertissement.
- **État des tags** (`versions.upstream`) : `present`, `moved` (le tag
  désigne un autre commit) ou `removed`. Une version publiée ne change
  jamais : un tag réécrit ne la remplace pas ; publiez un nouveau tag.
- **Retrait** : supprimer son dépôt ne retire pas une pièce, puisque sa
  licence permet de la redistribuer (les licences « pas de modification »
  sont refusées). Le retrait se fait sur demande de l'auteur ou sur demande
  légale, par `openparts-admin retirer hôte/propriétaire/dépôt --raison "…"`
  (`republier` l'annule). Une pièce retirée disparaît de la liste et de la
  recherche ; sa fiche, ses versions et ses fichiers répondent 410, et elle
  n'est plus indexée. Ses données restent en base.

## Consultation (API)

| Route | Rôle |
|---|---|
| `GET /pieces` | Liste paginée des pièces publiées (au moins une version), tri `recent` ou `name` |
| `GET /pieces/{id}` | Fiche : dernière version détaillée (manifeste, build, validation, fichiers) et historique |
| `GET /pieces/by-slug/{hôte}/{propriétaire}/{dépôt}` | Même fiche, par l'identifiant lisible (adresses du site) |
| `GET /pieces/{id}/versions` | Versions, de la plus récente à la plus ancienne |
| `GET /pieces/{id}/versions/{tag}` | Détail d'une version |
| `GET /search` | Recherche plein texte et filtres (tags, licence, matière, licence libre, validée), facettes |
| `GET /files/{id}` | Téléchargement : redirection 307 vers une URL signée (`?inline=true` pour afficher) |

Les liens `/files/{id}` sont **stables** : on peut les mettre dans une page ou
les partager. La signature n'est calculée qu'au clic, et l'URL signée expire
(`OPENPARTS_DOWNLOAD_URL_TTL_S`, 15 min par défaut).

Le contrat OpenAPI est publié dans [`spec/openapi.json`](../spec/openapi.json)
(`make openapi`, vérifié par un test) : il servira à générer le client du
site. Chaque opération a un identifiant lisible (`list_pieces`, `get_piece`,
`search`…), un résumé, une description et ses réponses d'erreur.

### Index de recherche

L'index Meilisearch `pieces` n'est qu'un **cache de la base** :

- un document par pièce publiée, construit à partir de sa dernière version
  (le même document alimente `GET /pieces`, donc liste et recherche montrent
  la même chose) ;
- mis à jour par le worker à la fin de chaque job (indexation, build,
  validation), quelle qu'en soit l'issue ; une panne de Meilisearch ne fait
  jamais échouer un job ;
- reconstruit entièrement par `make reindex` (`openparts-search reindex`) ;
- champs cherchés : nom, tags, description, auteurs ; recherche en français,
  tolérante aux fautes de frappe ; filtres : tags, licences, matières,
  licence libre, validation ;
- les valeurs des filtres sont validées par l'API puis échappées : pas
  d'injection dans la syntaxe de filtre de Meilisearch ;
- la clé maître de Meilisearch reste côté serveur (API et worker).

## Site et point d'entrée

Caddy publie tout sur une seule origine (`SITE_URL`, par défaut
`http://localhost:8080`) :

| Chemin | Destination |
|---|---|
| `/api/*` | API (préfixe retiré ; Uvicorn reçoit `UVICORN_ROOT_PATH=/api` pour la documentation) |
| `/<bucket>/*` | Garage : URL signées des téléchargements, signées pour l'adresse publique |
| tout le reste | Site Angular (rendu serveur) |

La même origine pour le site, l'API et les fichiers évite tout CORS : la
visionneuse lit les STL directement. L'API construit des liens de fichiers
absolus à partir de `OPENPARTS_PUBLIC_API_URL`, justes que la page soit
rendue par le navigateur ou par le serveur du site, qui appelle l'API en
interne (`OPENPARTS_API_INTERNAL_URL`). Les liens se terminent par le nom du
fichier (`/api/files/{id}/cale-de-porte-v1.1.0.3mf`) : les trancheurs en
déduisent le format.

Le site (`web/`) rend chaque page sur le serveur (titre, description, lien
canonique, Open Graph, statut 404), puis l'hydrate. Les réponses de l'API
obtenues pendant le rendu sont transmises au navigateur. Les filtres et la
recherche sont de vrais formulaires `GET`, utilisables sans JavaScript. Le
rendu serveur n'accepte que les hôtes de `NG_ALLOWED_HOSTS`. Caddy ajoute
`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`,
`Permissions-Policy` et `Cross-Origin-Opener-Policy` ; pas encore de CSP stricte
(voir la feuille de route).

**« Ouvrir dans le trancheur »** : liens d'application `prusaslicer://open?file=…`,
`orcaslicer://…` et `bambustudio://…` vers le 3MF. PrusaSlicer n'accepte que
les sites qu'il a approuvés : le menu le dit et propose le téléchargement.

## Personnalisateur (variantes)

Sur la fiche, le visiteur règle les paramètres déclarés par le manifeste et
demande une **variante** : la version construite avec ces valeurs.

```text
POST /pieces/{id}/versions/{tag}/variants ──▶ job build (avec paramètres) ──▶ job validate
GET  /pieces/{id}/versions/{tag}/variants/{empreinte}   ◀── suivi par le site, toutes les 2 s
```

- **Mêmes garanties que la version** : la variante est construite par le
  même bac à sable, à partir de la même source archivée, puis validée
  (maillage, tranchage, estimation). Seules les valeurs `-D` changent.
- **Valeurs contrôlées** selon le manifeste (type, bornes, choix ; texte de
  200 caractères au plus, sans caractère de contrôle), à la demande puis de
  nouveau par le worker. Les nombres sont arrondis à 4 décimales et écrits
  sous une forme canonique : `40` et `40.0` désignent la même variante.
- **Cache** : les fichiers sont rangés sous l'empreinte SHA-256 des valeurs
  complètes (`pieces/<pièce>/<version>/<empreinte>/…`). Une variante déjà
  construite est servie tout de suite, à tout le monde ; les valeurs par
  défaut désignent la version elle-même. Un échec est gardé : la même
  demande ne relance pas le build.
- **Garde-fous** : au plus `OPENPARTS_VARIANT_QUEUE_LIMIT` variantes en
  construction sur toute la plateforme (réponse 503 au-delà), et
  `OPENPARTS_RATE_LIMIT_VARIANT_PER_HOUR` demandes par adresse et par heure.
- Les fichiers d'une variante portent le début de l'empreinte dans leur nom
  (`boite-v1.0.0-3f9a1c2e.3mf`). La fiche, la liste et la recherche montrent
  toujours la version de référence.

Un aperçu instantané dans le navigateur (OpenSCAD compilé en WebAssembly)
viendra en complément : il demande de servir le binaire WebAssembly officiel
d'OpenSCAD, vérifié par son empreinte, plutôt qu'un paquet reconditionné par
un tiers.

## Comptes et gestion des pièces

Il n'y a pas de mot de passe sur OpenParts : on se connecte avec son compte
de forge (OAuth2, code d'autorisation avec `state` et PKCE S256). Chaque forge
de connexion est déclarée par l'administrateur (`OPENPARTS_OAUTH_PROVIDERS`) :
GitHub, GitLab (gitlab.com ou instance), Forgejo et Gitea (Codeberg ou
instance). Une identité sur une forge donne un compte ; deux forges donnent
deux comptes.

Un compte **gère** une pièce quand il a prouvé administrer son dépôt :

- **par la forge** : connecté sur la forge qui héberge le dépôt, l'API de la
  forge confirme ses droits (GitHub : `admin` ou `maintain` ; GitLab : rôle
  *Maintainer* ou plus, sur le projet ou son groupe ; Forgejo et Gitea :
  `admin`) ;
- **par un tag** : le site donne un tag `openparts-verify-<code>` (valable
  7 jours, `OPENPARTS_CLAIM_TTL_H`) ; pousser un tag demande l'accès en
  écriture au dépôt. La relecture suivante (bouton « vérifier », webhook ou
  vérification périodique) le constate. Cette preuve marche sur toutes les
  forges, même celles où l'on ne peut pas se connecter.

Un compte qui gère une pièce peut demander une relecture immédiate du dépôt,
la retirer du catalogue (avec une raison) et la republier. Un retrait par
l'administration (`openparts-admin`, demande légale) ne peut être annulé que
par elle. Les comptes qui gèrent une pièce sont affichés sur sa fiche.

Sécurité :

- **jetons des forges jamais conservés** : le jeton d'accès sert le temps du
  retour de la forge (profil, droits sur un dépôt), puis il est oublié. C'est
  important pour Forgejo et Gitea, dont les jetons OAuth n'ont pas de portée
  limitée. GitHub ne reçoit aucune demande de portée (profil public) ; GitLab
  reçoit `read_user read_api` ;
- **session** : cookie `op_session` (`HttpOnly`, `SameSite=Lax`, `Secure` en
  https), 30 jours (`OPENPARTS_SESSION_TTL_DAYS`) ; seule l'empreinte SHA-256
  du jeton est en base ;
- **échange OAuth** : l'état, le vérificateur PKCE et la page de retour sont
  signés (HMAC-SHA256, `OPENPARTS_SECRET_KEY`) dans un cookie de 10 minutes ;
- **CSRF** : en plus de `SameSite=Lax`, chaque requête qui modifie exige
  l'en-tête `X-XSRF-TOKEN` égal au cookie `XSRF-TOKEN` (double soumission ;
  Angular l'ajoute de lui-même) ;
- **pas de redirection ouverte** : la page de retour est toujours un chemin
  du site ;
- **pages identiques pour tous** : le rendu serveur ne voit jamais la session ;
  le compte et la gestion sont chargés par le navigateur.

## Forks

Une pièce dérivée le déclare dans son manifeste (`forked_from`, URL du dépôt
d'origine). La relation ne dépend d'aucune forge : une dérivée peut vivre sur
Codeberg et son origine sur GitHub. À l'indexation, l'URL est normalisée et
reliée à la pièce d'origine si elle est au catalogue, et les dérivées déjà
connues d'une pièce nouvellement indexée lui sont reliées. La fiche montre
l'origine (lien interne, ou lien externe si elle n'est pas au catalogue) et
la liste des dérivées publiées.

## Limite de débit

Chaque adresse IP a un plafond par catégorie de requêtes, compté dans Valkey
(fenêtres fixes, partagées entre les instances de l'API) :

| Catégorie | Requêtes | Plafond par défaut | Variable |
|---|---|---|---|
| Lectures | catalogue, recherche, fiches, `/files` | 300 par minute | `OPENPARTS_RATE_LIMIT_READ_PER_MIN` |
| Écritures | `POST /pieces`, gestion, déconnexion | 30 par heure | `OPENPARTS_RATE_LIMIT_WRITE_PER_HOUR` |
| Connexion | départs et retours OAuth | 20 par minute | `OPENPARTS_RATE_LIMIT_AUTH_PER_MIN` |
| Webhooks | `POST /hooks/…` | 120 par minute | `OPENPARTS_RATE_LIMIT_HOOK_PER_MIN` |

Au-delà : réponse 429, en-tête `Retry-After`, message en français. Les sondes
de santé ne sont jamais limitées. Les webhooks ont un plafond large par
adresse, car une forge comme GitHub envoie ceux de nombreux dépôts depuis peu
d'adresses ; la protection fine est par pièce (une indexation en attente,
délai minimal entre deux).

**Adresse du client.** L'API est derrière Caddy, et le rendu serveur du site
l'appelle pour le compte des visiteurs :

```text
visiteur ──▶ Caddy ──X-Forwarded-For: visiteur──▶ web (rendu) ──même en-tête──▶ API
                   └─────────────X-Forwarded-For: visiteur─────────────────────▶ API
```

- Caddy remplace l'en-tête `X-Forwarded-For` reçu du client par son adresse
  réelle (aucun proxy de confiance configuré chez lui) : un client ne peut pas
  choisir son compteur ;
- le serveur de rendu recopie l'en-tête dans ses appels à l'API ; Angular
  l'accepte grâce à `NG_TRUST_PROXY_HEADERS=x-forwarded-for` (le site n'est
  joignable que par Caddy) ;
- l'API ne croit l'en-tête que s'il vient d'un proxy de confiance
  (`OPENPARTS_TRUSTED_PROXIES`, réseaux privés par défaut), et retient
  l'adresse la plus à droite qui n'en soit pas un. Une requête dont toute la
  chaîne est interne (sondes, développement local) n'est pas limitée ;
- les adresses IPv6 sont comptées par réseau /64.

Si Valkey ne répond pas, les requêtes passent, avec un avertissement dans le
journal : mieux vaut un site ouvert qu'un site arrêté. Les téléchargements
eux-mêmes (URL signées, servies par le stockage) ne passent pas par l'API :
seul le lien `/files/…` qui y mène est compté. Derrière un autre proxy (CDN,
répartiteur de charge), ajoutez ses adresses à `OPENPARTS_TRUSTED_PROXIES` et
configurez-le pour qu'il transmette l'adresse du client.

**Derrière un proxy inverse qui termine le HTTPS** (nginx-proxy, Traefik sur
le même serveur) : Caddy reste en HTTP et n'est plus publié sur l'hôte ; il
rejoint le réseau du proxy, et `CADDY_TRUSTED_PROXIES` désigne ce réseau (une
seule valeur, par exemple `172.19.0.0/16`). Caddy garde alors l'en-tête
`X-Forwarded-For` reçu du proxy, qui doit **ajouter** l'adresse du client à la
chaîne (nginx : `$proxy_add_x_forwarded_for`) : une valeur forgée par le client
reste à gauche et l'API retient toujours l'adresse vue par le proxy. Sans ce
réglage, toutes les requêtes sembleraient internes et ne seraient pas limitées.

## Données

| Table | Contenu |
|---|---|
| `pieces` | Un dépôt git, identifié par `hôte/propriétaire/dépôt` (URL unique). Nom, description, licence et tags recopiés de la dernière version. Lien de fork. Suivi du dépôt (dernier contact, échecs de suite, vérification demandée) et retrait éventuel (date, raison). |
| `versions` | Une version par tag git : tag, semver, SHA du commit, manifeste validé (JSONB), état du tag dans le dépôt d'origine. Tag et semver uniques par pièce. |
| `build_jobs` | Une tâche (`index`, `build`, `validate`), son statut (`queued`, `running`, `succeeded`, `failed`), son journal, son erreur lisible et son résultat structuré. Un build ou une validation exige une version ; celui d'une variante porte ses valeurs et leur empreinte. |
| `accounts` | Une identité sur une forge : fournisseur, identifiant chez lui, login, nom, avatar, profil. |
| `sessions` | Une session de connexion : empreinte du jeton, expiration. |
| `piece_claims` | Un compte qui gère (ou veut gérer) une pièce : méthode (`forge`, `tag`), code du tag, vérification. |
| `artifacts` | Un fichier produit (`stl`, `3mf`, `png`) ou l'archive de la source d'une version (`source`) : clé dans le stockage objet, taille, SHA-256, empreinte des paramètres utilisés. |

Clé de stockage : `pieces/<pièce>/<version>/<empreinte des paramètres>/piece.<ext>`.
L'empreinte des paramètres (`parameters_hash`, SHA-256 du JSON canonique des
valeurs) distingue le build de référence (valeurs par défaut) des variantes
(voir « Personnalisateur »).

Les suppressions sont propagées par PostgreSQL (`ON DELETE CASCADE`). Les
enums sont stockées en texte avec une contrainte `CHECK`, plus simples à faire
évoluer qu'un type enum PostgreSQL.

## Santé

- `GET /health` vérifie en parallèle, avec un délai maximal par dépendance
  (`OPENPARTS_HEALTH_TIMEOUT_S`, 2 s par défaut) : PostgreSQL et le schéma
  migré, Valkey, Meilisearch (clé acceptée), le bucket S3 et la présence d'au
  moins un worker. Réponse 200 si tout va bien, 503 sinon. Seul le type
  d'erreur est exposé, jamais le message, qui peut contenir des adresses
  internes.
- `GET /health/live` : le processus répond, sans vérifier les dépendances.
- Chaque processus worker écrit toutes les 10 s une clé
  `openparts:worker:<hôte>:<pid>` dans Valkey, avec une durée de vie de 30 s,
  et la retire à l'arrêt. `/health` et le healthcheck Docker du worker la
  lisent.
- Le runner expose `GET /health` (Docker joignable via le proxy).

## Sécurité

Le build exécute du code fourni par des inconnus. Les règles ci-dessous ne
sont pas négociables ; chacune est couverte par des tests, dont des tests
sur un vrai démon Docker (`worker/tests/test_sandbox_docker.py`).

### Bac à sable du build

Chaque build et chaque tranchage tournent dans un conteneur jetable :

- **un seul service parle à Docker** : le `runner`, via un proxy de socket
  (`socket-proxy`) qui n'autorise que les conteneurs (création, démarrage,
  attente, arrêt, journaux, suppression), ni `exec`, ni `archive`, ni images,
  ni volumes. Le proxy n'est joignable que sur un réseau interne partagé avec
  le runner : ni l'API ni le worker ne peuvent l'atteindre ;
- **l'API du runner est fermée** : jeton partagé obligatoire
  (`OPENPARTS_RUNNER_TOKEN`), deux tâches possibles (`openscad`, `slice`),
  champs inconnus refusés. L'image, la commande, les montages et toutes les
  limites sont fixés par le runner (`worker/src/openparts_worker/runner/specs.py`),
  jamais par l'appelant. Le runner n'a aucun secret de base ni de stockage ;
- **contraintes du conteneur** :
  - pas de réseau (`NetworkMode: none`) ;
  - système de fichiers racine en lecture seule ;
  - sources montées en lecture seule : seul le sous-dossier du job dans le
    volume `openparts-builds` est visible (montage de sous-dossier, API
    Docker 1.45 ou plus) ;
  - fichiers produits dans un tmpfs de taille bornée
    (`OPENPARTS_ARTIFACT_MAX_SIZE_MB`), puis copiés par notre script dans le
    dossier de résultats du job ;
  - `/tmp` en tmpfs `noexec` ;
  - utilisateur non root (10001), aucune capacité, `no-new-privileges` ;
  - mémoire bornée sans swap (`OPENPARTS_BUILD_MEMORY_MB`), CPU
    (`OPENPARTS_BUILD_CPUS`), 256 processus au plus ;
  - durée bornée (`OPENPARTS_BUILD_TIMEOUT_S`, 120 s) : au-delà, le conteneur
    est tué ; il est supprimé dans tous les cas ;
  - runtime OCI configurable : `OPENPARTS_SANDBOX_RUNTIME=runsc`
    ([gVisor](https://gvisor.dev/)) recommandé en production ;
- **OpenSCAD uniquement** : aucune exécution de Python ni d'autre code
  utilisateur. Les valeurs de paramètres sont échappées et passées en
  arguments (`-D nom=valeur`), sans shell ;
- au démarrage, le runner supprime les conteneurs de build orphelins.

### Accès aux dépôts git

- **URL validée** à l'ajout et revalidée à chaque job : `https` obligatoire,
  nom de domaine public (ni adresse IP, ni nom local comme `localhost`,
  `nas.lan` ou `*.home.arpa`), forge autorisée (`OPENPARTS_ALLOWED_GIT_HOSTS` :
  toute forge publique par défaut, ou une liste) et non bloquée
  (`OPENPARTS_BLOCKED_GIT_HOSTS`), ni identifiants, ni port, ni paramètres,
  ni fragment, chemin `/propriétaire/dépôt` ;
- **résolution DNS vérifiée** : toutes les adresses de l'hôte doivent être
  publiques (ni privées, ni locales, ni réservées, ni `169.254.169.254`), puis
  l'adresse vérifiée est **imposée** au client git : pas de « DNS rebinding »,
  et une redirection vers un autre hôte échoue ;
- **clone isolé** : [dulwich](https://www.dulwich.io/) (git en Python pur)
  dans un sous-processus, sans hook, sans sous-module, sans filtre, sans
  assistant de protocole, sans configuration git de l'hôte ni proxy hérité ;
  limites de taille de fichier, de mémoire, de temps CPU et de durée ;
- **arborescence contrôlée** après clone : taille totale
  (`OPENPARTS_REPO_MAX_SIZE_MB`), 5 000 fichiers au plus, **liens symboliques
  refusés** (un `piece.yaml` pointant vers un fichier du worker ne peut pas
  être lu) ; le dossier `.git` est supprimé avant l'archivage ;
- **archive de la source extraite sous contrôle** avant le build : empreinte
  SHA-256 vérifiée, fichiers et dossiers ordinaires seulement (ni lien, ni
  périphérique), aucun chemin absolu ni `..`, mêmes limites de taille et de
  nombre de fichiers qu'après un clone.

L'ouverture à toutes les forges ne change pas la protection du réseau
interne : elle repose sur la résolution DNS vérifiée et imposée, pas sur la
liste des hôtes. Le risque nouveau est l'abus (une instance qui sert des
dépôts énormes ou lents) : il est borné par les limites de taille et de
durée, et `OPENPARTS_BLOCKED_GIT_HOSTS` écarte l'instance.

Les hôtes de développement (`OPENPARTS_INSECURE_GIT_HOSTS`) acceptent HTTP,
un port et le réseau interne ; ils servent aux dépôts d'exemple et aux tests.
La configuration refuse de démarrer s'ils sont définis en production.

### Autres mesures

- **Aucun secret dans le dépôt** : tout passe par des variables
  d'environnement. `make env` génère un `.env` (droits `600`) avec des secrets
  aléatoires à partir de `.env.example`.
- **Conteneurs applicatifs durcis** : utilisateur non root (uid 10001),
  système de fichiers en lecture seule, toutes les capacités Linux retirées,
  `no-new-privileges`.
- **Exposition minimale** : seuls Caddy (site, `/api`, téléchargements) et,
  pour les outils de développement, l'API directe sont publiés, sur
  `127.0.0.1`. Valkey exige un mot de passe.
- **Manifeste lu comme une donnée hostile** : taille plafonnée, pas d'ancres
  YAML, pas d'étiquettes, profondeur limitée (voir
  [spec/README.md](../spec/README.md#limites-de-sécurité)).
- **Fichiers produits contrôlés** avant envoi : fichiers réguliers (pas de
  lien), non vides, de taille bornée.

### Limites connues

- Le proxy de socket filtre les points d'accès, pas le contenu des requêtes :
  la garantie repose sur le runner, qui construit seul la description des
  conteneurs. Un runner compromis pourrait créer un conteneur privilégié ;
  c'est pourquoi il est minimal, sans secret applicatif, et joignable
  seulement avec son jeton.
- En développement, le conteneur de build partage le noyau de l'hôte. En
  production, utiliser gVisor (`runsc`) ou des machines dédiées aux builds.
- Le webhook n'est pas authentifié : n'importe qui peut demander la relecture
  d'une pièce enregistrée. C'est sans effet sur le contenu (les tags sont
  relus dans le dépôt) et borné : une indexation en attente par pièce, délai
  minimal entre deux, et limite de débit par adresse (voir « Limite de
  débit »).

## Choix techniques de la phase 2

- **OpenSCAD** : la version stable n'a pas le moteur Manifold. On utilise
  l'instantané officiel `openscad/openscad:trixie.2026-11-16` (OpenSCAD
  2026.11.16, Manifold 3.5.4, lib3mf 1.8.1), **figé par son empreinte**
  (digest). Il exporte le 3MF et rend la vignette sans écran (EGL, Mesa
  llvmpipe). Pour changer de version : nouveau digest dans
  `infra/sandbox/openscad/Dockerfile`.
- **PrusaSlicer** : pas d'image officielle en ligne de commande. On utilise
  le paquet d'Ubuntu 26.04 LTS (PrusaSlicer 2.9.4, version figée), qui tranche
  sans écran. Le profil `infra/sandbox/slicer/printer.ini` décrit une
  imprimante générique (plateau 250 × 210 × 220 mm, buse 0,4 mm, PLA
  1,75 mm) : les estimations sont indicatives.
- **Pièces semblables** : à la validation du build de référence, la vignette
  passe dans un troisième conteneur du bac à sable (`infra/sandbox/embed`),
  qui en tire un vecteur de 768 nombres avec DINOv2-small (poids officiels de
  Meta, Apache-2.0, révision figée), converti en ONNX à la construction de
  l'image : l'image finale n'a ni torch ni réseau. La vignette vient d'un
  build de code non fiable : elle n'est décodée que dans le bac à sable. Le
  vecteur est rangé dans `versions.embedding` ; `GET /pieces/{id}/similar`
  compare la pièce aux autres (cosinus, seuil 0,6). Les vecteurs ne se
  comparent qu'entre eux d'un même modèle (`versions.embedding_model`). Un
  échec du calcul est noté au journal sans faire échouer la validation.
- **git** : dulwich plutôt que la ligne de commande git. Aucun paquet
  système n'est nécessaire, et la surface d'attaque est bien plus réduite
  (pas de hooks, d'aides de protocole ni de configuration système).
- **Dépôts d'exemple** : servis en HTTP git par `git-examples` (dulwich),
  avec des commits à date fixe pour que les SHA soient stables.

## Points d'attention sur la stack

- **Garage** : l'image officielle ne contient que le binaire. On en dérive
  une image Alpine pour disposer d'un shell pendant l'initialisation. Garage
  écoute en IPv4 (`0.0.0.0`), car l'IPv6 n'est pas toujours disponible dans
  les conteneurs. Pour la même raison, `socket-proxy` est lancé avec
  `DISABLE_IPV6=1`.
- **Proxy TLS** : derrière un proxy qui intercepte TLS (réseau d'entreprise),
  la construction des images a besoin du certificat de ce proxy. Les
  Dockerfiles acceptent un secret de build facultatif `extra_ca`, fourni par
  un `compose.override.yaml` local (ignoré par git) :

  ```yaml
  services:
    migrate:
      build:
        secrets: [extra_ca]
    worker:
      build:
        secrets: [extra_ca]
    sandbox-slicer:
      build:
        secrets: [extra_ca]
    sandbox-embed:
      build:
        secrets: [extra_ca]
    git-examples:
      build:
        secrets: [extra_ca]
  secrets:
    extra_ca:
      file: /chemin/vers/ca-bundle.crt
  ```
