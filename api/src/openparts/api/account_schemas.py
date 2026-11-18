"""Modèles des réponses liées aux comptes et à la gestion des pièces."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from openparts.db.models import ClaimMethod

if TYPE_CHECKING:
    from openparts.config import Settings
    from openparts.db.models import Account


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ProviderOut(_Out):
    """Forge où l'on peut se connecter."""

    id: str = Field(examples=["github"])
    name: str = Field(examples=["GitHub"])
    host: str = Field(description="Hôte des dépôts de cette forge.", examples=["github.com"])


class AuthConfigOut(_Out):
    """Connexion disponible, et forges proposées."""

    enabled: bool
    providers: list[ProviderOut]


class AccountOut(_Out):
    """Compte, tel qu'il est affiché publiquement."""

    login: str
    name: str | None
    avatar_url: str | None
    profile_url: str | None
    provider: str = Field(description="Nom de la forge du compte.", examples=["Codeberg"])


class MeOut(_Out):
    """Compte connecté (null si personne n'est connecté)."""

    account: AccountOut | None


class ClaimOut(_Out):
    """Revendication de la pièce par le compte connecté."""

    method: ClaimMethod
    verified: bool
    tag: str | None = Field(
        description="Tag à pousser dans le dépôt (méthode « tag », en attente).",
        examples=["openparts-verify-k3m9q2x7wp4d"],
    )
    expires_at: dt.datetime | None


class ManageOut(_Out):
    """Ce que le compte connecté peut faire sur la pièce."""

    piece_id: uuid.UUID
    manages: bool = Field(description="Vrai si le compte gère la pièce.")
    claim: ClaimOut | None
    providers: list[ProviderOut] = Field(
        description="Forges où se connecter pour prouver la gestion par l'API (même hôte)."
    )
    hidden: bool
    hidden_by_manager: bool = Field(
        description="Retrait demandé par un compte qui gère la pièce (annulable par lui)."
    )


class HideIn(BaseModel):
    """Demande de retrait."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=1000, description="Raison, conservée.")


class CheckOut(_Out):
    """Relecture du dépôt demandée."""

    status: Literal["queued", "scheduled", "pending", "deferred"]
    job_id: uuid.UUID


class PieceRef(_Out):
    """Lien vers une autre pièce du catalogue."""

    id: uuid.UUID
    slug: str
    name: str | None


def account_out(account: Account, settings: Settings) -> AccountOut:
    """Compte, tel qu'il est affiché."""
    provider = settings.provider(account.provider)
    return AccountOut(
        login=account.login,
        name=account.name,
        avatar_url=account.avatar_url,
        profile_url=account.profile_url,
        provider=provider.label if provider is not None else account.provider,
    )
