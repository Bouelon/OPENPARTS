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
                       ┌──────────────┐
  navigateur ───────── │ web (Angular)│  phase 4
                       └──────┬───────┘
                              │ HTTP
                       ┌──────▼───────┐        ┌──────────────┐
                       │  api FastAPI │───────▶│ Meilisearch  │ recherche
                       └──┬────┬──────┘        └──────────────┘
                          │    │ envoie des tâches
            SQL (asyncpg) │    ▼
                ┌─────────▼─┐ ┌────────┐       ┌──────────────┐
                │ PostgreSQL│ │ Valkey │◀──────│ worker       │
                └─────────▲─┘ └────────┘ lit   │ Dramatiq     │
                          │                    └──┬────────┬──┘
                          └───────────────────────┘        │ lance
                                                           ▼
                ┌───────────────────┐        ┌──────────────────────┐
                │ Garage / R2 (S3)  │◀───────│ conteneur de build    │ phase 2
                │ STL, 3MF, PNG     │ envoie │ jetable (OpenSCAD)    │
                └───────────────────┘        └──────────────────────┘
```

| Service | Rôle | Image |
|---|---|---|
| `api` | API HTTP (FastAPI), documentation OpenAPI sur `/docs` | `infra/python.Dockerfile`, cible `api` |
| `worker` | Tâches Dramatiq : indexation, build, validation | `infra/python.Dockerfile`, cible `worker` |
| `migrate` | Applique les migrations Alembic, puis s'arrête | image `api` |
| `postgres` | Pièces, versions, jobs, fichiers produits | `postgres:18` |
| `valkey` | File de tâches Dramatiq (protocole Redis) | `valkey/valkey:9.1` |
| `meilisearch` | Recherche plein texte et filtres (phase 3) | `getmeili/meilisearch:v1.57` |
| `garage` | Stockage objet compatible S3 (R2 en production) | `infra/garage/Dockerfile` |
| `garage-init` | Layout, clé S3 et bucket ; idempotent | image `garage` |

## Code

```text
api/src/openparts/
  config.py        configuration (variables OPENPARTS_*)
  manifest/        modèle du manifeste, lecture YAML sûre, erreurs, JSON Schema
  db/              modèles SQLAlchemy et sessions
  health.py        vérifications de santé des dépendances
  storage.py       client S3
  api/             application FastAPI et routes
api/migrations/    migrations Alembic
worker/src/openparts_worker/
  broker.py        broker Dramatiq sur Valkey
  heartbeat.py     battement de cœur des workers
  actors.py        tâches Dramatiq
