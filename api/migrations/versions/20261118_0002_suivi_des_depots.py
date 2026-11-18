"""Suivi des dépôts et mémoire des pièces.

- pièces : dernier contact réussi, échecs consécutifs, vérification demandée,
  retrait ;
- versions : état du tag dans le dépôt d'origine (présent, déplacé, supprimé) ;
- fichiers : nouveau type « source » (archive de la source d'une version).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-18 09:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS_BEFORE = ("stl", "3mf", "png", "report")
KINDS_AFTER = (*KINDS_BEFORE, "source")


def _kind_check(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{k}'" for k in kinds) + ")"


def upgrade() -> None:
    op.add_column("pieces", sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "pieces", sa.Column("unreachable_since", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "pieces",
        sa.Column("check_failures", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "pieces",
        sa.Column(
            "recheck_requested", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column("pieces", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("pieces", sa.Column("hidden_reason", sa.Text(), nullable=True))

    op.add_column(
        "versions",
        sa.Column(
            "upstream",
            sa.Enum(
                "present",
                "moved",
                "removed",
                name="upstream_state",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            server_default="present",
            nullable=False,
        ),
    )
    op.add_column(
        "versions", sa.Column("upstream_changed_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.drop_constraint(op.f("ck_artifacts_artifact_kind"), "artifacts", type_="check")
    op.create_check_constraint(
        op.f("ck_artifacts_artifact_kind"), "artifacts", _kind_check(KINDS_AFTER)
    )


def downgrade() -> None:
    op.execute("DELETE FROM artifacts WHERE kind = 'source'")
    op.drop_constraint(op.f("ck_artifacts_artifact_kind"), "artifacts", type_="check")
    op.create_check_constraint(
        op.f("ck_artifacts_artifact_kind"), "artifacts", _kind_check(KINDS_BEFORE)
    )
    op.drop_column("versions", "upstream_changed_at")
    op.drop_column("versions", "upstream")
    op.drop_column("pieces", "hidden_reason")
    op.drop_column("pieces", "hidden_at")
    op.drop_column("pieces", "recheck_requested")
    op.drop_column("pieces", "check_failures")
    op.drop_column("pieces", "unreachable_since")
    op.drop_column("pieces", "checked_at")
