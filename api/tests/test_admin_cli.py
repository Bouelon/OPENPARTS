"""Commande openparts-admin : retrait et republication d'une pièce."""

from __future__ import annotations

import datetime as dt

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts import admin_cli
from openparts.admin_cli import AdminError, find_piece, hide_piece, show_piece
from openparts.db.models import BuildJob, JobKind, Version
from openparts.services.clicks import ClickTotal
from openparts.services.searches import SearchTotal
from tests.seed import add_piece, manifest

pytestmark = pytest.mark.db


@pytest.mark.parametrize(
    "reference",
    [
        "github.com/atelier/cale",
        "https://github.com/Atelier/Cale.git",
        "https://github.com/atelier/cale/",
    ],
)
async def test_designation_d_une_piece(session: AsyncSession, reference: str) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    assert (await find_piece(session, reference)).id == piece.id


@pytest.mark.parametrize(
    ("reference", "message"),
    [("github.com/atelier", "hôte/propriétaire/dépôt"), ("github.com/a/rien", "introuvable")],
)
async def test_designation_invalide(session: AsyncSession, reference: str, message: str) -> None:
    with pytest.raises(AdminError, match=message):
        await find_piece(session, reference)


async def test_retrait_puis_republication(session: AsyncSession) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    now = dt.datetime(2026, 11, 18, tzinfo=dt.UTC)
    await hide_piece(session, "github.com/atelier/cale", "  demande de l'auteur ", now)
    assert piece.hidden_at == now
    assert piece.hidden_reason == "demande de l'auteur"

    shown = await show_piece(session, "github.com/atelier/cale")
    assert (shown.hidden_at, shown.hidden_reason) == (None, None)
    with pytest.raises(AdminError, match="n'est pas retirée"):
        await show_piece(session, "github.com/atelier/cale")


async def test_raison_obligatoire(session: AsyncSession) -> None:
    await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    with pytest.raises(AdminError, match="raison"):
        await hide_piece(session, "github.com/atelier/cale", " ")


def test_ligne_de_commande(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_run(args: object) -> str:
        raise AdminError("pièce introuvable : a/b/c")

    monkeypatch.setattr(admin_cli, "run", fake_run)
    assert admin_cli.main(["retirer", "a/b/c", "--raison", "x"]) == 1
    assert "pièce introuvable" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        admin_cli.main(["retirer", "a/b/c"])  # --raison obligatoire


async def test_vecteurs_de_similarite_manquants(session: AsyncSession) -> None:
    sans = await add_piece(
        session,
        "sans",
        [("v1.0.0", manifest("Sans", "1.0.0")), ("v2.0.0", manifest("Sans", "2.0.0"))],
    )
    avec = await add_piece(session, "avec", [("v1.0.0", manifest("Avec", "1.0.0"))])
    await add_piece(session, "non-construite", [("v1.0.0", manifest("NC", "1.0.0"))], built=False)
    retiree = await add_piece(session, "retiree", [("v1.0.0", manifest("Retirée", "1.0.0"))])
    retiree.hidden_at = dt.datetime.now(dt.UTC)
    version_avec = await session.scalar(select(Version).where(Version.piece_id == avec.id))
    assert version_avec is not None
    version_avec.embedding, version_avec.embedding_model = [1.0] + [0.0] * 767, "m"
    await session.flush()

    pending = await admin_cli.missing_embeddings(session)
    assert [(v.piece_id, v.semver) for v in pending] == [(sans.id, "2.0.0")]

    broker = StubBroker()
    broker.declare_queue("build")
    avant = set(await session.scalars(select(BuildJob.id)))  # jobs créés par le jeu d'essai
    assert await admin_cli.queue_embeddings(session, broker, limit=None) == 1
    nouveaux = (await session.scalars(select(BuildJob).where(BuildJob.id.not_in(avant)))).all()
    assert [(j.kind, j.piece_id, j.parameters) for j in nouveaux] == [
        (JobKind.VALIDATE, sans.id, None)
    ]
    assert broker.queues["build"].qsize() == 1  # message envoyé dans la file des builds
    assert await admin_cli.queue_embeddings(session, broker, limit=0) == 0


def test_rapport_des_clics() -> None:
    totals = [ClickTotal("github.com/a/cale", 3, 1), ClickTotal("github.com/a/vis", 1, 0)]
    assert admin_cli.clicks_report(totals, 7).splitlines() == [
        "7 dernier(s) jour(s) : 4 téléchargement(s), 1 ouverture(s) dans un trancheur, 2 pièce(s)",
        "     3      1  github.com/a/cale",
        "     1      0  github.com/a/vis",
    ]


def test_rapport_des_recherches() -> None:
    totals = [SearchTotal("support esp32", 3, 0), SearchTotal("cale", 2, 14)]
    assert admin_cli.searches_report(totals, 30, empty_only=False).splitlines() == [
        "30 dernier(s) jour(s) : 5 recherche(s), 2 texte(s) différent(s), dont 1 sans résultat",
        "     3      0  support esp32",
        "     2     14  cale",
    ]
    assert admin_cli.searches_report(totals, 30, empty_only=True).splitlines()[1:] == [
        "     3      0  support esp32"
    ]
