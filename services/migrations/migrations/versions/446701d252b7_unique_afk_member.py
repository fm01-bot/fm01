"""unique_afk_member

Removes duplicate (guild_id, user_id) rows in ``afk`` (keeping the oldest row) and makes the pair unique so toggles can
upsert atomically.

Revision ID: 446701d252b7
Revises: 7c3e9a1b5d20
Create Date: 2026-12-03 09:45:47.333048

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "446701d252b7"
down_revision: str | Sequence[str] | None = "7c3e9a1b5d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.execute(
		"""
		DELETE FROM afk a
		USING afk keep
		WHERE a.guild_id = keep.guild_id AND a.user_id = keep.user_id AND a.id > keep.id
		"""
	)
	op.create_unique_constraint("uq_afk_guild_user", "afk", ["guild_id", "user_id"])


def downgrade() -> None:
	"""Downgrade schema. Removed duplicate rows are not restored."""
	op.drop_constraint("uq_afk_guild_user", "afk", type_="unique")
