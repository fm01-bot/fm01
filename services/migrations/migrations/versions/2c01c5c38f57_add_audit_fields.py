"""add_audit_fields

Revision ID: 2c01c5c38f57
Revises: c7d1e0a4b812
Create Date: 2026-12-11 10:37:40.371365

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2c01c5c38f57"
down_revision: str | Sequence[str] | None = "c7d1e0a4b812"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NONE: frozenset[str] = frozenset()
_CREATED_AT: frozenset[str] = frozenset({"created_at"})
_CREATED_AT_AND_BY: frozenset[str] = frozenset({"created_at", "created_by"})

AUDIT_TABLES: dict[str, frozenset[str]] = {
	"guilds": _NONE,
	"guild_locale_overrides": _NONE,
	"log": _NONE,
	"join_config": _NONE,
	"leave_config": _NONE,
	"level_config": _NONE,
	"automod_config": _NONE,
	"ticket_config": _NONE,
	"mod_config": _NONE,
	"case_escalation_config": _NONE,
	"case_escalation_rules": _NONE,
	"bear_trap": _NONE,
	"suggestion_config": _NONE,
	"server_defense": _NONE,
	"nameday_config": _NONE,
	"level_roles": _NONE,
	"level_channel_overrides": _NONE,
	"level_role_overrides": _NONE,
	"shop": _NONE,
	"snapshots": _NONE,
	"media_alerts": _CREATED_AT,
	"starboards": _NONE,
	"reaction_role_panels": _NONE,
	"autoroles": _NONE,
	"auto_nick_rules": _NONE,
	"server_stats_channels": _NONE,
	"afk": _NONE,
	"economy": _NONE,
	"cases": _NONE,
	"user_levels": _NONE,
	"tickets": _CREATED_AT,
	"giveaways": _CREATED_AT,
	"giveaway_entries": _NONE,
	"giveaway_message_counts": _NONE,
	"starboard_messages": _NONE,
	"starboard_stars": _NONE,
	"starboard_entries": _NONE,
	"suggestions": _CREATED_AT,
	"suggestion_votes": _NONE,
	"temp_roles": _NONE,
	"reminders": _CREATED_AT,
	"blacklist": _CREATED_AT_AND_BY,
}

TRIGGER_NAME = "audit_fields"
FUNCTION_NAME = "set_audit_fields"

SET_AUDIT_FIELDS_SQL = """
CREATE OR REPLACE FUNCTION set_audit_fields() RETURNS trigger AS $$
DECLARE
	raw_actor text := current_setting('app.actor_id', true);
	actor numeric := CASE WHEN raw_actor IS NULL OR raw_actor = '' THEN NULL ELSE raw_actor::numeric END;
BEGIN
	IF TG_OP = 'INSERT' THEN
		NEW.created_at := COALESCE(NEW.created_at, now());
		NEW.updated_at := NEW.created_at;
		NEW.created_by := COALESCE(NEW.created_by, actor);
		NEW.updated_by := COALESCE(NEW.updated_by, actor);
	ELSE
		NEW.updated_at := now();
		NEW.updated_by := actor;
	END IF;
	RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""


def _make_audit_columns() -> tuple[sa.Column, ...]:
	return (
		sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
		sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
		sa.Column("created_by", sa.Numeric(), nullable=True),
		sa.Column("updated_by", sa.Numeric(), nullable=True),
	)


def upgrade() -> None:
	"""Upgrade schema."""
	for table, existing in AUDIT_TABLES.items():
		for column in _make_audit_columns():
			if column.name not in existing:
				op.add_column(table, column)

	op.execute(SET_AUDIT_FIELDS_SQL)

	for table in AUDIT_TABLES:
		op.execute(
			f'CREATE TRIGGER {TRIGGER_NAME} BEFORE INSERT OR UPDATE ON "{table}" '
			f"FOR EACH ROW EXECUTE FUNCTION {FUNCTION_NAME}()"
		)


def downgrade() -> None:
	"""Downgrade schema."""
	for table in reversed(AUDIT_TABLES):
		op.execute(f'DROP TRIGGER IF EXISTS {TRIGGER_NAME} ON "{table}"')

	op.execute(f"DROP FUNCTION IF EXISTS {FUNCTION_NAME}()")

	for table, existing in reversed(list(AUDIT_TABLES.items())):
		for column in reversed(_make_audit_columns()):
			if column.name not in existing:
				op.drop_column(table, column.name)
