"""add_server_defense

Revision ID: a1b2c3d4e501
Revises: 9f5a2b3c4d50
Create Date: 2026-12-03 06:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e501"
down_revision: str | Sequence[str] | None = "9f5a2b3c4d50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.add_column("autoroles", sa.Column("kind", sa.Text(), nullable=False, server_default=sa.text("'member'")))
	op.drop_constraint("autoroles_guild_role_key", "autoroles", type_="unique")
	op.create_unique_constraint("autoroles_guild_kind_role_key", "autoroles", ["guild_id", "kind", "role_id"])

	op.create_table(
		"server_defense",
		sa.Column("guild_id", sa.Numeric(), primary_key=True),
		sa.Column("antialt_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
		sa.Column("antialt_min_days", sa.Integer(), nullable=False, server_default=sa.text("7")),
		sa.Column("whitelist_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
		sa.Column(
			"whitelist_user_ids",
			postgresql.ARRAY(sa.Numeric()),
			nullable=False,
			server_default=sa.text("'{}'::numeric[]"),
		),
		sa.Column("verification_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
		sa.Column("verification_channel_id", sa.Numeric(), nullable=True),
		sa.Column("verification_message_id", sa.Numeric(), nullable=True),
		sa.Column("verification_role_id", sa.Numeric(), nullable=True),
		sa.Column("verification_mode", sa.Text(), nullable=False, server_default=sa.text("'code'")),
		sa.Column("verification_max_attempts", sa.Integer(), nullable=False, server_default=sa.text("3")),
	)

	op.create_table(
		"auto_nick_rules",
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("guild_id", sa.Numeric(), nullable=False),
		sa.Column("role_id", sa.Numeric(), nullable=False),
		sa.Column("template", sa.Text(), nullable=False),
		sa.UniqueConstraint("guild_id", "role_id", name="auto_nick_rules_guild_role_key"),
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_table("auto_nick_rules")
	op.drop_table("server_defense")
	op.execute("DELETE FROM autoroles WHERE kind <> 'member'")
	op.drop_constraint("autoroles_guild_kind_role_key", "autoroles", type_="unique")
	op.create_unique_constraint("autoroles_guild_role_key", "autoroles", ["guild_id", "role_id"])
	op.drop_column("autoroles", "kind")
