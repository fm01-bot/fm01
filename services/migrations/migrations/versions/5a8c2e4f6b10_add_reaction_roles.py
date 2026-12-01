"""add_reaction_roles

Revision ID: 5a8c2e4f6b10
Revises: 9b4d6f8a1c35
Create Date: 2026-12-01 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "5a8c2e4f6b10"
down_revision: str | Sequence[str] | None = "9b4d6f8a1c35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.create_table(
		"reaction_role_panels",
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("guild_id", sa.Numeric(), nullable=False),
		sa.Column("name", sa.Text(), nullable=False),
		sa.Column("kind", sa.Text(), nullable=False),
		sa.Column("channel_id", sa.Numeric(), nullable=False),
		sa.Column("exclusive", sa.Boolean(), nullable=False, server_default=sa.false()),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
		sa.Column("title", sa.Text(), nullable=True),
		sa.Column("description", sa.Text(), nullable=True),
		# Always read and written whole with the panel, so a list in the row instead of a table.
		sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
		sa.Column("message_channel_id", sa.Numeric(), nullable=True),
		sa.Column("message_id", sa.Numeric(), nullable=True),
		sa.UniqueConstraint("guild_id", "name", name="reaction_role_panels_guild_name_key"),
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_table("reaction_role_panels")
