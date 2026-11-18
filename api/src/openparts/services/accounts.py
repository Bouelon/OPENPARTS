"""Comptes, sessions, et pièces gérées par un compte.

Un compte est une identité sur une forge (connexion OAuth). Il **gère** une
pièce quand il a prouvé administrer son dépôt :

- **par la forge** : après connexion sur la forge qui héberge le dépôt, son API
  confirme les droits d'administration (GitHub, GitLab, Forgejo, Gitea) ;
- **par un tag** : le compte pousse le tag ``openparts-verify-<code>`` dans le
  dépôt ; la prochaine lecture du dépôt (bouton « Vérifier », webhook ou
  vérification périodique) le constate. Cette preuve marche sur toutes les
  forges, même sans connexion possible chez elles.

Plusieurs comptes peuvent gérer la même pièce.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from sqlalchemy import delete, select

from openparts.auth.tokens import new_code, new_token, token_hash
from openparts.db.models import Account, ClaimMethod, Piece, PieceClaim, UserSession

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.auth.forges import Identity

#: Préfixe des tags de vérification.
VERIFY_TAG_PREFIX = "openparts-verify-"


class OwnershipError(Exception):
    """Action impossible dans l'état actuel ; le message est destiné à l'utilisateur."""


class NotManagerError(OwnershipError):
    """Action réservée aux comptes qui gèrent la pièce."""


def verify_tag(code: str) -> str:
    """Nom du tag à pousser pour un code donné."""
    return f"{VERIFY_TAG_PREFIX}{code}"


async def upsert_account(
    session: AsyncSession, provider_id: str, identity: Identity, now: dt.datetime
) -> Account:
    """Crée le compte à la première connexion, ou met son profil à jour."""
    account = await session.scalar(
        select(Account).where(
            Account.provider == provider_id, Account.provider_user_id == identity.user_id
        )
    )
    if account is None:
        account = Account(provider=provider_id, provider_user_id=identity.user_id, login="")
        session.add(account)
    account.login = identity.login
    account.name = identity.name
    account.avatar_url = identity.avatar_url
    account.profile_url = identity.profile_url
    account.last_login_at = now
    await session.flush()
    return account


async def open_session(
    session: AsyncSession, account: Account, *, ttl_days: int, now: dt.datetime
) -> str:
    """Nouvelle session ; renvoie le jeton à placer dans le cookie (non stocké)."""
    token = new_token()
    session.add(
        UserSession(
            account_id=account.id,
            token_hash=token_hash(token),
            created_at=now,
            expires_at=now + dt.timedelta(days=ttl_days),
        )
    )
    await session.flush()
    return token


async def account_for_token(
    session: AsyncSession, token: str | None, now: dt.datetime
) -> Account | None:
    """Compte de la session, si le jeton est valide et non expiré."""
    if not token or len(token) > 128:
        return None
    return await session.scalar(
        select(Account)
        .join(UserSession, UserSession.account_id == Account.id)
        .where(UserSession.token_hash == token_hash(token), UserSession.expires_at > now)
    )


async def close_session(session: AsyncSession, token: str | None) -> None:
    """Supprime la session (déconnexion), ainsi que les sessions expirées."""
    now = dt.datetime.now(dt.UTC)
    condition = UserSession.expires_at <= now
    if token:
        condition = condition | (UserSession.token_hash == token_hash(token))
    await session.execute(delete(UserSession).where(condition))
    await session.commit()


# --------------------------------------------------------------------------- gestion


async def claim_of(session: AsyncSession, piece: Piece, account: Account) -> PieceClaim | None:
    """Revendication de la pièce par ce compte, vérifiée ou non."""
    return await session.scalar(
        select(PieceClaim).where(
            PieceClaim.piece_id == piece.id, PieceClaim.account_id == account.id
        )
    )


async def manages(session: AsyncSession, piece: Piece, account: Account | None) -> bool:
    """Vrai si le compte gère la pièce."""
    if account is None:
        return False
    claim = await claim_of(session, piece, account)
    return claim is not None and claim.verified_at is not None


async def managers(
    session: AsyncSession, piece_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[Account]]:
    """Comptes qui gèrent chaque pièce, par ancienneté."""
    grouped: dict[uuid.UUID, list[Account]] = {pid: [] for pid in piece_ids}
    if not piece_ids:
        return grouped
    rows = await session.execute(
        select(PieceClaim.piece_id, Account)
        .join(Account, Account.id == PieceClaim.account_id)
        .where(PieceClaim.piece_id.in_(piece_ids), PieceClaim.verified_at.is_not(None))
        .order_by(PieceClaim.verified_at, Account.id)
    )
    for piece_id, account in rows.all():
        grouped[piece_id].append(account)
    return grouped


async def confirm_by_forge(
    session: AsyncSession, piece: Piece, account: Account, now: dt.datetime
) -> PieceClaim:
    """La forge a confirmé que le compte administre le dépôt."""
    claim = await claim_of(session, piece, account)
    if claim is None:
        claim = PieceClaim(piece_id=piece.id, account_id=account.id, method=ClaimMethod.FORGE)
        session.add(claim)
    if claim.verified_at is None:
        claim.method = ClaimMethod.FORGE
        claim.code = None
        claim.expires_at = None
        claim.verified_at = now
    await session.flush()
    return claim


async def start_tag_claim(
    session: AsyncSession, piece: Piece, account: Account, *, ttl_h: int, now: dt.datetime
) -> PieceClaim:
    """Revendication par tag : code à pousser comme tag ; le même tant qu'il est valable."""
    claim = await claim_of(session, piece, account)
    if claim is not None and claim.verified_at is not None:
        return claim
    if claim is None:
        claim = PieceClaim(piece_id=piece.id, account_id=account.id, method=ClaimMethod.TAG)
        session.add(claim)
    if claim.code is None or claim.expires_at is None or claim.expires_at <= now:
        claim.method = ClaimMethod.TAG
        claim.code = new_code()
        claim.expires_at = now + dt.timedelta(hours=ttl_h)
    await session.flush()
    return claim


