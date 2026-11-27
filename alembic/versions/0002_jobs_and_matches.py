"""Add jobs and matches tables

Revision ID: 0002_jobs_and_matches
Revises: 0001_initial_foundation
Create Date: 2026-11-27
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_jobs_and_matches"
down_revision: Union[str, Sequence[str], None] = "0001_initial_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("canonical_hash", sa.String(length=64), nullable=False),
        sa.Column("company_name", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("employment_type", sa.String(length=32), nullable=False),
        sa.Column("location_text", sa.String(length=120), nullable=False),
        sa.Column("remote_scope", sa.String(length=32), nullable=False),
        sa.Column("stipend_min", sa.Integer(), nullable=True),
        sa.Column("stipend_max", sa.Integer(), nullable=True),
        sa.Column("stipend_currency", sa.String(length=8), nullable=True),
        sa.Column("stipend_period", sa.String(length=16), nullable=False),
        sa.Column("description_text", sa.Text(), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_hash"),
    )
    op.create_table(
        "matches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("owner_id", sa.String(length=64), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("profile_revision", sa.Integer(), nullable=False),
        sa.Column("eligibility_status", sa.String(length=16), nullable=False),
        sa.Column("fit_score", sa.Float(), nullable=False),
        sa.Column("ranker_version", sa.String(length=32), nullable=False),
        sa.Column("explanation_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "job_id", name="uq_matches_owner_job"),
    )


def downgrade() -> None:
    op.drop_table("matches")
    op.drop_table("jobs")
