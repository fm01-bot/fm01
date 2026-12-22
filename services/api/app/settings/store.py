"""The guild settings store."""

from __future__ import annotations

from collections.abc import Iterable

import asyncpg
from api import LOCALE_SETTING, PREFIX_SETTING, GuildLocale, GuildPrefix, LocaleOverride, Prefix

from app.events import Announcer

__all__ = ("SETTINGS_TABLES", "GuildSettingsStore")

SETTINGS_TABLES = (
	"auto_nick_rules",
	"automod_config",
	"autoroles",
	"bear_trap",
	"case_escalation_config",
	"case_escalation_rules",
	"guild_locale_overrides",
	"join_config",
	"leave_config",
	"level_channel_overrides",
	"level_config",
	"level_role_overrides",
	"level_roles",
	"log",
	"media_alerts",
	"mod_config",
	"nameday_config",
	"reaction_role_panels",
	"server_defense",
	"server_stats_channels",
	"shop",
	"starboards",
	"suggestion_config",
	"ticket_config",
)
"""The tables where a row means the guild configured something. ``guilds`` isn't one: every guild has a row there."""
_HAS_SETTINGS = " OR ".join(
	[f"EXISTS (SELECT 1 FROM {table} WHERE guild_id = $1)" for table in SETTINGS_TABLES]
	+ ["EXISTS (SELECT 1 FROM guilds WHERE guild_id = $1 AND (prefix <> $2 OR mention <> $3))"]
)


class GuildSettingsStore:
	"""Reads and writes guild settings. Announces every write.

	Args:
		db: The database pool.
		announcer: Tells bot instances about changes.
	"""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def prefix(self, guild_id: int) -> Prefix:
		"""Get a guild's prefix. Creates the guild's ``guilds`` row if missing.

		Args:
			guild_id: The guild.

		Returns:
			The prefix.
		"""
		select = "SELECT prefix, mention FROM guilds WHERE guild_id = $1"
		row = await self._db.fetchrow(select, guild_id)
		if row is None:
			row = await self._db.fetchrow(
				"INSERT INTO guilds (guild_id) VALUES ($1) ON CONFLICT (guild_id) DO NOTHING RETURNING prefix, mention",
				guild_id,
			)
			if row is None:
				row = await self._db.fetchrow(select, guild_id)
		assert row is not None
		return Prefix(prefix=row["prefix"], mention=row["mention"])

	async def set_prefix(self, guild_id: int, value: Prefix, origin: str | None) -> Prefix:
		"""Set a guild's prefix.

		Args:
			guild_id: The guild.
			value: The new prefix.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored prefix.
		"""
		await self._db.execute(
			"INSERT INTO guilds (guild_id, prefix, mention) VALUES ($1, $2, $3) "
			"ON CONFLICT (guild_id) DO UPDATE SET prefix = EXCLUDED.prefix, mention = EXCLUDED.mention",
			guild_id,
			value.prefix,
			value.mention,
		)
		await self._announcer.setting_changed(PREFIX_SETTING, guild_id, origin)
		return value

	async def all_prefixes(self) -> list[GuildPrefix]:
		"""List every guild's prefix.

		Returns:
			The prefix of every guild with a ``guilds`` row.
		"""
		rows = await self._db.fetch("SELECT guild_id, prefix, mention FROM guilds")
		return [GuildPrefix(guild_id=int(r["guild_id"]), prefix=r["prefix"], mention=r["mention"]) for r in rows]

	async def start_first_setup(self, guild_id: int) -> None:
		"""Offer the first setup to a guild the bot just joined, unless it already has settings.

		Args:
			guild_id: The guild.
		"""
		default = Prefix()
		await self._db.execute(
			f"INSERT INTO guilds (guild_id, first_setup_pending) VALUES ($1, NOT ({_HAS_SETTINGS})) "
			"ON CONFLICT (guild_id) DO UPDATE SET first_setup_pending = EXCLUDED.first_setup_pending",
			guild_id,
			default.prefix,
			default.mention,
		)

	async def finish_first_setup(self, guild_id: int) -> None:
		"""Stop offering a guild the first setup, because someone finished or skipped it.

		Args:
			guild_id: The guild.
		"""
		await self._db.execute("UPDATE guilds SET first_setup_pending = false WHERE guild_id = $1", guild_id)

	async def first_setup_pending(self, guild_ids: Iterable[int]) -> set[int]:
		"""Find the guilds whose first setup nobody has finished or skipped.

		Args:
			guild_ids: The guilds to check.

		Returns:
			The ones with a pending first setup.
		"""
		rows = await self._db.fetch(
			"SELECT guild_id FROM guilds WHERE first_setup_pending AND guild_id = ANY($1::numeric[])", list(guild_ids)
		)
		return {int(row["guild_id"]) for row in rows}

	async def locale(self, guild_id: int) -> LocaleOverride:
		"""Get a guild's locale override.

		Args:
			guild_id: The guild.

		Returns:
			The override. Its ``locale`` is ``None`` if there is none.
		"""
		value = await self._db.fetchval("SELECT locale FROM guild_locale_overrides WHERE guild_id = $1", guild_id)
		return LocaleOverride(locale=value)

	async def set_locale(self, guild_id: int, value: LocaleOverride, origin: str | None) -> LocaleOverride:
		"""Set a guild's locale override.

		Args:
			guild_id: The guild.
			value: The new override. A ``None`` locale removes it.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored override.
		"""
		if value.locale is None:
			await self._db.execute("DELETE FROM guild_locale_overrides WHERE guild_id = $1", guild_id)
		else:
			await self._db.execute(
				"INSERT INTO guild_locale_overrides (guild_id, locale) VALUES ($1, $2) "
				"ON CONFLICT (guild_id) DO UPDATE SET locale = EXCLUDED.locale",
				guild_id,
				value.locale,
			)
		await self._announcer.setting_changed(LOCALE_SETTING, guild_id, origin)
		return value

	async def all_locales(self) -> list[GuildLocale]:
		"""List every guild's locale override.

		Returns:
			The locale of every guild with an override.
		"""
		rows = await self._db.fetch("SELECT guild_id, locale FROM guild_locale_overrides")
		return [GuildLocale(guild_id=int(r["guild_id"]), locale=r["locale"]) for r in rows]
