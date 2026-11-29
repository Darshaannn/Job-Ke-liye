"""add_performance_indexes

Revision ID: a25234d40d83
Revises: 37a54d982a83
Create Date: 2026-11-29 12:27:16.811244
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'a25234d40d83'
down_revision: Union[str, Sequence[str], None] = '37a54d982a83'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Matches table indexes
    op.create_index("ix_matches_owner_eligibility", "matches", ["owner_id", "eligibility_status"])
    op.create_index("ix_matches_fit_score", "matches", ["fit_score"])
    op.create_index("ix_matches_decision", "matches", ["candidate_decision"])
    
    # 2. Jobs table indexes
    op.create_index("ix_jobs_company_name", "jobs", ["company_name"])
    op.create_index("ix_jobs_employment_type", "jobs", ["employment_type"])
    op.create_index("ix_jobs_posted_at", "jobs", ["posted_at"])

    # 3. Job occurrences index
    op.create_index("ix_job_occurrences_ext_id", "job_occurrences", ["external_job_id"])

    # 4. Sources index
    op.create_index("ix_sources_board_identifier", "sources", ["board_identifier"])

    # 5. Tasks table index
    op.create_index("ix_tasks_status_lease", "tasks", ["status", "lease_expires_at"])


def downgrade() -> None:
    op.drop_index("ix_tasks_status_lease", "tasks")
    op.drop_index("ix_sources_board_identifier", "sources")
    op.drop_index("ix_job_occurrences_ext_id", "job_occurrences")
    op.drop_index("ix_jobs_posted_at", "jobs")
    op.drop_index("ix_jobs_employment_type", "jobs")
    op.drop_index("ix_jobs_company_name", "jobs")
    op.drop_index("ix_matches_decision", "matches")
    op.drop_index("ix_matches_fit_score", "matches")
    op.drop_index("ix_matches_owner_eligibility", "matches")
