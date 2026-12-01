"""Add immutable pagination window columns to gmail_sync_states

Revision ID: b5c6d7e8f0a1
Revises: a4b5c6d7e8f9
Create Date: 2026-12-01 19:01:00.000000

"""
from alembic import op


revision = 'b5c6d7e8f0a1'
down_revision = 'a4b5c6d7e8f9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE gmail_sync_states ADD COLUMN IF NOT EXISTS window_after_ts INTEGER;")
    op.execute("ALTER TABLE gmail_sync_states ADD COLUMN IF NOT EXISTS window_before_ts INTEGER;")


def downgrade() -> None:
    op.execute("ALTER TABLE gmail_sync_states DROP COLUMN IF EXISTS window_before_ts;")
    op.execute("ALTER TABLE gmail_sync_states DROP COLUMN IF EXISTS window_after_ts;")