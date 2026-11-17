"""Schéma initial : pièces, versions, jobs de build, fichiers produits.

Revision ID: 0001
Revises:
Create Date: 2026-11-17 20:00:14.291286+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pieces",
        sa.Column("repo_url", sa.String(length=500), nullable=False),
        sa.Column("host", sa.String(length=253), nullable=False),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("repo", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("license", sa.String(length=200), nullable=True),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.String(length=32)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("forked_from_url", sa.String(length=500), nullable=True),
        sa.Column("forked_from_id", sa.Uuid(), nullable=True),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["forked_from_id"],
            ["pieces.id"],
            name=op.f("fk_pieces_forked_from_id_pieces"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pieces")),
        sa.UniqueConstraint("host", "owner", "repo", name=op.f("uq_pieces_host_owner_repo")),
        sa.UniqueConstraint("repo_url", name=op.f("uq_pieces_repo_url")),
    )
    op.create_index(op.f("ix_pieces_forked_from_id"), "pieces", ["forked_from_id"], unique=False)
    op.create_index("ix_pieces_tags", "pieces", ["tags"], unique=False, postgresql_using="gin")
    op.create_table(
        "versions",
        sa.Column("piece_id", sa.Uuid(), nullable=False),
        sa.Column("tag", sa.String(length=255), nullable=False),
        sa.Column("semver", sa.String(length=100), nullable=False),
        sa.Column("commit_sha", sa.String(length=64), nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "char_length(commit_sha) IN (40, 64)", name=op.f("ck_versions_commit_sha_length")
        ),
        sa.ForeignKeyConstraint(
            ["piece_id"],
            ["pieces.id"],
            name=op.f("fk_versions_piece_id_pieces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_versions")),
        sa.UniqueConstraint("piece_id", "semver", name=op.f("uq_versions_piece_id_semver")),
        sa.UniqueConstraint("piece_id", "tag", name=op.f("uq_versions_piece_id_tag")),
    )
    op.create_table(
        "build_jobs",
        sa.Column(
            "kind",
            sa.Enum(
                "index",
                "build",
                "validate",
                name="job_kind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "running",
                "succeeded",
                "failed",
                name="job_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("piece_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("log", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("message_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "kind = 'index' OR version_id IS NOT NULL",
            name=op.f("ck_build_jobs_version_required_for_build"),
        ),
        sa.ForeignKeyConstraint(
            ["piece_id"],
            ["pieces.id"],
            name=op.f("fk_build_jobs_piece_id_pieces"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["versions.id"],
            name=op.f("fk_build_jobs_version_id_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_build_jobs")),
    )
    op.create_index(
        "ix_build_jobs_active",
        "build_jobs",
        ["status"],
        unique=False,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_index(
        "ix_build_jobs_piece_created", "build_jobs", ["piece_id", "created_at"], unique=False
    )
    op.create_index(op.f("ix_build_jobs_version_id"), "build_jobs", ["version_id"], unique=False)
    op.create_table(
        "artifacts",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("build_job_id", sa.Uuid(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "stl",
                "3mf",
                "png",
                "report",
                name="artifact_kind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("parameters_hash", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "char_length(parameters_hash) = 64", name=op.f("ck_artifacts_parameters_hash_length")
        ),
        sa.CheckConstraint("char_length(sha256) = 64", name=op.f("ck_artifacts_sha256_length")),
        sa.CheckConstraint("size_bytes >= 0", name=op.f("ck_artifacts_size_positive")),
        sa.ForeignKeyConstraint(
            ["build_job_id"],
            ["build_jobs.id"],
            name=op.f("fk_artifacts_build_job_id_build_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["versions.id"],
            name=op.f("fk_artifacts_version_id_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artifacts")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_artifacts_storage_key")),
        sa.UniqueConstraint(
            "version_id",
            "kind",
            "parameters_hash",
            name=op.f("uq_artifacts_version_id_kind_parameters_hash"),
        ),
    )
    op.create_index(op.f("ix_artifacts_build_job_id"), "artifacts", ["build_job_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_artifacts_build_job_id"), table_name="artifacts")
    op.drop_table("artifacts")
    op.drop_index(op.f("ix_build_jobs_version_id"), table_name="build_jobs")
    op.drop_index("ix_build_jobs_piece_created", table_name="build_jobs")
    op.drop_index(
        "ix_build_jobs_active",
        table_name="build_jobs",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.drop_table("build_jobs")
    op.drop_table("versions")
    op.drop_index("ix_pieces_tags", table_name="pieces", postgresql_using="gin")
    op.drop_index(op.f("ix_pieces_forked_from_id"), table_name="pieces")
    op.drop_table("pieces")
