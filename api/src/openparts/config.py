"""Configuration de la plateforme, lue uniquement depuis les variables d'environnement.

Aucune valeur secrète n'a de défaut : si une variable obligatoire manque,
le démarrage échoue avec la liste des variables absentes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AnyUrl,
    Field,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    UrlConstraints,
    field_validator,
    model_validator,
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
    s3_public_endpoint_url: HttpUrl | None = None
    """Adresse du stockage vue par les navigateurs, pour signer les URL de téléchargement."""
    download_url_ttl_s: PositiveInt = 900
    public_api_url: HttpUrl | None = None
    """Adresse publique de l'API (par exemple https://openparts.example/api), pour des liens
    de fichiers absolus quel que soit le client (navigateur ou rendu serveur du site)."""

    # Service d'exécution des builds (bac à sable), utilisé par le worker
    runner_url: HttpUrl = AnyUrl("http://runner:8080")
    runner_token: SecretStr | None = None
    builds_dir: Path = Path("/builds")

    # Délai maximal d'une vérification de santé, en secondes
    health_timeout_s: PositiveFloat = 2.0

    # Limites de sécurité du build (voir docs/architecture.md)
    build_timeout_s: PositiveInt = 120
    build_memory_mb: PositiveInt = 1024
    build_cpus: PositiveFloat = 1.0
    repo_max_size_mb: PositiveInt = 50
    artifact_max_size_mb: PositiveInt = 100
    allowed_git_hosts: Annotated[tuple[str, ...], NoDecode] = Field(default=("*",))
    """Forges acceptées ; « * » : toute forge publique en https (GitHub, GitLab, Forgejo…)."""
    blocked_git_hosts: Annotated[tuple[str, ...], NoDecode] = ()
    """Forges refusées, sous-domaines compris (par exemple une instance abusive)."""
    insecure_git_hosts: Annotated[tuple[str, ...], NoDecode] = ()
    """Hôtes de développement autorisés en HTTP et sur le réseau interne (jamais en production)."""
    git_timeout_s: PositiveInt = 60
    max_tags_per_index: PositiveInt = 20

    # Suivi des dépôts (voir docs/architecture.md, « Mémoire des pièces »)
    recheck_interval_h: PositiveInt = 6
    """Délai entre deux vérifications des tags d'une pièce, sans webhook."""
    recheck_batch: PositiveInt = 50
    """Nombre maximal de vérifications mises en file à chaque passage du planificateur."""
    scheduler_tick_s: PositiveInt = 300
    """Intervalle entre deux passages du planificateur."""
    hook_cooldown_s: PositiveInt = 60
    """Délai minimal entre deux indexations déclenchées par webhook."""
    source_missing_after: PositiveInt = 3
    """Nombre d'échecs de suite avant d'afficher le dépôt d'origine comme introuvable."""

    @field_validator("allowed_git_hosts", "blocked_git_hosts", "insecure_git_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        """Les listes sont fournies sous la forme « a,b,c » dans l'environnement."""
        if isinstance(value, str):
            return tuple(h.strip().lower() for h in value.split(",") if h.strip())
        return value

    @model_validator(mode="after")
    def _no_insecure_hosts_in_production(self) -> Self:
        if self.environment == "production" and self.insecure_git_hosts:
            raise ValueError("insecure_git_hosts est interdit en production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Renvoie la configuration, chargée une seule fois par processus."""
    return Settings()