async def verify_tag_claims(
    session: AsyncSession, piece: Piece, tag_names: Iterable[str], now: dt.datetime
) -> list[PieceClaim]:
    """Confirme les revendications dont le tag est présent dans le dépôt (lecture des tags)."""
    codes = {
        name.removeprefix(VERIFY_TAG_PREFIX)
        for name in tag_names
        if name.startswith(VERIFY_TAG_PREFIX)
    }
    if not codes:
        return []
    claims = list(
        await session.scalars(
            select(PieceClaim).where(
                PieceClaim.piece_id == piece.id,
                PieceClaim.verified_at.is_(None),
                PieceClaim.code.in_(codes),
                PieceClaim.expires_at > now,
            )
        )
    )
    for claim in claims:
        claim.verified_at = now
        claim.expires_at = None
    await session.flush()
    return claims


async def hide_by_manager(
    session: AsyncSession, piece: Piece, account: Account, reason: str, now: dt.datetime
) -> None:
    """Retrait demandé par un compte qui gère la pièce."""
    if not await manages(session, piece, account):
        raise NotManagerError("seuls les comptes qui gèrent cette pièce peuvent la retirer")
    if piece.hidden_at is not None:
        raise OwnershipError("la pièce est déjà retirée du catalogue")
    text = reason.strip()
    if not text:
        raise OwnershipError("indiquez la raison du retrait")
    piece.hidden_at = now
    piece.hidden_reason = text[:1000]
    piece.hidden_by_id = account.id
    piece.recheck_requested = False
    await session.commit()


async def show_by_manager(session: AsyncSession, piece: Piece, account: Account) -> None:
    """Republication par un compte qui gère la pièce, si le retrait venait d'un tel compte.

    Un retrait par l'administration (demande légale) ne peut être annulé que par elle.
    """
    if not await manages(session, piece, account):
        raise NotManagerError("seuls les comptes qui gèrent cette pièce peuvent la republier")
    if piece.hidden_at is None:
        raise OwnershipError("la pièce n'est pas retirée")
    if piece.hidden_by_id is None:
        raise OwnershipError(
            "cette pièce a été retirée par l'administration : contactez-la pour la republier"
        )
    piece.hidden_at = None
    piece.hidden_reason = None
    piece.hidden_by_id = None
    await session.commit()
