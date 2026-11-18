"""Comptes, sessions et revendications de pièces.

- comptes : une identité sur une forge, obtenue par connexion OAuth ;
- sessions : empreinte du jeton de session (le jeton lui-même n'est pas stocké) ;
- revendications : un compte gère une pièce (preuve par la forge ou par un tag) ;
- pièces : compte à l'origine d'un retrait (vide : retrait par l'administration).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-18 11:15:36.622238+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_user_id", sa.String(length=64), nullable=False),
        sa.Column("login", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("profile_url", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_accounts")),
        sa.UniqueConstraint(
            "provider", "provider_user_id", name=op.f("uq_accounts_provider_provider_user_id")
        ),
    )
    op.create_table(
        "sessions",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_sessions_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index(op.f("ix_sessions_account_id"), "sessions", ["account_id"], unique=False)
    op.create_table(
        "piece_claims",
        sa.Column("piece_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column(
            "method",
            sa.Enum(
                "forge",
                "tag",
                name="claim_method",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_piece_claims_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["piece_id"],
            ["pieces.id"],
            name=op.f("fk_piece_claims_piece_id_pieces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_piece_claims")),
        sa.UniqueConstraint("code", name=op.f("uq_piece_claims_code")),
        sa.UniqueConstraint(
            "piece_id", "account_id", name=op.f("uq_piece_claims_piece_id_account_id")
        ),
    )
    op.create_index(
        op.f("ix_piece_claims_account_id"), "piece_claims", ["account_id"], unique=False
    )
    op.create_index(op.f("ix_piece_claims_piece_id"), "piece_claims", ["piece_id"], unique=False)
    op.add_column("pieces", sa.Column("hidden_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_pieces_hidden_by_id_accounts"),
        "pieces",
        "accounts",
        ["hidden_by_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_pieces_hidden_by_id_accounts"), "pieces", type_="foreignkey")
    op.drop_column("pieces", "hidden_by_id")
    op.drop_index(op.f("ix_piece_claims_piece_id"), table_name="piece_claims")
    op.drop_index(op.f("ix_piece_claims_account_id"), table_name="piece_claims")
    op.drop_table("piece_claims")
    op.drop_index(op.f("ix_sessions_account_id"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("accounts")
