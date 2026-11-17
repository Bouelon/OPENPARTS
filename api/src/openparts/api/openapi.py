"""Export du contrat OpenAPI (``spec/openapi.json``), source du client du site."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.config import Settings

#: Paramètres factices : le contrat ne dépend d'aucune configuration réelle.
_PLACEHOLDER = {
    "database_url": "postgresql+asyncpg://openparts@localhost/openparts",
    "valkey_url": "redis://localhost:6379/0",
    "meili_url": "http://localhost:7700",
    "meili_master_key": "x",
    "s3_endpoint_url": "http://localhost:3900",
    "s3_access_key_id": "x",
    "s3_secret_access_key": "x",
}


def render_openapi() -> str:
    """Texte exact de ``spec/openapi.json``."""
    app = create_app(resources=Resources(settings=Settings.model_validate(_PLACEHOLDER)))
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    """``python -m openparts.api.openapi <fichier>`` écrit le contrat."""
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    content = render_openapi()
    if target is None:
        sys.stdout.write(content)
    else:
        target.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
