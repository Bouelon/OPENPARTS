# Logiciels tiers

OpenParts est publié sous licence [AGPL-3.0](LICENSE). Il s'appuie sur les
logiciels libres ci-dessous, chacun sous sa propre licence. Les noms et
marques cités appartiennent à leurs détenteurs ; leur mention indique
seulement que la plateforme utilise ces logiciels, sans partenariat ni
approbation de leur part.

Licences relevées dans les métadonnées des paquets et les étiquettes des
images (novembre 2026). Mettez ce fichier à jour à chaque nouvelle dépendance.

## Bac à sable des builds

Ces logiciels sont exécutés **sans modification**, dans des conteneurs
jetables. Les images sont construites localement à partir des sources
officielles indiquées.

| Logiciel | Version | Licence | Rôle | Source |
|---|---|---|---|---|
| OpenSCAD | 2026.11.16 | GPL-3.0-or-later (déclarée par l'image officielle) | Calcule la géométrie des pièces, exporte STL et 3MF, rend les vignettes | <https://github.com/openscad/openscad>, image `openscad/openscad` |
| Manifold (dans OpenSCAD) | 3.5.4 | Apache-2.0 | Moteur de géométrie | <https://github.com/elalish/manifold> |
| lib3mf (dans OpenSCAD) | 1.8.1 | BSD-2-Clause | Export 3MF | <https://github.com/3MFConsortium/lib3mf> |
| Mesa (dans OpenSCAD) | 25.0 | MIT | Rendu sans écran des vignettes | <https://mesa3d.org> |
| PrusaSlicer | 2.9.4 | AGPL-3.0 | Tranchage, estimation du temps et du filament | <https://github.com/prusa3d/PrusaSlicer>, paquet Ubuntu `prusa-slicer` (sources : `apt-get source prusa-slicer`) |
| Ubuntu | 26.04 LTS | licences diverses, libres | Base de l'image de tranchage | <https://ubuntu.com> |

PrusaSlicer est développé par Prusa Research. OpenParts l'utilise comme outil
de calcul, avec un profil d'imprimante générique : les estimations ne
concernent aucune imprimante d'une marque particulière.

## Services

| Logiciel | Version | Licence | Rôle |
|---|---|---|---|
| PostgreSQL | 18 | PostgreSQL License | Base de données |
| Valkey | 9.1 | BSD-3-Clause | File de tâches |
| Meilisearch | 1.57 | MIT (édition communautaire ; l'édition entreprise, sous BUSL-1.1, est une image distincte et n'est pas utilisée) | Recherche |
| Garage | 2.5.0 | AGPL-3.0 | Stockage objet compatible S3 (développement) |
| docker-socket-proxy (linuxserver.io) | 3.4.7 | GPL-3.0-only, avec HAProxy (GPL-2.0) | Filtre de l'API Docker |

## Bibliothèques Python

| Bibliothèque | Licence |
|---|---|
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| Pydantic, pydantic-settings | MIT |
| email-validator | Unlicense |
| SQLAlchemy, Alembic | MIT |
| asyncpg | Apache-2.0 |
| Dramatiq | LGPL-3.0-or-later |
| redis-py | MIT |
| httpx | BSD-3-Clause |
| boto3 | Apache-2.0 |
| ruamel.yaml | MIT |
| semver | BSD-3-Clause |
| license-expression | Apache-2.0 |
| dulwich | Apache-2.0 OR GPL-2.0-or-later |
| trimesh | MIT |
| NumPy | BSD-3-Clause (et composants sous 0BSD, MIT, Zlib, CC0-1.0) |

Outils de développement (non distribués) : ruff (MIT), mypy (MIT), pytest
(MIT), testcontainers (Apache-2.0), fakeredis (BSD-3-Clause).

## Obligations

- Aucun de ces logiciels n'est modifié. Si l'un d'eux devait l'être, les
  modifications seraient publiées selon sa licence.
- Quiconque distribue des images Docker d'OpenParts (registre public, etc.)
  doit les accompagner de ce fichier et permettre l'accès au code source des
  logiciels sous GPL ou AGPL qu'elles contiennent, par exemple par les liens
  ci-dessus.
- Le code d'OpenParts étant sous AGPL-3.0, le site publié doit proposer un
  lien vers son code source (section 13 de la licence) : prévu en phase 4.
