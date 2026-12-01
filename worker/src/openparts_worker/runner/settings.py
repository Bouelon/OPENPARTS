"""Configuration du runner (aucun accès à la base ni au stockage : moindre privilège)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import AnyUrl, PositiveFloat, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class RunnerSettings(BaseSettings):
    """Paramètres du runner. Préfixe : ``OPENPARTS_``."""

    model_config = SettingsConfigDict(env_prefix="OPENPARTS_", extra="ignore", frozen=True)

    runner_token: SecretStr
    docker_url: AnyUrl = AnyUrl("http://socket-proxy:2375")
    docker_api_version: str = "v1.45"
    """Version minimale de l'API Docker : 1.45 apporte les montages de sous-dossier de volume."""
    builds_volume: str = "openparts-builds"
    openscad_image: str = "openparts/sandbox-openscad:local"
    slicer_image: str = "openparts/sandbox-slicer:local"
    embed_image: str = "openparts/sandbox-embed:local"
    sandbox_runtime: str | None = None
    """Runtime OCI des conteneurs de build, par exemple « runsc » (gVisor) en production."""

    build_timeout_s: PositiveInt = 120
    build_memory_mb: PositiveInt = 1024
    build_cpus: PositiveFloat = 1.0
    artifact_max_size_mb: PositiveInt = 100
    sandbox_pids_limit: PositiveInt = 256
    max_concurrent_runs: PositiveInt = 2
    log_tail_lines: PositiveInt = 400


@lru_cache(maxsize=1)
def get_runner_settings() -> RunnerSettings:
    """Configuration chargée une fois par processus."""
    return RunnerSettings()
