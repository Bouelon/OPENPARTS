"""POST /hooks/{hôte}/{propriétaire}/{dépôt} : le signal des forges."""

from __future__ import annotations

import datetime as dt

import httpx
import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import BuildJob, JobKind, Piece
from openparts.queue import Queue
from tests.api.test_pieces_route import broker, client

__all__ = ["broker", "client"]

pytestmark = pytest.mark.db

HOOK = "/hooks/git.atelier.fr/camille/cale"


async def add_piece(session: AsyncSession, **fields: object) -> Piece:
    piece = Piece(
        repo_url="https://git.atelier.fr/camille/cale",
        host="git.atelier.fr",
        owner="camille",
        repo="cale",
        name="Cale",
        **fields,
    )
    session.add(piece)
    await session.commit()
    return piece


@pytest.mark.parametrize(
    "headers",
    [
        {"X-GitHub-Event": "push", "Content-Type": "application/json"},
        {"X-Gitea-Event": "push", "X-Forgejo-Event": "push"},
        {"X-Gitlab-Event": "Tag Push Hook", "X-Gitlab-Token": "inutile"},
        {},
    ],
)
async def test_webhook_de_n_importe_quelle_forge(
    client: httpx.AsyncClient,
    session: AsyncSession,
    broker: StubBroker,
    headers: dict[str, str],
) -> None:
    piece = await add_piece(session)
    response = await client.post(HOOK, headers=headers, content=b'{"ref": "refs/tags/v1.0.0"}')
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    job = await session.get_one(BuildJob, body["job_id"])
    assert (job.kind, job.piece_id) == (JobKind.INDEX, piece.id)
    assert len(broker.queues[Queue.INDEX.value].queue) == 1


async def test_les_webhooks_ne_s_empilent_pas(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    piece = await add_piece(session)
    first = (await client.post(HOOK)).json()
    second = (await client.post(HOOK)).json()
    assert second == {"status": "pending", "job_id": first["job_id"]}
    jobs = await session.scalars(select(BuildJob).where(BuildJob.piece_id == piece.id))
    assert len(list(jobs)) == 1


async def test_adresse_insensible_a_la_casse(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    await add_piece(session)
    assert (await client.post("/hooks/Git.Atelier.fr/Camille/Cale")).status_code == 202


async def test_ping_de_github(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_piece(session)
    response = await client.post(HOOK, headers={"X-GitHub-Event": "ping"})
    assert response.status_code == 200
    assert response.json() == {"status": "pong", "job_id": None}


async def test_piece_inconnue(client: httpx.AsyncClient) -> None:
    response = await client.post("/hooks/codeberg.org/personne/rien")
    assert response.status_code == 404


async def test_piece_retiree(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_piece(session, hidden_at=dt.datetime.now(dt.UTC), hidden_reason="demande")
    response = await client.post(HOOK)
    assert response.status_code == 410
    assert response.json()["detail"] == "pièce retirée du catalogue"
