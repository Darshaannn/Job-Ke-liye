"""add value_text to system_settings

Revision ID: 71234eafc172
Revises: 81862f48acfc
Create Date: 2026-11-29 18:30:48.776539
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '71234eafc172'
down_revision: Union[str, Sequence[str], None] = '81862f48acfc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('system_settings', sa.Column('value_text', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('system_settings', 'value_text')
