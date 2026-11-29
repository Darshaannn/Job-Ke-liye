"""add_source_verification_columns

Revision ID: 37a54d982a83
Revises: 0009_candidate_decision
Create Date: 2026-11-29 11:35:31.260802
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '37a54d982a83'
down_revision: Union[str, Sequence[str], None] = '0009_candidate_decision'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sources", sa.Column("verification_status", sa.String(length=64), nullable=False, server_default="unverified"))
    op.add_column("sources", sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sources", sa.Column("last_vacancy_count", sa.Integer(), nullable=True))
    op.add_column("sources", sa.Column("verification_notes", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("sources", "verification_notes")
    op.drop_column("sources", "last_vacancy_count")
    op.drop_column("sources", "last_verified_at")
    op.drop_column("sources", "verification_status")
