"""Tests for the migration chain itself: one head, complete revisions, and a clean upgrade/downgrade round trip."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

import asyncpg
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.db

AUDITED_TABLES = frozenset(
	{
		"guilds",
		"guild_locale_overrides",
		"log",
		"join_config",
		"leave_config",
		"level_config",
		"automod_config",
		"ticket_config",
		"mod_config",
		"case_escalation_config",
		"case_escalation_rules",
		"bear_trap",
		"suggestion_config",
		"server_defense",
		"nameday_config",
		"level_roles",
		"level_channel_overrides",
		"level_role_overrides",
		"shop",
		"snapshots",
		"media_alerts",
		"starboards",
		"reaction_role_panels",
		"autoroles",
		"auto_nick_rules",
		"server_stats_channels",
		"afk",
		"economy",
		"cases",
		"user_levels",
		"tickets",
		"giveaways",
		"giveaway_entries",
		"giveaway_message_counts",
		"starboard_messages",
		"starboard_stars",
		"starboard_entries",
		"suggestions",
		"suggestion_votes",
		"temp_roles",
		"reminders",
		"blacklist",
	}
)

EXCLUDED_TABLES = frozenset(
	{
		"dashboard_sessions",
		"shard_status_changes",
		"status_sampler_runs",
		"messages",
	}
)

PREEXISTING_CREATED_AT = frozenset(
	{
		"media_alerts",
		"tickets",
		"giveaways",
		"suggestions",
		"reminders",
		"blacklist",
	}
)


@pytest.fixture(scope="module")
def script() -> ScriptDirectory:
	config = Config(str(MIGRATIONS_DIR / "alembic.ini"))
	config.set_main_option("script_location", str(MIGRATIONS_DIR / "migrations"))
	return ScriptDirectory.from_config(config)


def test_chain_has_a_single_head(script: ScriptDirectory) -> None:
	assert len(script.get_heads()) == 1


def test_every_revision_defines_upgrade_and_downgrade(script: ScriptDirectory) -> None:
	for revision in script.walk_revisions():
		module = revision.module
		assert callable(getattr(module, "upgrade", None)), f"{revision.revision} has no upgrade()"
		assert callable(getattr(module, "downgrade", None)), f"{revision.revision} has no downgrade()"


def test_upgrade_reaches_head(
	script: ScriptDirectory, alembic: Callable[..., object], query: Callable[[str], list[tuple]]
) -> None:
	alembic("upgrade", "head")

	(version,) = query("SELECT version_num FROM alembic_version")[0]
	assert version == script.get_current_head()


def test_downgrade_to_base_removes_all_schema_and_upgrade_restores_it(
	script: ScriptDirectory, alembic: Callable[..., object], query: Callable[[str], list[tuple]]
) -> None:
	alembic("upgrade", "head")
	alembic("downgrade", "base")

	leftover = query("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")
	assert leftover == []

	leftover_triggers = query(
		"SELECT tg.tgname, cls.relname "
		"FROM pg_trigger tg "
		"JOIN pg_class cls ON cls.oid = tg.tgrelid "
		"JOIN pg_namespace ns ON ns.oid = cls.relnamespace "
		"WHERE ns.nspname = 'public' AND NOT tg.tgisinternal"
	)
	assert leftover_triggers == []

	leftover_functions = query(
		"SELECT p.proname FROM pg_proc p JOIN pg_namespace ns ON ns.oid = p.pronamespace WHERE ns.nspname = 'public'"
	)
	assert leftover_functions == []

	alembic("upgrade", "head")
	(version,) = query("SELECT version_num FROM alembic_version")[0]
	assert version == script.get_current_head()


def test_audit_fields_on_target_tables(
	script: ScriptDirectory, alembic: Callable[..., object], query: Callable[[str], list[tuple]]
) -> None:
	alembic("upgrade", "head")

	public_tables = {
		row[0]
		for row in query(
			"SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
		)
	}
	assert len(AUDITED_TABLES) == 42
	assert len(EXCLUDED_TABLES) == 4
	assert public_tables == AUDITED_TABLES | EXCLUDED_TABLES

	columns_by_table: dict[str, dict[str, tuple[str, str]]] = {}
	for table, column, data_type, is_nullable in query(
		"SELECT table_name, column_name, data_type, is_nullable "
		"FROM information_schema.columns "
		"WHERE table_schema = 'public' "
		"AND column_name IN ('created_at', 'updated_at', 'created_by', 'updated_by')"
	):
		columns_by_table.setdefault(table, {})[column] = (data_type, is_nullable)

	for table in AUDITED_TABLES:
		expected_created_by_nullable = "NO" if table == "blacklist" else "YES"
		assert columns_by_table.get(table) == {
			"created_at": ("timestamp with time zone", "NO"),
			"updated_at": ("timestamp with time zone", "NO"),
			"created_by": ("numeric", expected_created_by_nullable),
			"updated_by": ("numeric", "YES"),
		}, f"Unexpected audit columns on {table}: {columns_by_table.get(table)}"

	for table in EXCLUDED_TABLES:
		cols = columns_by_table.get(table, {})
		expected = {"created_at": ("timestamp with time zone", "NO")} if table == "dashboard_sessions" else {}
		assert cols == expected, f"Excluded table {table} has unexpected audit columns: {cols}"

	triggers = {
		row[0]: (row[1], row[2], row[3])
		for row in query(
			"SELECT cls.relname, tg.tgname, p.proname, pg_get_triggerdef(tg.oid) "
			"FROM pg_trigger tg "
			"JOIN pg_class cls ON cls.oid = tg.tgrelid "
			"JOIN pg_namespace ns ON ns.oid = cls.relnamespace "
			"JOIN pg_proc p ON p.oid = tg.tgfoid "
			"WHERE ns.nspname = 'public' AND NOT tg.tgisinternal"
		)
	}
	assert set(triggers) == AUDITED_TABLES
	for table, (tg_name, fn_name, tg_def) in triggers.items():
		assert tg_name == "audit_fields", f"Unexpected trigger name on {table}: {tg_name}"
		assert fn_name == "set_audit_fields", f"Unexpected trigger function on {table}: {fn_name}"
		assert "BEFORE INSERT OR UPDATE" in tg_def, f"Unexpected trigger timing/events on {table}: {tg_def}"

	alembic("downgrade", "c7d1e0a4b812")

	assert (
		query(
			"SELECT tg.tgname FROM pg_trigger tg "
			"JOIN pg_class cls ON cls.oid = tg.tgrelid "
			"JOIN pg_namespace ns ON ns.oid = cls.relnamespace "
			"WHERE ns.nspname = 'public' AND NOT tg.tgisinternal"
		)
		== []
	)
	assert (
		query(
			"SELECT p.proname FROM pg_proc p "
			"JOIN pg_namespace ns ON ns.oid = p.pronamespace "
			"WHERE ns.nspname = 'public' AND p.proname = 'set_audit_fields'"
		)
		== []
	)

	remaining_audit_cols: dict[str, set[str]] = {}
	for table, column in query(
		"SELECT table_name, column_name "
		"FROM information_schema.columns "
		"WHERE table_schema = 'public' "
		"AND column_name IN ('created_at', 'updated_at', 'created_by', 'updated_by')"
	):
		remaining_audit_cols.setdefault(table, set()).add(column)

	for table in AUDITED_TABLES:
		expected_remaining = set()
		if table in PREEXISTING_CREATED_AT:
			expected_remaining.add("created_at")
		if table == "blacklist":
			expected_remaining.add("created_by")
		assert remaining_audit_cols.get(table, set()) == expected_remaining, (
			f"Downgrade left unexpected audit columns on {table}: {remaining_audit_cols.get(table)}"
		)

	alembic("upgrade", "head")
	(version,) = query("SELECT version_num FROM alembic_version")[0]
	assert version == script.get_current_head()


def test_allow_any_starboard_emoji(
	postgres_dsn: str, alembic: Callable[..., object], query: Callable[[str], list[tuple]]
) -> None:
	dsn = postgres_dsn.replace("postgresql+asyncpg://", "postgresql://", 1)

	async def seed_pre_upgrade() -> None:
		conn = await asyncpg.connect(dsn)
		try:
			board_id = await conn.fetchval(
				"INSERT INTO starboards (guild_id, name, channel_id, emoji, threshold) "
				"VALUES (9001, 'legacy', 100, '⭐', 3) RETURNING id"
			)
			await conn.execute(
				"INSERT INTO starboard_entries (board_id, message_id, post_channel_id, post_id) VALUES "
				"($1, 1, 100, 200), ($1, 2, NULL, NULL)",
				board_id,
			)
		finally:
			await conn.close()

	async def verify_and_cleanup() -> None:
		conn = await asyncpg.connect(dsn)
		try:
			backfilled = await conn.fetch(
				"SELECT e.message_id, e.emoji FROM starboard_entries e JOIN starboards b ON b.id = e.board_id "
				"WHERE b.guild_id = 9001 ORDER BY e.message_id"
			)
			assert [(int(row["message_id"]), row["emoji"]) for row in backfilled] == [(1, "⭐"), (2, None)]

			# Specific emoji and NULL at the same threshold coexist.
			await conn.execute(
				"INSERT INTO starboards (guild_id, name, channel_id, emoji, threshold) "
				"VALUES (9001, 'any-3', 100, NULL, 3)"
			)
			# Two NULL boards with different thresholds coexist.
			await conn.execute(
				"INSERT INTO starboards (guild_id, name, channel_id, emoji, threshold) "
				"VALUES (9001, 'any-10', 100, NULL, 10)"
			)
			# Two NULL boards with the same threshold violate NULLS NOT DISTINCT uniqueness.
			with pytest.raises(asyncpg.UniqueViolationError) as exc_info:
				await conn.execute(
					"INSERT INTO starboards (guild_id, name, channel_id, emoji, threshold) "
					"VALUES (9001, 'any-3-dup', 100, NULL, 3)"
				)
			assert exc_info.value.constraint_name == "starboards_guild_tier_key"
		finally:
			await conn.execute("DELETE FROM starboards WHERE guild_id = 9001")
			await conn.close()

	alembic("downgrade", "2c01c5c38f57")
	asyncio.run(seed_pre_upgrade())
	alembic("upgrade", "head")

	cols = {
		(table, column): (data_type, is_nullable)
		for table, column, data_type, is_nullable in query(
			"SELECT table_name, column_name, data_type, is_nullable "
			"FROM information_schema.columns "
			"WHERE table_schema = 'public' AND column_name = 'emoji' "
			"AND table_name IN ('starboards', 'starboard_entries')"
		)
	}
	assert cols == {
		("starboards", "emoji"): ("text", "YES"),
		("starboard_entries", "emoji"): ("text", "YES"),
	}

	asyncio.run(verify_and_cleanup())
