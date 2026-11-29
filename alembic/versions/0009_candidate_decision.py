"""add candidate decisions and preference extensions

Revision ID: 0009_candidate_decision
Revises: 0008_schema_reconciliation
Create Date: 2026-11-29 10:50:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0009_candidate_decision"
down_revision = "0008_schema_reconciliation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add candidate decision column to matches table
    op.add_column(
        "matches",
        sa.Column("candidate_decision", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "matches",
        sa.Column("decision_notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "matches",
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 2. Add preference columns to preferences table
    op.add_column(
        "preferences",
        sa.Column("internship_duration", sa.String(length=64), nullable=True, server_default="any"),
    )
    op.add_column(
        "preferences",
        sa.Column("joining_availability", sa.String(length=64), nullable=True, server_default="immediate"),
    )
    op.add_column(
        "preferences",
        sa.Column("posting_freshness_days", sa.Integer(), nullable=True, server_default="30"),
    )

    # 3. Add careers_url and notes to sources table if missing
    op.add_column(
        "sources",
        sa.Column("careers_url", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "sources",
        sa.Column("company_name", sa.String(length=120), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sources", "company_name")
    op.drop_column("sources", "careers_url")
    op.drop_column("preferences", "posting_freshness_days")
    op.drop_column("preferences", "joining_availability")
    op.drop_column("preferences", "internship_duration")
    op.drop_column("matches", "decided_at")
    op.drop_column("matches", "decision_notes")
    op.drop_column("matches", "candidate_decision")
