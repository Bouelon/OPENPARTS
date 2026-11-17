"""Client du stockage objet (API S3 : Garage en local, Cloudflare R2 en production)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

    from openparts.config import Settings


def create_s3_client(settings: Settings) -> S3Client:
    """Client S3 configuré pour un service compatible (adressage par chemin, signature v4)."""
    return boto3.client(
        "s3",
        endpoint_url=str(settings.s3_endpoint_url),
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=settings.health_timeout_s,
            read_timeout=10,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )
