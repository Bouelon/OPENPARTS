"""Stockage objet (API S3 : Garage en local, Cloudflare R2 en production)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol
from urllib.parse import quote

import boto3
from botocore.config import Config

if TYPE_CHECKING:
    from pathlib import Path

    from mypy_boto3_s3 import S3Client

    from openparts.config import Settings


def create_s3_client(settings: Settings, *, public: bool = False) -> S3Client:
    """Client S3 pour un service compatible (adressage par chemin, signature v4).

    ``public=True`` vise l'adresse vue par les navigateurs : ce client ne sert
    qu'à signer des URL, il n'émet aucune requête.
    """
    endpoint = settings.s3_endpoint_url
    if public and settings.s3_public_endpoint_url is not None:
        endpoint = settings.s3_public_endpoint_url
    return boto3.client(
        "s3",
        endpoint_url=str(endpoint),
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=settings.health_timeout_s,
            read_timeout=30,
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


class Storage(Protocol):
    """Opérations de stockage utilisées par la plateforme (substituable en test)."""

    def upload_file(self, key: str, path: Path, content_type: str) -> None:
        """Envoie un fichier local."""

    def download_file(self, key: str, path: Path) -> None:
        """Récupère un objet dans un fichier local."""

    def presigned_url(self, key: str, filename: str, ttl_s: int, *, inline: bool = False) -> str:
        """URL de téléchargement signée, valable ``ttl_s`` secondes."""


class ObjectStorage:
    """Implémentation S3 de :class:`Storage`."""

    def __init__(self, client: S3Client, bucket: str, signer: S3Client | None = None) -> None:
        self.client = client
        self.bucket = bucket
        self.signer = signer or client

    @classmethod
    def from_settings(cls, settings: Settings) -> ObjectStorage:
        """Stockage configuré, avec un signataire sur l'adresse publique."""
        return cls(
            create_s3_client(settings),
            settings.s3_bucket,
            create_s3_client(settings, public=True),
        )

    def upload_file(self, key: str, path: Path, content_type: str) -> None:
        """Envoie un fichier local."""
        self.client.upload_file(
            str(path), self.bucket, key, ExtraArgs={"ContentType": content_type}
        )

    def download_file(self, key: str, path: Path) -> None:
        """Récupère un objet dans un fichier local."""
        self.client.download_file(self.bucket, key, str(path))

    def presigned_url(self, key: str, filename: str, ttl_s: int, *, inline: bool = False) -> str:
        """URL signée : téléchargement sous le nom donné, ou affichage (``inline``)."""
        mode = "inline" if inline else "attachment"
        disposition = f"{mode}; filename*=UTF-8''{quote(filename)}"
        return self.signer.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": disposition,
            },
            ExpiresIn=ttl_s,
        )

    def close(self) -> None:
        """Ferme les connexions."""
        self.client.close()
        if self.signer is not self.client:
            self.signer.close()
