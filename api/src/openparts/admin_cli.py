"""Commande ``openparts-admin`` : retirer une pièce du catalogue, ou la republier ;
calculer les vecteurs de similarité qui manquent ; compter les téléchargements ;
lister les recherches.

Supprimer son dépôt ne retire pas une pièce : sa source et ses fichiers restent
publiés, comme le permet sa licence. Le retrait se fait ici, sur demande de
l'auteur ou sur demande légale ; la raison est conservée. Une pièce retirée
n'apparaît plus nulle part (liste, recherche, fiche, fichiers : réponse 410)
et n'est plus indexée ; ses données restent en base, pour pouvoir la republier.

Exemples ::

    openparts-admin retirer github.com/atelier/cale --raison "demande de l'auteur"
    openparts-admin republier github.com/atelier/cale
    openparts-admin similarite --limite 50
    openparts-admin telechargements --jours 7
    openparts-admin recherches --jours 30 --sans-resultat

``similarite`` relance la validation de la dernière version des pièces publiées
qui n'ont pas encore de vecteur de similarité (pièces publiées avant cette
fonction) : la validation le calcule. À lancer par lots, la file est partagée
avec les builds des visiteurs.

``telechargements`` affiche, par pièce, les clics « Télécharger » et « Ouvrir
dans le trancheur » signalés par le site sur la période. ``recherches`` liste
les textes cherchés et leur nombre de résultats : ceux qui n'en donnent aucun
disent quelles pièces manquent.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import sys
from typing import TYPE_CHECKING

import dramatiq
from sqlalchemy import select

from openparts.config import get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.db.models import Artifact, ArtifactKind, JobKind, Piece, Version
from openparts.manifest import Manifest
from openparts.queue import create_broker
from openparts.search import SearchIndex
from openparts.services.artifacts import parameters_hash
from openparts.services.catalog import published, semver_key, sync_search
from openparts.services.clicks import ClickTotal, click_totals
from openparts.services.jobs import create_job, dispatch
from openparts.services.searches import SearchTotal, search_totals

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


async def missing_embeddings(session: AsyncSession) -> list[Version]:
    """Dernière version des pièces publiées, construite, sans vecteur de similarité."""
    versions = await session.scalars(
        select(Version).join(Piece, Piece.id == Version.piece_id).where(published())
    )
    latest: dict[object, Version] = {}
    for version in versions:
        current = latest.get(version.piece_id)
        if current is None or semver_key(version) > semver_key(current):
            latest[version.piece_id] = version
    pending = [v for v in latest.values() if v.embedding is None]
    if not pending:
        return []
    built = {
        (version_id, params)
        for version_id, params in (
            await session.execute(
                select(Artifact.version_id, Artifact.parameters_hash).where(
                    Artifact.version_id.in_([v.id for v in pending]),
                    Artifact.kind == ArtifactKind.STL,
                )
            )
        ).all()
    }
    return sorted(
        (
            v
            for v in pending
            if (v.id, parameters_hash(Manifest.model_validate(v.manifest).default_parameters()))
            in built
        ),
        key=lambda v: (v.created_at, v.id),
    )


async def queue_embeddings(
    session: AsyncSession, broker: dramatiq.Broker, limit: int | None
) -> int:
    """Met en file la validation (qui calcule le vecteur) des versions qui n'en ont pas."""
    versions = (await missing_embeddings(session))[:limit]
    for version in versions:
        piece = await session.get_one(Piece, version.piece_id)
        job = await create_job(session, JobKind.VALIDATE, piece, version)
        await dispatch(session, broker, job)
    return len(versions)


def clicks_report(totals: list[ClickTotal], days: int) -> str:
    """Tableau texte des clics par pièce."""
    downloads = sum(t.downloads for t in totals)
    slicer = sum(t.slicer for t in totals)
    lines = [
        f"{days} dernier(s) jour(s) : {downloads} téléchargement(s), "
        f"{slicer} ouverture(s) dans un trancheur, {len(totals)} pièce(s)"
    ]
    lines += [f"{t.downloads:6} {t.slicer:6}  {t.slug}" for t in totals]
    return "\n".join(lines)


def searches_report(totals: list[SearchTotal], days: int, *, empty_only: bool) -> str:
    """Tableau texte des recherches : nombre, résultats, texte."""
    if empty_only:
        totals = [t for t in totals if t.results == 0]
    missing = sum(1 for t in totals if t.results == 0)
    lines = [
        f"{days} dernier(s) jour(s) : {sum(t.count for t in totals)} recherche(s), "
        f"{len(totals)} texte(s) différent(s), dont {missing} sans résultat"
    ]
    lines += [f"{t.count:6} {t.results:6}  {t.query}" for t in totals]
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> str:
    """Exécute la commande et met l'index de recherche à jour."""
    settings = get_settings()
    engine = create_engine(settings)
    if args.command == "recherches":
        try:
            async with create_sessionmaker(engine)() as session:
                since = dt.datetime.now(dt.UTC).date() - dt.timedelta(days=args.jours - 1)
                totals = await search_totals(session, since)
                return searches_report(totals, args.jours, empty_only=args.sans_resultat)
        finally:
            await engine.dispose()
    if args.command == "telechargements":
        try:
            async with create_sessionmaker(engine)() as session:
                since = dt.datetime.now(dt.UTC).date() - dt.timedelta(days=args.jours - 1)
                return clicks_report(await click_totals(session, since), args.jours)
        finally:
            await engine.dispose()
    if args.command == "similarite":
        broker = create_broker(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                count = await queue_embeddings(session, broker, args.limite)
                return f"{count} validation(s) mise(s) en file pour calculer le vecteur"
        finally:
            broker.close()
            await engine.dispose()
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
        description="Retirer ou republier une pièce ; similarité ; téléchargements ; recherches.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    hide = commands.add_parser("retirer", help="retirer une pièce (demande de l'auteur, légale)")
    hide.add_argument("piece", help="hôte/propriétaire/dépôt, ou URL du dépôt")
    hide.add_argument("--raison", required=True, help="raison du retrait, conservée en base")
    show = commands.add_parser("republier", help="republier une pièce retirée")
    show.add_argument("piece", help="hôte/propriétaire/dépôt, ou URL du dépôt")
    similar = commands.add_parser(
        "similarite", help="calculer les vecteurs de similarité manquants (relance la validation)"
    )
    similar.add_argument(
        "--limite", type=int, default=None, help="nombre maximal de pièces traitées"
    )
    clicks = commands.add_parser(
        "telechargements", help="clics « Télécharger » et « trancheur » par pièce"
    )
    clicks.add_argument(
        "--jours", type=int, default=7, help="période, en jours (aujourd'hui compris)"
    )
    searches = commands.add_parser("recherches", help="textes recherchés sur le site")
    searches.add_argument("--jours", type=int, default=30, help="période, en jours")
    searches.add_argument(
        "--sans-resultat", action="store_true", help="seulement les recherches sans résultat"
    )
    args = parser.parse_args(argv)
    try:
        print(asyncio.run(run(args)))
    except AdminError as exc:
        print(f"erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
