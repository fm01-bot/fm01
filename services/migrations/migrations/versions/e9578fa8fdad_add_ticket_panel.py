"""add_ticket_panel

Revision ID: e9578fa8fdad
Revises: e0438bd2c7d5
Create Date: 2026-12-29 16:49:33.271152

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e9578fa8fdad"
down_revision: str | Sequence[str] | None = "e0438bd2c7d5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


COLUMNS = ("panel_channel_id", "panel_message_channel_id", "panel_message_id")


def upgrade() -> None:
	"""Upgrade schema."""
	for column in COLUMNS:
		op.add_column("ticket_config", sa.Column(column, sa.Numeric(), nullable=True))


def downgrade() -> None:
	"""Downgrade schema."""
	for column in reversed(COLUMNS):
		op.drop_column("ticket_config", column)
