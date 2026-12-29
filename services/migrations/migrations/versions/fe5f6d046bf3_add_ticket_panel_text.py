"""add_ticket_panel_text

Revision ID: fe5f6d046bf3
Revises: e9578fa8fdad
Create Date: 2026-12-29 18:04:41.814210

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fe5f6d046bf3"
down_revision: str | Sequence[str] | None = "e9578fa8fdad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


COLUMNS = ("panel_title", "panel_description", "panel_button")


def upgrade() -> None:
	"""Upgrade schema."""
	for column in COLUMNS:
		op.add_column("ticket_config", sa.Column(column, sa.Text(), nullable=True))


def downgrade() -> None:
	"""Downgrade schema."""
	for column in reversed(COLUMNS):
		op.drop_column("ticket_config", column)
