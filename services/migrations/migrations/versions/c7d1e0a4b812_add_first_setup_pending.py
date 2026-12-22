"""add_first_setup_pending

Revision ID: c7d1e0a4b812
Revises: 945b055b4553
Create Date: 2026-12-22 22:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7d1e0a4b812"
down_revision: str | Sequence[str] | None = "945b055b4553"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.add_column(
		"guilds", sa.Column("first_setup_pending", sa.Boolean(), nullable=False, server_default=sa.text("false"))
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_column("guilds", "first_setup_pending")
