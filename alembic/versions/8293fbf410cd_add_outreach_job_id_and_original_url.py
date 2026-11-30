"""Add original_posting_url and outreach_drafts contact nullability and job_id

Revision ID: 8293fbf410cd
Revises: 71234eafc172
Create Date: 2026-11-30 19:15:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '8293fbf410cd'
down_revision = '71234eafc172'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE job_occurrences ADD COLUMN IF NOT EXISTS original_posting_url VARCHAR(500);")
    op.execute("ALTER TABLE outreach_drafts ALTER COLUMN contact_id DROP NOT NULL;")
    op.execute("ALTER TABLE outreach_drafts ADD COLUMN IF NOT EXISTS job_id INTEGER REFERENCES jobs(id) ON DELETE SET NULL;")


def downgrade() -> None:
    op.execute("ALTER TABLE outreach_drafts DROP COLUMN IF EXISTS job_id;")
    op.execute("ALTER TABLE outreach_drafts ALTER COLUMN contact_id SET NOT NULL;")
    op.execute("ALTER TABLE job_occurrences DROP COLUMN IF EXISTS original_posting_url;")
