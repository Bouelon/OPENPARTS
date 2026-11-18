"""Commande openparts-admin : retrait et republication d'une pièce."""

from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from openparts import admin_cli
from openparts.admin_cli import AdminError, find_piece, hide_piece, show_piece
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
