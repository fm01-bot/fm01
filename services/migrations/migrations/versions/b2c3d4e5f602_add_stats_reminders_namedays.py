"""add_stats_reminders_namedays

Revision ID: b2c3d4e5f602
Revises: a1b2c3d4e501
Create Date: 2026-12-03 06:55:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f602"
down_revision: str | Sequence[str] | None = "a1b2c3d4e501"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.create_table(
		"server_stats_channels",
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("guild_id", sa.Numeric(), nullable=False),
		sa.Column("channel_id", sa.Numeric(), nullable=False),
		sa.Column("metric", sa.Text(), nullable=False),
		sa.Column("template", sa.Text(), nullable=False),
		sa.UniqueConstraint("guild_id", "channel_id", name="server_stats_guild_channel_key"),
	)

	op.create_table(
		"reminders",
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("user_id", sa.Numeric(), nullable=False),
		sa.Column("guild_id", sa.Numeric(), nullable=True),
		sa.Column("channel_id", sa.Numeric(), nullable=False),
		sa.Column("message_url", sa.Text(), nullable=True),
		sa.Column("content", sa.Text(), nullable=False),
		sa.Column("remind_at", sa.DateTime(timezone=True), nullable=False),
		sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
	)
	op.create_index("ix_reminders_remind_at", "reminders", ["remind_at"])
	op.create_index("ix_reminders_user_id", "reminders", ["user_id"])

	op.create_table(
		"nameday_config",
		sa.Column("guild_id", sa.Numeric(), primary_key=True),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
		sa.Column("channel_id", sa.Numeric(), nullable=True),
		sa.Column("message", sa.Text(), nullable=True),
		sa.Column("last_sent_date", sa.Date(), nullable=True),
	)


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_table("nameday_config")
	op.drop_index("ix_reminders_user_id", table_name="reminders")
	op.drop_index("ix_reminders_remind_at", table_name="reminders")
	op.drop_table("reminders")
	op.drop_table("server_stats_channels")
