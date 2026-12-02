"""Clics « télécharger » et « ouvrir dans le trancheur », cumulés par fichier et par jour.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-02 09:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "click_counts",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                "download",
                "slicer",
                name="click_action",
                native_enum=False,
                length=16,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.CheckConstraint("count > 0", name=op.f("ck_click_counts_count_positive")),
        sa.ForeignKeyConstraint(
            ["artifact_id"],
            ["artifacts.id"],
            name=op.f("fk_click_counts_artifact_id_artifacts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("day", "artifact_id", "action", name=op.f("pk_click_counts")),
    )
    op.create_index(
        op.f("ix_click_counts_artifact_id"), "click_counts", ["artifact_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_click_counts_artifact_id"), table_name="click_counts")
    op.drop_table("click_counts")
