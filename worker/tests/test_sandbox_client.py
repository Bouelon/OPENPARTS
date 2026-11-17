"""Client du runner et contexte du worker."""

from __future__ import annotations

import json
import uuid

import httpx
import pytest

from openparts.config import get_settings
from openparts_worker.context import get_context, set_context
from openparts_worker.sandbox import SandboxClient, SandboxError, SandboxResult

JOB = uuid.UUID("12345678-1234-5678-1234-567812345678")


def client_with(handler: httpx.MockTransport) -> SandboxClient:
    client = SandboxClient("http://runner:8080", "jeton", 10)
    client._client = httpx.AsyncClient(
        transport=handler, base_url="http://runner:8080", headers={"Authorization": "Bearer jeton"}
    )
    return client


async def test_execution() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "exit_code": 0,
                "timed_out": False,
                "oom_killed": False,
                "duration_s": 1.2,
                "timeout_s": 120,
                "logs": "ok",
            },
        )

    client = client_with(httpx.MockTransport(handler))
    result = await client.run(JOB, "openscad", entrypoint="a.scad", parameters={"x": 1})
    await client.aclose()
    assert result.ok
    assert seen[0].headers["Authorization"] == "Bearer jeton"
    assert json.loads(seen[0].content) == {
        "job_id": str(JOB),
        "task": "openscad",
        "entrypoint": "a.scad",
        "parameters": {"x": 1},
    }


async def test_refus_du_runner() -> None:
    client = client_with(
        httpx.MockTransport(
            lambda r: httpx.Response(422, json={"detail": "point d'entrée invalide"})
        )
    )
    with pytest.raises(SandboxError, match="HTTP 422 point d'entrée invalide"):
        await client.run(JOB, "openscad")


async def test_runner_injoignable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refusé")

    with pytest.raises(SandboxError, match="injoignable"):
        await client_with(httpx.MockTransport(handler)).run(JOB, "slice")


@pytest.mark.parametrize(
    ("result", "ok", "message"),
    [
        (SandboxResult(0, False, False, 1, 120, ""), True, "OpenSCAD a échoué (code 0)"),
        (SandboxResult(None, True, False, 120, 120, ""), False, "délai de 120 s dépassé"),
        (SandboxResult(137, False, True, 3, 120, ""), False, "mémoire insuffisante"),
        (SandboxResult(2, False, False, 1, 120, ""), False, "OpenSCAD a échoué (code 2)"),
    ],
)
def test_explications(result: SandboxResult, ok: bool, message: str) -> None:
    assert result.ok is ok
    assert message in result.explain("OpenSCAD")


def test_contexte_du_processus(monkeypatch: pytest.MonkeyPatch) -> None:
    set_context(None)
    try:
        context = get_context()
        assert context.sandbox is None  # pas de jeton : pas de runner
        assert get_context() is context
        set_context(None)
        monkeypatch.setenv("OPENPARTS_RUNNER_TOKEN", "jeton")
        get_settings.cache_clear()
        assert get_context().sandbox is not None
    finally:
        set_context(None)
