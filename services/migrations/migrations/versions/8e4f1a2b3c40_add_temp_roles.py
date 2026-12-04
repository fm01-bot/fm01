"""add_temp_roles

Revision ID: 8e4f1a2b3c40
Revises: 446701d252b7
Create Date: 2026-12-03 06:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e4f1a2b3c40"
down_revision: str | Sequence[str] | None = "446701d252b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
	"""Upgrade schema."""
	op.create_table(
		"temp_roles",
		sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
		sa.Column("guild_id", sa.Numeric(), nullable=False),
		sa.Column("user_id", sa.Numeric(), nullable=False),
		sa.Column("role_id", sa.Numeric(), nullable=False),
		sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
		sa.UniqueConstraint("guild_id", "user_id", "role_id", name="temp_roles_guild_user_role_key"),
	)
	op.create_index("ix_temp_roles_expires", "temp_roles", ["expires"])


def downgrade() -> None:
	"""Downgrade schema."""
	op.drop_index("ix_temp_roles_expires", table_name="temp_roles")
	op.drop_table("temp_roles")
