"""Configuration de la plateforme, lue uniquement depuis les variables d'environnement.

Aucune valeur secrète n'a de défaut : si une variable obligatoire manque,
le démarrage échoue avec la liste des variables absentes.
"""

from __future__ import annotations

import ipaddress
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AnyUrl,
    BaseModel,
    ConfigDict,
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


ForgeKind = Literal["github", "gitlab", "forgejo"]
_PROVIDER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
_API_PATHS: dict[str, str] = {"gitlab": "/api/v4", "forgejo": "/api/v1"}


class OAuthProvider(BaseModel):
    """Forge où l'on se connecte (OAuth2), et dont on peut prouver gérer les dépôts.

    ``kind`` « forgejo » couvre aussi Gitea (même API). Exemple :
    ``{"id": "codeberg", "kind": "forgejo", "host": "codeberg.org", "client_id": "…",
    "client_secret": "…"}``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(description="Identifiant court dans les adresses, par exemple « github ».")
    kind: ForgeKind
    host: str = Field(description="Hôte des dépôts de cette forge, par exemple github.com.")
    name: str = ""
    """Nom affiché ; l'hôte par défaut."""
    url: HttpUrl | None = None
    """Adresse web de la forge ; ``https://<hôte>`` par défaut."""
    api_url: HttpUrl | None = None
    """Adresse de l'API ; déduite de ``kind`` par défaut."""
    client_id: str = Field(min_length=1)
    client_secret: SecretStr

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        if not _PROVIDER_ID_RE.match(value):
            raise ValueError("identifiant de fournisseur : minuscules, chiffres et tirets")
        return value

    @field_validator("host")
    @classmethod
    def _lower_host(cls, value: str) -> str:
        return value.strip().lower().rstrip(".")

    @property
    def label(self) -> str:
        """Nom affiché."""
        return self.name or self.host

    @property
    def web_url(self) -> str:
        """Adresse web, sans « / » final."""
        return (str(self.url) if self.url else f"https://{self.host}").rstrip("/")

    @property
    def api_base(self) -> str:
        """Adresse de l'API, sans « / » final."""
        if self.api_url is not None:
            return str(self.api_url).rstrip("/")
        if self.kind == "github":
            return (
                "https://api.github.com"
                if self.host == "github.com"
                else (f"{self.web_url}/api/v3")
            )
        return self.web_url + _API_PATHS[self.kind]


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

    # Comptes (voir docs/architecture.md, « Comptes et propriété des pièces »)
    secret_key: SecretStr | None = None
    """Clé de signature des échanges OAuth ; sans elle, la connexion est désactivée."""
    oauth_providers: tuple[OAuthProvider, ...] = ()
    """Forges où l'on se connecte, en JSON (liste d'objets :class:`OAuthProvider`)."""
    session_ttl_days: PositiveInt = 30
    claim_ttl_h: PositiveInt = 168
    """Durée de validité d'une vérification par tag."""
    oauth_timeout_s: PositiveFloat = 10.0

    # Limite de débit par adresse IP (voir docs/architecture.md, « Limite de débit »)
    rate_limit_enabled: bool = True
    rate_limit_read_per_min: PositiveInt = 300
    """Lectures : catalogue, recherche, fiches, téléchargements."""
    rate_limit_write_per_hour: PositiveInt = 30
    """Ajouts de pièces et actions qui modifient."""
    rate_limit_auth_per_min: PositiveInt = 20
    """Départs et retours de connexion OAuth."""
    rate_limit_hook_per_min: PositiveInt = 120
    """Webhooks des forges."""
    rate_limit_variant_per_hour: PositiveInt = 60
    """Demandes de variantes (personnalisateur)."""

    # Personnalisateur : variantes construites à la demande
    variant_queue_limit: PositiveInt = 20
    """Variantes en construction en même temps, sur toute la plateforme."""
    trusted_proxies: Annotated[tuple[str, ...], NoDecode] = (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
    """Proxys dont l'en-tête X-Forwarded-For est cru (Caddy, rendu serveur du site)."""

    @field_validator("secret_key", mode="before")
    @classmethod
    def _empty_secret_is_none(cls, value: object) -> object:
        """Variable vide (Docker Compose) : connexion désactivée."""
        return None if value == "" else value

    @field_validator("oauth_providers", mode="before")
    @classmethod
    def _empty_providers(cls, value: object) -> object:
        return () if value is None or value == "" else value

    @property
    def auth_enabled(self) -> bool:
        """Vrai si la connexion est possible (clé et au moins un fournisseur)."""
        return self.secret_key is not None and bool(self.oauth_providers)

    def provider(self, provider_id: str) -> OAuthProvider | None:
        """Fournisseur configuré par son identifiant."""
        return next((p for p in self.oauth_providers if p.id == provider_id), None)

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def _split_networks(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(v.strip() for v in value.split(",") if v.strip())
        return value

    @field_validator("trusted_proxies")
    @classmethod
    def _check_networks(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for network in value:
            try:
                ipaddress.ip_network(network, strict=False)
            except ValueError as exc:
                raise ValueError(f"trusted_proxies : réseau invalide « {network} »") from exc
        return value

    @field_validator("allowed_git_hosts", "blocked_git_hosts", "insecure_git_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        """Les listes sont fournies sous la forme « a,b,c » dans l'environnement."""
        if isinstance(value, str):
            return tuple(h.strip().lower() for h in value.split(",") if h.strip())
        return value

    @model_validator(mode="after")
    def _unique_providers(self) -> Self:
        ids = [p.id for p in self.oauth_providers]
        if len(set(ids)) != len(ids):
            raise ValueError("oauth_providers : identifiants en double")
        if self.secret_key is not None and len(self.secret_key.get_secret_value()) < 32:
            raise ValueError("secret_key : 32 caractères au moins")
        return self

    @model_validator(mode="after")
    def _no_insecure_hosts_in_production(self) -> Self:
        if self.environment == "production" and self.insecure_git_hosts:
            raise ValueError("insecure_git_hosts est interdit en production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Renvoie la configuration, chargée une seule fois par processus."""
    return Settings()
