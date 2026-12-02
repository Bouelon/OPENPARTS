"""Image fournie par l'auteur : nouveau type de fichier « image ».

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-02 10:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS_BEFORE = ("stl", "3mf", "png", "report", "source")
KINDS_AFTER = (*KINDS_BEFORE, "image")


def _kind_check(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{k}'" for k in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_artifacts_artifact_kind"), "artifacts", type_="check")
    op.create_check_constraint(
        op.f("ck_artifacts_artifact_kind"), "artifacts", _kind_check(KINDS_AFTER)
    )


def downgrade() -> None:
    op.execute("DELETE FROM artifacts WHERE kind = 'image'")
    op.drop_constraint(op.f("ck_artifacts_artifact_kind"), "artifacts", type_="check")
    op.create_check_constraint(
        op.f("ck_artifacts_artifact_kind"), "artifacts", _kind_check(KINDS_BEFORE)
    )
