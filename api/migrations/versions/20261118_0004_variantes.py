"""Variantes : paramètres d'un job de build ou de validation.

Un job sans paramètres construit la version avec ses valeurs par défaut ; un
job avec paramètres construit une variante, rangée sous l'empreinte de ses
valeurs.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-18 17:28:45.788720+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "build_jobs",
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("build_jobs", sa.Column("parameters_hash", sa.String(length=64), nullable=True))
    op.create_index(
        "ix_build_jobs_variant", "build_jobs", ["version_id", "parameters_hash"], unique=False
    )
    op.create_check_constraint(
        op.f("ck_build_jobs_variant_parameters"),
        "build_jobs",
        "(parameters IS NULL) = (parameters_hash IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_build_jobs_variant_parameters"), "build_jobs", type_="check")
    op.drop_index("ix_build_jobs_variant", table_name="build_jobs")
    op.drop_column("build_jobs", "parameters_hash")
    op.drop_column("build_jobs", "parameters")
