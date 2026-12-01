"""Similarité : vecteur de la vignette de chaque version.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01 09:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("versions", sa.Column("embedding", postgresql.ARRAY(sa.REAL()), nullable=True))
    op.add_column("versions", sa.Column("embedding_model", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("versions", "embedding_model")
    op.drop_column("versions", "embedding")
