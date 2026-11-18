# OpenParts

Catalogue open source de pièces imprimables en 3D, pensé comme un « GitHub de
l'impression 3D » (nom provisoire).

Une pièce est un dépôt git public qui contient du code OpenSCAD et un
manifeste `piece.yaml`. La plateforme indexe ces dépôts, compile les pièces,
valide les fichiers produits et les expose dans un site de consultation.

**La source paramétrique est la vérité** : les fichiers STL et 3MF ne sont
qu'un cache, régénérable à tout moment.

> **État : phase 4 (site).** Une URL de dépôt suffit : la plateforme indexe
> chaque tag, construit la pièce dans un bac à sable, la valide et la publie
> sur le site, avec visionneuse 3D, téléchargements et ouverture dans le
> trancheur. Les comptes et webhooks arrivent en phase 5 (voir
> [la feuille de route](docs/roadmap.md)).

## Installation

Prérequis : Docker avec Compose v2.20 ou plus récent, et `make`.

```sh
make up
```

Cette commande crée `.env` avec des secrets aléatoires (à la première fois
seulement), construit les images, démarre tous les services et attend qu'ils
soient sains. Ensuite :

- le site : <http://localhost:8080>
- documentation de l'API : <http://localhost:8080/api/docs>
- état de la plateforme : <http://localhost:8080/api/health>

Le catalogue est vide au premier démarrage. Pour le peupler avec les trois
pièces d'exemple : `make e2e`.

Une fois `.env` créé, `docker compose up` fonctionne aussi directement.

```sh
make smoke   # vérifie /health et que le worker répond
make e2e     # les 3 pièces d'exemple : build, validation, catalogue, recherche
make web-e2e # tests du site (Playwright) sur la pile démarrée
make reindex # reconstruit l'index de recherche depuis la base
make down    # arrête la pile (les données sont conservées)
make clean   # arrête la pile et supprime ses données
make help    # toutes les commandes
```

## Architecture

```text
api/       API FastAPI, et code partagé : manifeste, modèles, configuration
worker/    tâches Dramatiq (indexation, build, validation)
web/       site Angular (rendu serveur, visionneuse three.js)
spec/      schéma du manifeste piece.yaml, exemples, documentation
infra/     docker-compose.yml, Dockerfiles, Caddyfile, initialisation de Garage
examples/  trois pièces d'exemple, servies comme dépôts git en développement
docs/      architecture, guide du contributeur, feuille de route
```

| Brique | Rôle |
|---|---|
| FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2 | API et modèle de données |
| PostgreSQL 18 | Pièces, versions, jobs, fichiers produits |
| Valkey 9 et Dramatiq 2 | File de tâches |
| Meilisearch | Recherche |
| Garage (local), Cloudflare R2 (production) | Stockage objet S3 |
| OpenSCAD 2026.11 (Manifold), trimesh, PrusaSlicer 2.9 | Build et validation, dans des conteneurs jetables |
| Angular 22 (SSR), three.js | Site de consultation |
| Caddy | Point d'entrée unique : site, `/api`, téléchargements |

Détails, modèle de données et sécurité : [docs/architecture.md](docs/architecture.md).

## Ajouter une pièce

1. Créez un dépôt git public sur github.com, gitlab.com ou codeberg.org.
2. Ajoutez votre fichier OpenSCAD, par exemple `src/piece.scad`. Les
   paramètres modifiables sont des variables de premier niveau.
3. Ajoutez un fichier `piece.yaml` à la racine :

   ```yaml
   name: Cale de porte
   version: 1.0.0
   license: CC-BY-SA-4.0
   description: Une cale de porte simple, imprimable sans support.
   entrypoint: src/piece.scad
   authors:
     - Camille Martin <camille@example.org>
   parameters:
     - name: hauteur
       type: number
       default: 20
       min: 5
       max: 60
       description: Hauteur de la cale, en mm.
   ```

4. Validez-le :

   ```sh
   uv run openparts-manifest validate piece.yaml
   ```

5. Publiez une version avec un tag git qui correspond à `version`
   (`v1.0.0` ou `1.0.0`).
6. Ajoutez la pièce au catalogue, puis suivez les jobs :

   ```sh
   curl -X POST http://localhost:8080/api/pieces \
        -H 'Content-Type: application/json' \
        -d '{"repo_url": "https://github.com/vous/cale-de-porte"}'
   # → {"piece": {...}, "job": {"id": "…", "kind": "index", "status": "queued"}, …}

   curl http://localhost:8080/api/pieces/<id de la pièce>/jobs   # indexation, builds, validations
   curl http://localhost:8080/api/jobs/<id du job>                # journal, résultat, liens de téléchargement
   ```

   Chaque tag de version donne une version, construite (STL, 3MF, vignette
   PNG) puis validée (étanchéité, dimensions, temps et filament estimés). Les
   versions sont immuables : pour corriger, publiez un nouveau tag, puis
   renvoyez la même requête `POST /pieces`.

Des pièces complètes servent d'exemple dans [examples/](examples/).

## Consulter le catalogue

```sh
curl 'http://localhost:8080/api/pieces?sort=recent&per_page=20'          # liste paginée
curl 'http://localhost:8080/api/search?q=crochet&material=PETG&tag=maison' # recherche et filtres
curl 'http://localhost:8080/api/pieces/by-slug/github.com/vous/cale-de-porte'  # fiche
curl -L -o cale.stl 'http://localhost:8080/api/files/<id du fichier>'  # téléchargement
```

Toutes les routes sont décrites sur <http://localhost:8080/api/docs> et dans
[spec/openapi.json](spec/openapi.json).

Tous les champs, les licences acceptées et les pièges YAML courants sont
décrits dans [spec/README.md](spec/README.md). Le schéma JSON
[spec/piece.schema.json](spec/piece.schema.json) permet la complétion et la
validation dans les éditeurs.

## Développement

```sh
make install   # environnement Python
make check     # lint, types (mypy strict), tests
```

Voir [docs/contributing.md](docs/contributing.md).

## Licence

Le code de la plateforme est sous licence [GNU AGPL v3](LICENSE). Chaque
pièce du catalogue garde sa propre licence, déclarée dans son manifeste. Les
logiciels tiers utilisés (OpenSCAD, PrusaSlicer…) et leurs licences sont
listés dans [THIRD_PARTY.md](THIRD_PARTY.md).
