"""Add scoped Gmail sync state and processed message deduplication tables

Revision ID: a4b5c6d7e8f9
Revises: 93a4c1d2e5f6
Create Date: 2026-12-01 18:35:00.000000

"""
from alembic import op


revision = 'a4b5c6d7e8f9'
down_revision = '93a4c1d2e5f6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS gmail_sync_states (
            id SERIAL PRIMARY KEY,
            account_email VARCHAR(200) NOT NULL,
            platform_id VARCHAR(64) NOT NULL,
            filter_hash VARCHAR(64) NOT NULL,
            last_successful_checkpoint_ts INTEGER,
            last_attempted_at TIMESTAMPTZ,
            next_page_token VARCHAR(255),
            processing_status VARCHAR(32) NOT NULL DEFAULT 'idle',
            last_error TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (account_email, platform_id, filter_hash)
        );
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS processed_gmail_messages (
            id SERIAL PRIMARY KEY,
            account_email VARCHAR(200) NOT NULL,
            platform_id VARCHAR(64) NOT NULL,
            gmail_message_id VARCHAR(128) NOT NULL,
            gmail_thread_id VARCHAR(128),
            received_at TIMESTAMPTZ,
            processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (account_email, platform_id, gmail_message_id)
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS processed_gmail_messages;")
    op.execute("DROP TABLE IF EXISTS gmail_sync_states;")
