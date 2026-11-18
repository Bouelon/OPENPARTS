# Guide du contributeur

Ce guide concerne le code de la plateforme. Pour publier une pièce, voir la
section « Ajouter une pièce » du [README](../README.md#ajouter-une-pièce).

## Prérequis

- [uv](https://docs.astral.sh/uv/) 0.13 ou plus récent (il installe Python
  3.13 si besoin) ;
- Docker avec Compose v2.20 ou plus récent (directive `include`) ;
- `make`.

## Installation

```sh
make install   # environnement Python (uv sync --all-packages)
make up        # toute la pile Docker, secrets générés dans .env
make smoke     # vérifie /health et la file de tâches
```

## Vérifications

```sh
make check      # tout ce que vérifie la CI : lint, types, tests
make lint       # ruff (style et erreurs courantes)
make fmt        # corrige le formatage
make typecheck  # mypy strict
make test       # pytest
make test-fast  # tests sans base de données
```

Les tests marqués `docker` lancent de vrais conteneurs de build pour vérifier
le bac à sable (réseau coupé, lecture seule, délai, mémoire…). Ils sont
ignorés sans Docker. Ceux qui utilisent l'image OpenSCAD sont ignorés si elle
n'est pas construite (`docker compose build sandbox-openscad`).

```sh
make e2e   # pile complète + les 3 pièces d'exemple, de l'URL aux fichiers
```

Commandes d'administration, dans le conteneur de l'API :

```sh
docker compose exec api openparts-admin retirer github.com/atelier/cale --raison "demande de l'auteur"
docker compose exec api openparts-admin republier github.com/atelier/cale
docker compose exec api openparts-search reindex
```

### Site (web/)

```sh
make web-install   # npm ci
make web-check     # ESLint, TypeScript strict, Vitest, build
make e2e           # pile complète + pièces d'exemple
make web-e2e       # Playwright (ordinateur et téléphone, audit axe WCAG 2.2 AA)
```

Les types de l'API utilisés par le site sont générés depuis
`spec/openapi.json` : `make openapi` régénère les deux. Détails dans
[web/README.md](../web/README.md) ; décisions d'interface dans
[DESIGN.md](../DESIGN.md).

Les tests marqués `meili` utilisent un vrai Meilisearch :
`OPENPARTS_TEST_MEILI_URL` (et `OPENPARTS_TEST_MEILI_KEY`) s'ils sont
définis, sinon un conteneur jetable lancé par testcontainers.

Après une modification de l'API, régénérez son contrat (un test échoue sinon) :

```sh
make openapi   # écrit spec/openapi.json
```

Les tests marqués `db` utilisent un vrai PostgreSQL 18 :

- si `OPENPARTS_TEST_DATABASE_URL` est définie (URL `postgresql+asyncpg://`),
  ils l'utilisent : chaque session de tests y crée puis supprime sa propre
  base ;
- sinon, ils lancent un conteneur jetable avec testcontainers (Docker
  requis).

## Règles

- **Pas de fonctionnalité sans test.** Chaque service a ses tests.
- **Typage strict** : `mypy --strict` doit passer, sans `type: ignore` non
  justifié.
- **Commits petits et explicites, en français**, au présent : « Ajoute… »,
  « Corrige… ».
- **Aucun secret dans le dépôt.** Toute nouvelle variable est documentée dans
  `.env.example`, avec une valeur factice ou `__GENERE_HEX32__`.
- **Messages destinés aux utilisateurs en français.** Les erreurs du
  manifeste indiquent toujours le champ, la ligne et la correction attendue.

## Modifier le manifeste

1. Modifiez le modèle dans `api/src/openparts/manifest/model.py`.
2. Ajoutez des tests dans `api/tests/manifest/`, et un exemple dans
   `spec/examples/` si c'est utile (un exemple invalide décrit l'erreur
   attendue avec `# attendu: …`).
3. Régénérez le schéma : `make schema`.
4. Mettez à jour `spec/README.md`.

## Modifier le schéma de la base

1. Modifiez les modèles dans `api/src/openparts/db/models.py`.
2. Générez une migration, puis relisez-la :

   ```sh
   export OPENPARTS_DATABASE_URL=postgresql+asyncpg://…
   cd api && uv run alembic revision --autogenerate -m "description"
   ```

3. Le test `test_migrations.py` vérifie que montée et descente fonctionnent,
   et que les migrations correspondent exactement aux modèles.

## Licence

Le code de la plateforme est sous licence [AGPL-3.0](../LICENSE). En
contribuant, vous acceptez que vos contributions soient publiées sous cette
licence.
