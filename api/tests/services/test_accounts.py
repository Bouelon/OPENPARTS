"""Comptes, sessions et gestion des pièces."""

from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.auth.forges import Identity
from openparts.auth.tokens import token_hash
from openparts.db.models import Account, ClaimMethod, Piece, UserSession
from openparts.services.accounts import (
    NotManagerError,
    OwnershipError,
    account_for_token,
    close_session,
    confirm_by_forge,
    hide_by_manager,
    managers,
    manages,
    open_session,
    show_by_manager,
    start_tag_claim,
    upsert_account,
    verify_tag,
    verify_tag_claims,
)

pytestmark = pytest.mark.db

NOW = dt.datetime(2026, 11, 18, 12, 0, tzinfo=dt.UTC)


def identity(user_id: str = "42", login: str = "camille") -> Identity:
    return Identity(
        user_id=user_id,
        login=login,
        name="Camille",
        avatar_url=None,
        profile_url=f"https://github.com/{login}",
    )


async def account(session: AsyncSession, user_id: str = "42", login: str = "camille") -> Account:
    record = await upsert_account(session, "github", identity(user_id, login), NOW)
    await session.commit()
    return record


async def piece(session: AsyncSession, repo: str = "cale") -> Piece:
    record = Piece(
        repo_url=f"https://github.com/atelier/{repo}",
        host="github.com",
        owner="atelier",
        repo=repo,
        name="Cale",
    )
    session.add(record)
    await session.commit()
    return record


async def test_compte_cree_puis_mis_a_jour(session: AsyncSession) -> None:
    first = await account(session)
    again = await upsert_account(session, "github", identity(login="camille-m"), NOW)
    assert again.id == first.id
    assert again.login == "camille-m"
    # Même identifiant chez une autre forge : un autre compte.
    other = await upsert_account(session, "codeberg", identity(), NOW)
    assert other.id != first.id


async def test_sessions(session: AsyncSession) -> None:
    user = await account(session)
    token = await open_session(session, user, ttl_days=30, now=NOW)
    await session.commit()
    stored = await session.scalar(select(UserSession))
    assert stored is not None
    assert stored.token_hash == token_hash(token)  # jeton non stocké en clair
    assert token not in stored.token_hash

    assert await account_for_token(session, token, NOW) == user
    assert await account_for_token(session, token, NOW + dt.timedelta(days=31)) is None
    assert await account_for_token(session, "faux", NOW) is None
    assert await account_for_token(session, None, NOW) is None
    assert await account_for_token(session, "x" * 500, NOW) is None

    await close_session(session, token)
    assert await account_for_token(session, token, NOW) is None


async def test_gestion_prouvee_par_la_forge(session: AsyncSession) -> None:
    user, cale = await account(session), await piece(session)
    assert not await manages(session, cale, user)
    claim = await confirm_by_forge(session, cale, user, NOW)
    await session.commit()
    assert claim.method is ClaimMethod.FORGE
    assert await manages(session, cale, user)
    assert [a.id for a in (await managers(session, [cale.id]))[cale.id]] == [user.id]
    assert not await manages(session, cale, None)


async def test_gestion_prouvee_par_un_tag(session: AsyncSession) -> None:
    user, cale = await account(session), await piece(session)
    claim = await start_tag_claim(session, cale, user, ttl_h=24, now=NOW)
    await session.commit()
    assert claim.code is not None
    code = claim.code
    # Même code tant qu'il est valable.
    again = await start_tag_claim(session, cale, user, ttl_h=24, now=NOW + dt.timedelta(hours=1))
    assert again.code == code
    assert not await manages(session, cale, user)

    # Un autre tag, ou le tag d'une autre pièce, ne prouve rien.
    assert await verify_tag_claims(session, cale, ["v1.0.0", verify_tag("autre")], NOW) == []
    confirmed = await verify_tag_claims(session, cale, ["v1.0.0", verify_tag(code)], NOW)
    assert [c.id for c in confirmed] == [claim.id]
    assert await manages(session, cale, user)
    # Une fois vérifiée, la revendication ne change plus.
    assert (await start_tag_claim(session, cale, user, ttl_h=24, now=NOW)).verified_at == NOW


async def test_code_expire(session: AsyncSession) -> None:
    user, cale = await account(session), await piece(session)
    claim = await start_tag_claim(session, cale, user, ttl_h=24, now=NOW)
    code = claim.code
    assert code is not None
    later = NOW + dt.timedelta(hours=25)
    assert await verify_tag_claims(session, cale, [verify_tag(code)], later) == []
    renewed = await start_tag_claim(session, cale, user, ttl_h=24, now=later)
    assert renewed.code != code


async def test_retrait_et_republication_par_un_gestionnaire(session: AsyncSession) -> None:
    user, cale = await account(session), await piece(session)
    stranger = await account(session, "7", "inconnu")
    await confirm_by_forge(session, cale, user, NOW)
    await session.commit()

    with pytest.raises(NotManagerError):
        await hide_by_manager(session, cale, stranger, "raison", NOW)
    with pytest.raises(OwnershipError, match="raison"):
        await hide_by_manager(session, cale, user, "  ", NOW)
    await hide_by_manager(session, cale, user, "je ne la maintiens plus", NOW)
    assert cale.hidden_at == NOW
    assert cale.hidden_by_id == user.id
    with pytest.raises(OwnershipError, match="déjà retirée"):
        await hide_by_manager(session, cale, user, "encore", NOW)

    with pytest.raises(NotManagerError):
        await show_by_manager(session, cale, stranger)
    await show_by_manager(session, cale, user)
    shown = await session.get_one(Piece, cale.id)
    assert shown.hidden_at is None
    assert shown.hidden_by_id is None


async def test_retrait_par_l_administration_non_annulable(session: AsyncSession) -> None:
    user, cale = await account(session), await piece(session)
    await confirm_by_forge(session, cale, user, NOW)
    cale.hidden_at = NOW
    cale.hidden_reason = "demande légale"
    await session.commit()
    with pytest.raises(OwnershipError, match="administration"):
        await show_by_manager(session, cale, user)
