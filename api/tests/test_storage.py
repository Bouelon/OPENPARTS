"""Encapsulation du stockage S3."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from openparts.storage import ObjectStorage, create_s3_client
from tests.helpers import make_settings


class RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def upload_file(self, *args: Any, **kwargs: Any) -> None:
        self.calls.append(("upload_file", args, kwargs))

    def download_file(self, *args: Any, **kwargs: Any) -> None:
        self.calls.append(("download_file", args, kwargs))

    def close(self) -> None:
        self.calls.append(("close", (), {}))


def test_envoi_et_reception(tmp_path: Path) -> None:
    client = RecordingClient()
    storage = ObjectStorage(client, "openparts")  # type: ignore[arg-type]
    storage.upload_file("a/b.stl", tmp_path / "b.stl", "model/stl")
    storage.download_file("a/b.stl", tmp_path / "c.stl")
    storage.close()
    assert client.calls == [
        (
            "upload_file",
            (str(tmp_path / "b.stl"), "openparts", "a/b.stl"),
            {"ExtraArgs": {"ContentType": "model/stl"}},
        ),
        ("download_file", ("openparts", "a/b.stl", str(tmp_path / "c.stl")), {}),
        ("close", (), {}),
    ]


def test_url_signee_sur_l_adresse_publique() -> None:
    settings = make_settings(
        s3_endpoint_url="http://garage:3900", s3_public_endpoint_url="https://fichiers.example.org"
    )
    storage = ObjectStorage.from_settings(settings)
    url = storage.presigned_url("pieces/x/piece.stl", "cale de porte-v1.0.0.stl", 300)
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == (
        "https://fichiers.example.org/openparts/pieces/x/piece.stl"
    )
    query = parse_qs(parts.query)
    assert query["X-Amz-Expires"] == ["300"]
    assert query["response-content-disposition"] == [
        "attachment; filename*=UTF-8''cale%20de%20porte-v1.0.0.stl"
    ]
    storage.close()


def test_sans_adresse_publique_on_signe_sur_l_adresse_interne() -> None:
    client = create_s3_client(make_settings(s3_endpoint_url="http://garage:3900"), public=True)
    assert client.meta.endpoint_url.rstrip("/") == "http://garage:3900"
