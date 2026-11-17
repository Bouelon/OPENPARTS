"""Configuration de la plateforme, lue uniquement depuis les variables d'environnement.

Aucune valeur secrète n'a de défaut : si une variable obligatoire manque,
le démarrage échoue avec la liste des variables absentes.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import (
    AnyUrl,
    Field,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    UrlConstraints,
    field_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PostgresAsyncUrl = Annotated[
    AnyUrl, UrlConstraints(allowed_schemes=["postgresql+asyncpg"], host_required=True)
]
ValkeyUrl = Annotated[AnyUrl, UrlConstraints(allowed_schemes=["redis", "rediss"])]
HttpUrl = Annotated[AnyUrl, UrlConstraints(allowed_schemes=["http", "https"])]


class Settings(BaseSettings):
    """Paramètres d'exécution. Préfixe des variables : ``OPENPARTS_``."""

    model_config = SettingsConfigDict(
        env_prefix="OPENPARTS_",
        extra="ignore",
        frozen=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Dépendances
    database_url: PostgresAsyncUrl
    valkey_url: ValkeyUrl
    meili_url: HttpUrl
    meili_master_key: SecretStr
    s3_endpoint_url: HttpUrl
    s3_region: str = "garage"
    s3_bucket: str = "openparts"
    s3_access_key_id: SecretStr
    s3_secret_access_key: SecretStr

    # Délai maximal d'une vérification de santé, en secondes
    health_timeout_s: PositiveFloat = 2.0

    # Limites de sécurité du build (voir docs/architecture.md)
    build_timeout_s: PositiveInt = 120
    build_memory_mb: PositiveInt = 1024
    build_cpus: PositiveFloat = 1.0
    repo_max_size_mb: PositiveInt = 50
    artifact_max_size_mb: PositiveInt = 100
    allowed_git_hosts: Annotated[tuple[str, ...], NoDecode] = Field(
        default=("github.com", "gitlab.com", "codeberg.org"),
    )

    @field_validator("allowed_git_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        """Les listes sont fournies sous la forme « a,b,c » dans l'environnement."""
        if isinstance(value, str):
            return tuple(h.strip().lower() for h in value.split(",") if h.strip())
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Renvoie la configuration, chargée une seule fois par processus."""
    return Settings()
