"""Commande ``openparts-admin`` : retirer une pièce du catalogue, ou la republier.

Supprimer son dépôt ne retire pas une pièce : sa source et ses fichiers restent
publiés, comme le permet sa licence. Le retrait se fait ici, sur demande de
l'auteur ou sur demande légale ; la raison est conservée. Une pièce retirée
n'apparaît plus nulle part (liste, recherche, fiche, fichiers : réponse 410)
et n'est plus indexée ; ses données restent en base, pour pouvoir la republier.

Exemples ::

    openparts-admin retirer github.com/atelier/cale --raison "demande de l'auteur"
    openparts-admin republier github.com/atelier/cale
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import sys
from typing import TYPE_CHECKING

from sqlalchemy import select

from openparts.config import get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.db.models import Piece
from openparts.search import SearchIndex
from openparts.services.catalog import sync_search

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class AdminError(Exception):
    """Commande impossible ; le message est destiné à l'administrateur."""


async def find_piece(session: AsyncSession, reference: str) -> Piece:
    """Pièce désignée par ``hôte/propriétaire/dépôt`` ou par l'URL de son dépôt."""
    slug = reference.strip().removeprefix("https://").removeprefix("http://")
    slug = slug.removesuffix("/").removesuffix(".git").lower()
    parts = slug.split("/")
    if len(parts) != 3:
        raise AdminError(f"référence attendue : hôte/propriétaire/dépôt (reçu « {reference} »)")
    host, owner, repo = parts
    piece = await session.scalar(
        select(Piece).where(Piece.host == host, Piece.owner == owner, Piece.repo == repo)
    )
    if piece is None:
        raise AdminError(f"pièce introuvable : {slug}")
    return piece


async def hide_piece(
    session: AsyncSession, reference: str, reason: str, now: dt.datetime | None = None
) -> Piece:
    """Retire la pièce du catalogue."""
    if not reason.strip():
        raise AdminError("indiquez la raison du retrait (--raison)")
    piece = await find_piece(session, reference)
    piece.hidden_at = now or dt.datetime.now(dt.UTC)
    piece.hidden_reason = reason.strip()
    piece.hidden_by_id = None  # retrait par l'administration : seule elle peut l'annuler
    piece.recheck_requested = False
    await session.commit()
    return piece


async def show_piece(session: AsyncSession, reference: str) -> Piece:
    """Republie une pièce retirée."""
    piece = await find_piece(session, reference)
    if piece.hidden_at is None:
        raise AdminError(f"la pièce {piece.slug} n'est pas retirée")
    piece.hidden_at = None
    piece.hidden_reason = None
    piece.hidden_by_id = None
    await session.commit()
    return piece


async def run(args: argparse.Namespace) -> str:
    """Exécute la commande et met l'index de recherche à jour."""
    settings = get_settings()
    engine = create_engine(settings)
    search = SearchIndex.from_settings(settings, timeout_s=30)
    try:
        async with create_sessionmaker(engine)() as session:
            if args.command == "retirer":
                piece = await hide_piece(session, args.piece, args.raison)
                message = f"pièce retirée du catalogue : {piece.slug}"
            else:
                piece = await show_piece(session, args.piece)
                message = f"pièce republiée : {piece.slug}"
            await sync_search(session, search, [piece.id])
            return message
    finally:
        await search.aclose()
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée."""
    parser = argparse.ArgumentParser(
        prog="openparts-admin",
        description="Retirer une pièce du catalogue, ou la republier.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    hide = commands.add_parser("retirer", help="retirer une pièce (demande de l'auteur, légale)")
    hide.add_argument("piece", help="hôte/propriétaire/dépôt, ou URL du dépôt")
    hide.add_argument("--raison", required=True, help="raison du retrait, conservée en base")
    show = commands.add_parser("republier", help="republier une pièce retirée")
    show.add_argument("piece", help="hôte/propriétaire/dépôt, ou URL du dépôt")
    args = parser.parse_args(argv)
    try:
        print(asyncio.run(run(args)))
    except AdminError as exc:
        print(f"erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
