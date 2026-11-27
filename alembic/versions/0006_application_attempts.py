"""Add application_attempts table

Revision ID: 0006_application_attempts
Revises: 0005_email_attempts
Create Date: 2026-11-27
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0006_application_attempts"
down_revision: Union[str, Sequence[str], None] = "0005_email_attempts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "application_attempts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("source_capability", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("proof_kind", sa.String(length=64), nullable=False),
        sa.Column("receipt_id", sa.String(length=120), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["package_id"], ["action_packages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )


def downgrade() -> None:
    op.drop_table("application_attempts")
