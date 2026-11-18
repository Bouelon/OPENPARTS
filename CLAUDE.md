# Consignes pour Claude Code

Lire d'abord [ETAT.md](ETAT.md) : état du projet, ce qui est fait, ce qui
reste (la prochaine étape est la mise en ligne), points d'attention.

- Répondre et écrire en français : code commenté, messages d'erreur,
  documentation, commits (petits, explicites, au présent).
- Respecter les principes non négociables listés dans ETAT.md (bac à sable
  des builds, OpenSCAD uniquement, tout paramétrique, aucun secret dans le
  dépôt, AGPL-3.0).
- Pas de fonctionnalité sans test. Avant chaque commit : `make check`
  (ruff, mypy strict, pytest, lint/types/tests/build du site). Pour la pile
  Docker : `make e2e`, puis `make web-e2e`.
- Après une modification de l'API : `make openapi`. Après une modification
  des modèles : migration Alembic relue (voir docs/contributing.md).
- Toute nouvelle variable d'environnement va dans `.env.example` et dans
  `infra/docker-compose.yml`, documentée.
- Avancer par étapes validées : tests verts, commit, résumé, puis attendre
  la validation avant l'étape suivante.
- Tenir ETAT.md à jour à la fin de chaque étape.
