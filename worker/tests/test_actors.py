"""Acteur ping, exécuté par un vrai worker Dramatiq sur un broker en mémoire."""

from __future__ import annotations

import dramatiq
import fakeredis
import pytest
from dramatiq.brokers.stub import StubBroker

from openparts_worker.actors import PING_TTL_S, ping, ping_key


def test_ping_repond_pong(
    broker: StubBroker, worker: dramatiq.Worker, fake_valkey: fakeredis.FakeRedis
) -> None:
    ping.send("jeton")
    broker.join(ping.queue_name)
    worker.join()
    assert fake_valkey.get(ping_key("jeton")) == "pong"
    assert 0 < fake_valkey.ttl(ping_key("jeton")) <= PING_TTL_S


@pytest.mark.parametrize("token", ["", "x" * 65])
@pytest.mark.usefixtures("worker", "fake_valkey")
def test_ping_refuse_un_jeton_invalide(broker: StubBroker, token: str) -> None:
    ping.send(token)
    with pytest.raises(ValueError, match="jeton de ping invalide"):
        broker.join(ping.queue_name)


def test_ping_ne_reessaie_pas() -> None:
    assert ping.options["max_retries"] == 0


# --------------------------------------------------------------------------- acteurs de jobs

from collections.abc import AsyncIterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from typing import Any  # noqa: E402

from openparts.db.models import JobKind  # noqa: E402
from openparts.queue import ACTORS  # noqa: E402
from openparts_worker import actors  # noqa: E402
from openparts_worker.context import WorkerContext, set_context  # noqa: E402


@pytest.mark.parametrize(
    ("actor", "kind"),
    [
        (actors.index_piece, JobKind.INDEX),
        (actors.build_version, JobKind.BUILD),
        (actors.validate_version, JobKind.VALIDATE),
    ],
)
def test_acteurs_alignes_sur_la_file(actor: dramatiq.Actor[Any, Any], kind: JobKind) -> None:
    """L'API envoie par nom d'acteur et par file : les deux doivent correspondre."""
    name, queue = ACTORS[kind]
    assert actor.actor_name == name
    assert actor.queue_name == queue.value
    assert actor.options["max_retries"] == 0


@pytest.mark.parametrize(
    ("actor", "kind"),
    [
        (actors.index_piece, JobKind.INDEX),
        (actors.build_version, JobKind.BUILD),
        (actors.validate_version, JobKind.VALIDATE),
    ],
)
async def test_acteurs_deleguent_a_run_job(
    monkeypatch: pytest.MonkeyPatch, actor: dramatiq.Actor[Any, Any], kind: JobKind
) -> None:
    calls: list[tuple[str, JobKind]] = []

    async def fake_run_job(session: object, job_id: str, job_kind: JobKind, body: object) -> None:
        calls.append((job_id, job_kind))

    @asynccontextmanager
    async def fake_session() -> AsyncIterator[object]:
        yield object()

    monkeypatch.setattr(actors, "run_job", fake_run_job)
    context = WorkerContext(
        settings=None,  # type: ignore[arg-type]
        sessionmaker=fake_session,  # type: ignore[arg-type]
        storage=None,  # type: ignore[arg-type]
        broker=None,  # type: ignore[arg-type]
        sandbox=None,
    )
    set_context(context)
    try:
        await actor.fn.__wrapped__("job-1")  # type: ignore[attr-defined]
    finally:
        set_context(None)
    assert calls == [("job-1", kind)]


async def test_l_index_de_recherche_suit_chaque_job(monkeypatch: pytest.MonkeyPatch) -> None:
    synced: list[list[object]] = []

    class Job:
        piece_id = "piece-1"

    async def fake_run_job(session: object, job_id: str, job_kind: JobKind, body: object) -> Job:
        return Job()

    async def fake_sync(session: object, search: object, piece_ids: list[object]) -> None:
        synced.append(piece_ids)

    @asynccontextmanager
    async def fake_session() -> AsyncIterator[object]:
        yield object()

    monkeypatch.setattr(actors, "run_job", fake_run_job)
    monkeypatch.setattr(actors, "sync_search", fake_sync)
    context = WorkerContext(
        settings=None,  # type: ignore[arg-type]
        sessionmaker=fake_session,  # type: ignore[arg-type]
        storage=None,  # type: ignore[arg-type]
        broker=None,  # type: ignore[arg-type]
        sandbox=None,
        search=object(),  # type: ignore[arg-type]
    )
    await actors.execute(context, "job-1", JobKind.BUILD, lambda *_: None)  # type: ignore[arg-type]
    assert synced == [["piece-1"]]
    context.search = None
    await actors.execute(context, "job-2", JobKind.BUILD, lambda *_: None)  # type: ignore[arg-type]
    assert synced == [["piece-1"]]


@pytest.mark.parametrize(("kind", "expected"), [(JobKind.INDEX, 1), (JobKind.BUILD, 0)])
async def test_relance_apres_une_indexation(
    monkeypatch: pytest.MonkeyPatch, kind: JobKind, expected: int
) -> None:
    """Un webhook reçu pendant l'indexation relance une indexation à la fin de celle-ci."""
    followed: list[object] = []

    class Job:
        piece_id = "piece-1"

    class Piece:
        slug = "codeberg.org/a/b"

    piece = Piece()

    class Session:
        async def get_one(self, model: object, ident: object) -> Piece:
            assert ident == "piece-1"
            return piece

    async def fake_run_job(session: object, job_id: str, job_kind: JobKind, body: object) -> Job:
        return Job()

    async def fake_follow_up(
        session: object, broker: object, settings: object, item: Piece
    ) -> None:
        followed.append(item)
        raise RuntimeError("file indisponible")  # journalisée, sans faire échouer l'acteur

    @asynccontextmanager
    async def fake_session() -> AsyncIterator[Session]:
        yield Session()

    monkeypatch.setattr(actors, "run_job", fake_run_job)
    monkeypatch.setattr(actors, "follow_up_check", fake_follow_up)
    context = WorkerContext(
        settings=None,  # type: ignore[arg-type]
        sessionmaker=fake_session,  # type: ignore[arg-type]
        storage=None,  # type: ignore[arg-type]
        broker=None,  # type: ignore[arg-type]
        sandbox=None,
    )
    await actors.execute(context, "job-1", kind, lambda *_: None)  # type: ignore[arg-type]
    assert followed == [piece] * expected