```

Le paquet `openparts` (dans `api/`) contient le code partagé : le worker en
dépend. Les deux paquets forment un espace de travail [uv](https://docs.astral.sh/uv/)
avec un seul fichier de verrouillage, `uv.lock`.

## Données

| Table | Contenu |
|---|---|
| `pieces` | Un dépôt git, identifié par `hôte/propriétaire/dépôt` (URL unique). Nom, description, licence et tags recopiés de la dernière version. Lien de fork. |
| `versions` | Une version par tag git : tag, semver, SHA du commit, manifeste validé (JSONB). Tag et semver uniques par pièce. |
| `build_jobs` | Une tâche (`index`, `build`, `validate`), son statut (`queued`, `running`, `succeeded`, `failed`), son journal, son erreur lisible et son résultat structuré. Un build ou une validation exige une version. |
| `artifacts` | Un fichier produit (`stl`, `3mf`, `png`, `report`) : clé dans le stockage objet, taille, SHA-256, empreinte des paramètres utilisés. |

L'empreinte des paramètres (`parameters_hash`, SHA-256 du JSON canonique des
valeurs) prépare les variantes paramétrées. Dans le MVP, seul le build avec
les valeurs par défaut est produit.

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

## Sécurité

Le build exécute du code fourni par des inconnus. Les règles ci-dessous ne
sont pas négociables.

### Déjà en place (phase 1)

- **Aucun secret dans le dépôt** : tout passe par des variables
  d'environnement. `make env` génère un `.env` (droits `600`) avec des secrets
  aléatoires à partir de `.env.example`.
- **Conteneurs applicatifs durcis** : utilisateur non root (uid 10001),
  système de fichiers en lecture seule (seul `/tmp` est inscriptible), toutes
  les capacités Linux retirées, `no-new-privileges`.
- **Exposition minimale** : seule l'API est publiée, sur `127.0.0.1`. Valkey
  exige un mot de passe.
- **Manifeste lu comme une donnée hostile** : taille plafonnée, pas d'ancres
  YAML, pas d'étiquettes, profondeur limitée (voir
  [spec/README.md](../spec/README.md#limites-de-sécurité)).
- **Chemin du point d'entrée confiné** au dépôt (pas de `..` ni de chemin
  absolu).
- **Limites de build configurables** : `OPENPARTS_BUILD_TIMEOUT_S` (120 s),
  `OPENPARTS_BUILD_MEMORY_MB`, `OPENPARTS_BUILD_CPUS`,
  `OPENPARTS_REPO_MAX_SIZE_MB`, `OPENPARTS_ARTIFACT_MAX_SIZE_MB`,
  `OPENPARTS_ALLOWED_GIT_HOSTS`.

### Bac à sable du build (phase 2)

Chaque build tourne dans un conteneur jetable lancé par un service dédié,
`build-runner` :

- le `build-runner` est le **seul** service qui parle à Docker, et seulement
  via un proxy de socket filtrant qui n'autorise que la création, le
  démarrage, l'attente et la suppression de conteneurs. Le worker n'a jamais
  accès au socket Docker ;
- il ne sait lancer que l'image OpenSCAD, avec des contraintes fixes, que la
  requête ne peut pas modifier :
  - pas de réseau (`--network none`) ;
  - système de fichiers racine en lecture seule, le dépôt monté en lecture
    seule, un seul dossier de sortie inscriptible et de taille limitée ;
  - utilisateur non root, aucune capacité, `no-new-privileges` ;
  - limites de CPU, de mémoire, de nombre de processus et de durée (120 s
    par défaut), puis destruction du conteneur ;
- OpenSCAD uniquement : aucune exécution de Python ni d'autre code
  utilisateur ;
- taille du dépôt cloné et des fichiers produits plafonnée ;
- en production, le runtime [gVisor](https://gvisor.dev/) (`runsc`) ajoute une
  isolation du noyau.

### URL de dépôt (phase 2)

Avant tout clonage : schéma `https` obligatoire, hôte dans
`OPENPARTS_ALLOWED_GIT_HOSTS` (par défaut github.com, gitlab.com et
codeberg.org), pas d'identifiants ni de port dans l'URL, et refus de toute
adresse résolue vers un réseau privé, local ou réservé. Ces contrôles
empêchent les requêtes vers le réseau interne (SSRF).

## Points d'attention sur la stack

- **OpenSCAD** : le moteur Manifold n'est disponible que dans les versions de
  développement. Sur Docker Hub, l'image officielle ne propose que des
  instantanés datés. En phase 2, un instantané sera figé par son empreinte
  (digest) et sa version vérifiée.
- **PrusaSlicer** : il n'existe pas d'image CLI Linux officielle. Le choix
  (AppImage extraite, paquet Debian ou compilation) sera fait en phase 2.
- **Garage** : l'image officielle ne contient que le binaire. On en dérive
  une image Alpine pour disposer d'un shell pendant l'initialisation. Garage
  écoute en IPv4 (`0.0.0.0`), car l'IPv6 n'est pas toujours disponible dans
  les conteneurs.
- **Proxy TLS** : derrière un proxy qui intercepte TLS (réseau d'entreprise),
  la construction des images a besoin du certificat de ce proxy. Le
  Dockerfile accepte un secret de build facultatif `extra_ca`, fourni par un
  `compose.override.yaml` local (ignoré par git) :

  ```yaml
  services:
    migrate:
      build:
        secrets: [extra_ca]
    worker:
      build:
        secrets: [extra_ca]
  secrets:
    extra_ca:
      file: /chemin/vers/ca-bundle.crt
  ```
