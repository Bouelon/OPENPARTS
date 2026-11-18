"""Relation de fork : du champ « forked_from » du manifeste aux pièces du catalogue."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import Piece
from openparts.services.pieces import link_forks, normalized_fork_url
from tests.helpers import make_settings

pytestmark = pytest.mark.db

SETTINGS = make_settings()


def test_url_d_origine_normalisee() -> None:
    assert normalized_fork_url(None, SETTINGS) is None
    assert (
        normalized_fork_url("https://GitHub.com/Atelier/Cale.git", SETTINGS)
        == "https://github.com/atelier/cale"
    )
    # Une URL non reconnue est gardée telle quelle (lien externe sur la fiche).
    assert normalized_fork_url("https://example.org/a/b/c", SETTINGS) == "https://example.org/a/b/c"


async def add(session: AsyncSession, host: str, repo: str, origin: str | None = None) -> Piece:
    piece = Piece(
        repo_url=f"https://{host}/atelier/{repo}",
        host=host,
        owner="atelier",
        repo=repo,
        name=repo,
        forked_from_url=origin,
    )
    session.add(piece)
    await session.flush()
    return piece


async def test_liens_dans_les_deux_sens(session: AsyncSession) -> None:
    # La dérivée est indexée avant l'origine, sur une autre forge.
    fork = await add(session, "codeberg.org", "cale-v2", "https://github.com/atelier/cale")
    await link_forks(session, fork)
    assert fork.forked_from_id is None  # origine pas encore au catalogue

    origin = await add(session, "github.com", "cale")
    await link_forks(session, origin)
    assert fork.forked_from_id == origin.id
    assert origin.forked_from_id is None

    # Et dans l'autre ordre : la dérivée trouve son origine.
    late = await add(session, "gitlab.com", "cale-v3", "https://github.com/atelier/cale")
    await link_forks(session, late)
    assert late.forked_from_id == origin.id


async def test_une_piece_ne_derive_pas_d_elle_meme(session: AsyncSession) -> None:
    piece = await add(session, "github.com", "boucle", "https://github.com/atelier/boucle")
    await link_forks(session, piece)
    assert piece.forked_from_id is None
