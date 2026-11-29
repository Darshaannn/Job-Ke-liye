"""add_discovery_intelligence_fields

Revision ID: 7fad6405a2bb
Revises: a25234d40d83
Create Date: 2026-11-29 12:54:39.327891
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '7fad6405a2bb'
down_revision: Union[str, Sequence[str], None] = 'a25234d40d83'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("department", sa.String(120), nullable=True))
    op.add_column("jobs", sa.Column("work_arrangement", sa.String(32), nullable=True, server_default="unknown"))
    op.add_column("jobs", sa.Column("country_eligibility", sa.String(64), nullable=True))
    op.add_column("jobs", sa.Column("internship_duration", sa.String(64), nullable=True))
    op.add_column("jobs", sa.Column("joining_requirements", sa.String(120), nullable=True))
    op.add_column("jobs", sa.Column("is_closed", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("jobs", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    op.create_index("ix_jobs_is_closed", "jobs", ["is_closed"])


def downgrade() -> None:
    op.drop_index("ix_jobs_is_closed", "jobs")
    op.drop_column("jobs", "updated_at")
    op.drop_column("jobs", "closed_at")
    op.drop_column("jobs", "is_closed")
    op.drop_column("jobs", "joining_requirements")
    op.drop_column("jobs", "internship_duration")
    op.drop_column("jobs", "country_eligibility")
    op.drop_column("jobs", "work_arrangement")
    op.drop_column("jobs", "department")
