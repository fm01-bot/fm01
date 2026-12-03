"""add_log_excluded_channels

Revision ID: 9f5a2b3c4d50
Revises: 8e4f1a2b3c40
Create Date: 2026-12-03 06:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "9f5a2b3c4d50"
down_revision: str | Sequence[str] | None = "8e4f1a2b3c40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.add_column(
		"log",
		sa.Column(
			"excluded_channels",
			postgresql.ARRAY(sa.Numeric()),
			nullable=False,
			server_default=sa.text("'{}'::numeric[]"),
		),
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_column("log", "excluded_channels")
