"""add_company_research_fields

Revision ID: 4f6bcbf375ba
Revises: 7fad6405a2bb
Create Date: 2026-11-29 13:13:06.499084
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '4f6bcbf375ba'
down_revision: Union[str, Sequence[str], None] = '7fad6405a2bb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("companies", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("companies", sa.Column("products_services", sa.Text(), nullable=True))
    op.add_column("companies", sa.Column("industry", sa.String(120), nullable=True))
    op.add_column("companies", sa.Column("locations", sa.String(255), nullable=True))
    op.add_column("companies", sa.Column("technologies", sa.String(255), nullable=True))
    op.add_column("companies", sa.Column("internship_opportunities", sa.Text(), nullable=True))
    op.add_column("companies", sa.Column("last_researched_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("companies", "last_researched_at")
    op.drop_column("companies", "internship_opportunities")
    op.drop_column("companies", "technologies")
    op.drop_column("companies", "locations")
    op.drop_column("companies", "industry")
    op.drop_column("companies", "products_services")
    op.drop_column("companies", "description")
