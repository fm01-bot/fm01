"""add_case_escalation_and_verification_channel

Revision ID: 945b055b4553
Revises: b2c3d4e5f602
Create Date: 2026-12-22 20:03:05.758445

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "945b055b4553"
down_revision: str | Sequence[str] | None = "b2c3d4e5f602"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.add_column("server_defense", sa.Column("verification_message_channel_id", sa.Numeric(), nullable=True))
	op.execute(
		"UPDATE server_defense SET verification_message_channel_id = verification_channel_id "
		"WHERE verification_message_id IS NOT NULL"
	)

	op.create_table(
		"case_escalation_config",
		sa.Column("guild_id", sa.Numeric(), primary_key=True),
		sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
	)

	op.create_table(
		"case_escalation_rules",
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("guild_id", sa.Numeric(), nullable=False),
		sa.Column("position", sa.Integer(), nullable=False),
		sa.Column("threshold", sa.Integer(), nullable=False),
		sa.Column(
			"trigger_types",
			postgresql.ARRAY(sa.Integer()),
			nullable=False,
			server_default=sa.text("'{}'::integer[]"),
		),
		sa.Column("window_seconds", sa.Integer(), nullable=True),
		sa.Column("action_type", sa.Integer(), nullable=False),
		sa.Column("action_duration_seconds", sa.Integer(), nullable=True),
		sa.Column("action_reason", sa.Text(), nullable=True),
	)
	op.create_index("ix_case_escalation_rules_guild_id", "case_escalation_rules", ["guild_id"])


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_index("ix_case_escalation_rules_guild_id", table_name="case_escalation_rules")
	op.drop_table("case_escalation_rules")
	op.drop_table("case_escalation_config")
	op.drop_column("server_defense", "verification_message_channel_id")
