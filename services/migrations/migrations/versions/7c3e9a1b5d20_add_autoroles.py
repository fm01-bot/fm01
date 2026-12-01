"""add_autoroles

Revision ID: 7c3e9a1b5d20
Revises: 5a8c2e4f6b10
Create Date: 2026-12-01 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7c3e9a1b5d20"
down_revision: str | Sequence[str] | None = "5a8c2e4f6b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.create_table(
		"autoroles",
		# Rising with each insert, so it orders a guild's roles by when they were added.
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("guild_id", sa.Numeric(), nullable=False),
		sa.Column("role_id", sa.Numeric(), nullable=False),
		sa.UniqueConstraint("guild_id", "role_id", name="autoroles_guild_role_key"),
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_table("autoroles")
