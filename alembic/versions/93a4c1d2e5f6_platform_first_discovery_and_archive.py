"""Platform-first discovery and non-destructive legacy ATS archive

Revision ID: 93a4c1d2e5f6
Revises: 8293fbf410cd
Create Date: 2026-12-01 10:40:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '93a4c1d2e5f6'
down_revision = '8293fbf410cd'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Sources archive flag
    op.execute("ALTER TABLE sources ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT FALSE;")
    # Disable and archive legacy company ATS sources
    op.execute(
        "UPDATE sources SET enabled = FALSE, is_archived = TRUE "
        "WHERE name LIKE 'greenhouse:%' OR name LIKE 'lever:%' OR name LIKE 'ashby:%' OR name LIKE 'manual_watchlist:%';"
    )

    # 2. Jobs platform-first fields & archive flag
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT FALSE;")
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source_platform VARCHAR(64);")
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS retrieval_method VARCHAR(64);")
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS application_deadline TIMESTAMPTZ;")
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS first_discovered_at TIMESTAMPTZ;")
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS last_verified_at TIMESTAMPTZ;")
    op.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source_evidence TEXT;")

    # Archive legacy historical vacancies that are not approved by the user
    op.execute(
        "UPDATE jobs SET is_archived = TRUE "
        "WHERE id NOT IN (SELECT job_id FROM matches WHERE candidate_decision = 'approved');"
    )

    # 3. Matches revalidation flag
    op.execute("ALTER TABLE matches ADD COLUMN IF NOT EXISTS requires_revalidation BOOLEAN NOT NULL DEFAULT FALSE;")
    # Flag previously approved matches that were excluded or non-internship as requiring revalidation
    op.execute(
        "UPDATE matches SET requires_revalidation = TRUE "
        "WHERE candidate_decision = 'approved' AND eligibility_status = 'excluded';"
    )

    # 4. Create platforms table
    op.execute("""
        CREATE TABLE IF NOT EXISTS platforms (
            id SERIAL PRIMARY KEY,
            platform_id VARCHAR(64) NOT NULL UNIQUE,
            name VARCHAR(120) NOT NULL,
            website VARCHAR(500) NOT NULL,
            priority VARCHAR(32) NOT NULL DEFAULT 'primary',
            supported_methods_json TEXT NOT NULL DEFAULT '[]',
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            connection_status VARCHAR(64) NOT NULL DEFAULT 'assisted_only',
            last_attempted_search TIMESTAMPTZ,
            last_successful_search TIMESTAMPTZ,
            genuine_internships_retrieved INTEGER NOT NULL DEFAULT 0,
            relevant_matches_count INTEGER NOT NULL DEFAULT 0,
            last_failure_reason TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS platforms;")
    op.execute("ALTER TABLE matches DROP COLUMN IF EXISTS requires_revalidation;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS source_evidence;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS last_verified_at;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS first_discovered_at;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS application_deadline;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS retrieval_method;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS source_platform;")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS is_archived;")
    op.execute("ALTER TABLE sources DROP COLUMN IF EXISTS is_archived;")
