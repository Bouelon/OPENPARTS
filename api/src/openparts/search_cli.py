"""Commande ``openparts-search`` : (re)construire l'index de recherche depuis la base."""

from __future__ import annotations

import argparse
import asyncio

from openparts.config import get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.search import SearchIndex
from openparts.services.catalog import reindex_all


async def reindex() -> int:
    """Vide l'index et y remet toutes les pièces publiées."""
    settings = get_settings()
    engine = create_engine(settings)
    search = SearchIndex.from_settings(settings, timeout_s=60)
    try:
        async with create_sessionmaker(engine)() as session:
            return await reindex_all(session, search)
    finally:
        await search.aclose()
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée."""
    parser = argparse.ArgumentParser(prog="openparts-search", description=__doc__)
    parser.add_argument("command", choices=["reindex"])
    parser.parse_args(argv)
    count = asyncio.run(reindex())
    print(f"index de recherche reconstruit : {count} pièce(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
