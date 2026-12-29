"""allow_any_starboard_emoji

Revision ID: e0438bd2c7d5
Revises: 2c01c5c38f57
Create Date: 2026-12-29 14:30:13.585998

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e0438bd2c7d5"
down_revision: str | Sequence[str] | None = "2c01c5c38f57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.alter_column("starboards", "emoji", existing_type=sa.Text(), nullable=True)
	op.drop_constraint("starboards_guild_tier_key", "starboards", type_="unique")
	op.execute(
		"ALTER TABLE starboards ADD CONSTRAINT starboards_guild_tier_key UNIQUE NULLS NOT DISTINCT (guild_id, emoji, threshold)"
	)
	op.add_column("starboard_entries", sa.Column("emoji", sa.Text(), nullable=True))
	op.execute(
		"UPDATE starboard_entries e SET emoji = b.emoji FROM starboards b WHERE b.id = e.board_id AND e.post_id IS NOT NULL"
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_column("starboard_entries", "emoji")
	op.drop_constraint("starboards_guild_tier_key", "starboards", type_="unique")
	op.create_unique_constraint("starboards_guild_tier_key", "starboards", ["guild_id", "emoji", "threshold"])
	op.alter_column("starboards", "emoji", existing_type=sa.Text(), nullable=False)
