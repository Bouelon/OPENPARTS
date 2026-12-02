"""Textes recherchés, comptés par jour (sans adresse), avec le nombre de résultats.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-02 10:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "search_counts",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("query", sa.String(length=100), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("results", sa.Integer(), nullable=False),
        sa.CheckConstraint("count > 0", name=op.f("ck_search_counts_count_positive")),
        sa.CheckConstraint("results >= 0", name=op.f("ck_search_counts_results_positive")),
        sa.PrimaryKeyConstraint("day", "query", name=op.f("pk_search_counts")),
    )


def downgrade() -> None:
    op.drop_table("search_counts")
