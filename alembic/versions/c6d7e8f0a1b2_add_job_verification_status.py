"""Add verification_status to jobs

Revision ID: c6d7e8f0a1b2
Revises: b5c6d7e8f0a1
Create Date: 2026-12-02 12:27:00.000000

"""
from alembic import op


revision = 'c6d7e8f0a1b2'
down_revision = 'b5c6d7e8f0a1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS verification_status VARCHAR(32);")


def downgrade() -> None:
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS verification_status;")