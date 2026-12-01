# OpenParts

**Catalogue libre de pièces imprimables en 3D, où chaque pièce est du code
OpenSCAD.** Réglez les mesures dans le navigateur : la plateforme construit le
STL ou le 3MF dans un bac à sable et le vérifie avec un vrai trancheur.

**An open catalogue of 3D-printable parts where every part is OpenSCAD
source.** Set the measurements in your browser: the platform builds the STL or
3MF in a sandbox and checks it with a real slicer.

- Site : <https://openparts.nexiondev.com> (≈ 600 pièces / parts)
- Comment ça marche, publier une pièce : <https://openparts.nexiondev.com/comment-ca-marche>
- How it works, publish a part: <https://openparts.nexiondev.com/en/comment-ca-marche>
- Licence / license: AGPL-3.0

## In English, briefly

A part is a public git repository, on any forge (GitHub, GitLab, Codeberg,
Forgejo…), holding an OpenSCAD file and a small `piece.yaml` manifest that
describes its parameters. Each git tag becomes an immutable version: its source
is archived, the part is built in a sandbox (OpenSCAD under gVisor, no
network), then sliced with PrusaSlicer to check the mesh and estimate print
time and filament. On the part's page, anyone can change the parameters and
download a part built for their values, or open it in PrusaSlicer, OrcaSlicer
or Bambu Studio. No account, no ads, no tracking.

**Contributing.** Publishing parts is the most useful contribution: see
[Ajouter une pièce](#ajouter-une-pièce) below (the manifest example is
readable without French) or the page above. For the platform itself
(FastAPI, PostgreSQL, Dramatiq, Meilisearch, Angular SSR, Docker Compose),
issues and pull requests are welcome, in English or French; start with
[docs/contributing.md](docs/contributing.md) and
[docs/architecture.md](docs/architecture.md). The project documentation and
code comments are written in French.

## En français

Une pièce est un dépôt git public qui contient du code OpenSCAD et un
manifeste `piece.yaml`. La plateforme indexe ces dépôts, archive la source de
chaque tag, construit la pièce dans un bac à sable, la valide (maillage,
dimensions, tranchage) et la publie sur le site, avec visionneuse 3D,
personnalisation des paramètres, téléchargements et ouverture dans le
trancheur. Une pièce reste disponible si son dépôt disparaît ; les auteurs se
connectent avec leur compte de forge pour gérer leurs pièces, et les dérivées
sont reliées à leur origine.

**La source paramétrique est la vérité** : les fichiers STL et 3MF ne sont
qu'un cache, régénérable à tout moment.

Pour contribuer : publier des pièces (voir [Ajouter une pièce](#ajouter-une-pièce)),
signaler un problème ou proposer une amélioration dans les issues, ou envoyer
une pull request ([guide du contributeur](docs/contributing.md)). Feuille de
route : [docs/roadmap.md](docs/roadmap.md) ; état détaillé du projet :
[ETAT.md](ETAT.md).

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
| Valkey 9 et Dramatiq 2 | File de tâches, vérification périodique des dépôts |
| Meilisearch | Recherche |
| Garage (local), Cloudflare R2 (production) | Stockage objet S3 |
| OpenSCAD 2026.11 (Manifold), trimesh, PrusaSlicer 2.9 | Build et validation, dans des conteneurs jetables |
| Angular 22 (SSR), three.js | Site de consultation |
| Caddy | Point d'entrée unique : site, `/api`, téléchargements |

Détails, modèle de données et sécurité : [docs/architecture.md](docs/architecture.md).

## Ajouter une pièce

1. Créez un dépôt git public sur la forge de votre choix : GitHub, GitLab,
   Codeberg, ou votre propre instance Forgejo ou Gitea, pourvu qu'elle soit
   joignable depuis Internet en https.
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

   Chaque tag de version donne une version : sa source est archivée, puis
   elle est construite (STL, 3MF, vignette PNG) et validée (étanchéité,
   dimensions, temps et filament estimés). Les versions sont immuables : pour
   corriger, publiez un nouveau tag.

7. Facultatif : pour qu'un nouveau tag soit publié aussitôt, ajoutez dans
   les réglages du dépôt un webhook vers l'adresse affichée sur la fiche
   (rubrique « Vous êtes l'auteur ? »), pour les événements « push » ou
   « tag », sans secret :

   ```text
   https://<site>/api/hooks/github.com/vous/cale-de-porte
   ```

   Sans webhook, OpenParts relit le dépôt toutes les 6 heures.

Pour une pièce dérivée d'une autre, indiquez le dépôt d'origine dans le
manifeste (`forked_from: https://…`) : la fiche relie les deux pièces.

Une fois connecté (avec votre compte de forge), prouvez que vous gérez le
dépôt depuis la fiche (rubrique « Vous êtes l'auteur ? ») : par la forge en un
clic si elle est proposée à la connexion, sinon en poussant un tag de
vérification. Vous pouvez alors relire le dépôt à la demande, retirer la pièce
du catalogue ou la republier.

Si le dépôt disparaît, la pièce reste dans le catalogue : la source de chaque
version est archivée et téléchargeable sur la fiche. Pour retirer une pièce,
voir [docs/architecture.md](docs/architecture.md#mémoire-des-pièces).

Des pièces complètes servent d'exemple dans [examples/](examples/).

## Activer la connexion

La connexion est désactivée tant qu'aucune forge n'est configurée. Pour
chaque forge proposée :

1. créez une application OAuth sur la forge (GitHub : *Settings → Developer
   settings → OAuth Apps* ; GitLab : *Preferences → Applications*, portées
   `read_user` et `read_api` ; Forgejo et Gitea : *Paramètres → Applications*),
   avec l'adresse de retour `<SITE_URL>/api/auth/callback/<id>` ;
2. déclarez-la dans `.env`, sur une ligne :

   ```sh
   OPENPARTS_OAUTH_PROVIDERS=[{"id":"codeberg","kind":"forgejo","host":"codeberg.org","name":"Codeberg","client_id":"…","client_secret":"…"}]
   ```

   `kind` vaut `github`, `gitlab` ou `forgejo` (aussi pour Gitea) ; `url` et
   `api_url` se règlent pour une instance auto-hébergée. `OPENPARTS_SECRET_KEY`
   est générée par `make env`.

## Pages légales

Le site publie des mentions légales, une politique de confidentialité et des
conditions d'utilisation (liens en pied de page). Les coordonnées propres à
votre instance viennent de `.env` : `OPENPARTS_CONTACT_EMAIL` (contact pour
les retraits et les données personnelles), `OPENPARTS_PUBLISHER` (éditeur ;
vide pour un particulier non professionnel) et `OPENPARTS_HOSTING`
(hébergeur). Relisez les textes (`web/src/app/pages/legal/`) avant d'ouvrir
une instance au public : ils décrivent les données et les cookies de la
plateforme telle qu'elle est livrée.

## Personnaliser une pièce

Sur la fiche d'une pièce, la rubrique « Personnaliser cette pièce » propose un
champ par paramètre (curseur, case à cocher, liste ou texte), dans les limites
déclarées par l'auteur. La variante est construite par la plateforme, avec le
même OpenSCAD que la version d'origine, puis validée : aperçu 3D, dimensions,
temps et filament estimés, 3MF et ouverture dans le trancheur. Une variante
déjà demandée est servie tout de suite.

```sh
curl -X POST http://localhost:8080/api/pieces/<id>/versions/v1.0.0/variants \
     -H 'Content-Type: application/json' -d '{"parameters": {"hauteur": 40}}'
```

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
