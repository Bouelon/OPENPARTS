# Commandes courantes d'OpenParts. « make help » liste les cibles.

COMPOSE ?= docker compose
UV ?= uv

.DEFAULT_GOAL := help
.PHONY: help env up down logs ps smoke e2e install test test-fast lint fmt typecheck schema openapi reindex web-install web-check web-e2e check clean

help: ## Affiche cette aide
	@grep -hE '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-12s %s\n", $$1, $$2}'

env: ## Crée .env avec des secrets aléatoires (si absent)
	@infra/scripts/gen-env.sh

up: env ## Construit et démarre toute la pile, attend qu'elle soit saine
	$(COMPOSE) up --build --detach --wait
	@echo "Site : http://localhost:$${HTTP_PORT:-8080}  ·  API : http://localhost:$${HTTP_PORT:-8080}/api/docs"

down: ## Arrête la pile (les données sont conservées)
	$(COMPOSE) --profile examples down

logs: ## Suit les journaux de tous les services
	$(COMPOSE) logs --follow

ps: ## État des services
	$(COMPOSE) ps

smoke: ## Test de fumée sur la pile démarrée (/health, ping du worker)
	@infra/scripts/smoke.sh

e2e: env ## Bout en bout : les 3 pièces d'exemple, de l'URL aux fichiers téléchargeables
	OPENPARTS_INSECURE_GIT_HOSTS=git-examples $(COMPOSE) --profile examples up --build --detach --wait
	python3 infra/scripts/e2e.py

install: ## Installe l'environnement de développement Python
	$(UV) sync --all-packages

test: ## Lance tous les tests (PostgreSQL via testcontainers ou OPENPARTS_TEST_DATABASE_URL)
	$(UV) run pytest

test-fast: ## Tests sans base de données
	$(UV) run pytest -m "not db"

lint: ## Vérifie le style (ruff)
	$(UV) run ruff check .
	$(UV) run ruff format --check .

fmt: ## Formate le code (ruff)
	$(UV) run ruff check --fix .
	$(UV) run ruff format .

typecheck: ## Vérifie les types (mypy strict)
	$(UV) run mypy

schema: ## Régénère spec/piece.schema.json depuis le modèle
	$(UV) run openparts-manifest export-schema spec/piece.schema.json

openapi: ## Régénère spec/openapi.json (contrat de l'API) et les types du site
	$(UV) run python -m openparts.api.openapi spec/openapi.json
	cd web && npm run api:types

reindex: ## Reconstruit l'index de recherche depuis la base (pile démarrée)
	$(COMPOSE) exec api openparts-search reindex

web-install: ## Installe les dépendances du site
	cd web && npm ci

web-check: ## Site : lint, types, tests unitaires, build
	cd web && npm run lint && npm run typecheck && npm test && npm run build

web-e2e: ## Site : tests Playwright contre la pile démarrée (après make e2e)
	cd web && npm run e2e

check: lint typecheck test web-check ## Tout ce que vérifie la CI (hors pile Docker)

clean: ## Arrête la pile et SUPPRIME ses données (volumes)
	$(COMPOSE) --profile examples down --volumes --remove-orphans
