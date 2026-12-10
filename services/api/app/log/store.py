"""The log configuration store."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import asyncpg
from api import ALL_LOG_MODULES, LOG_MODULES, LOG_SETTING, GuildLogConfig, LogConfig, LogConfigUpdate, LogModulesUpdate

from app.db import snowflake
from app.events import Announcer

__all__ = ("LogStore",)

_COLUMNS = "guild_id, is_on, channel, channels, modules, webhook, excluded_channels"
_NULLABLE_CONFIG_FIELDS = frozenset({"channel_id", "webhook_url"})


async def _lock(conn: asyncpg.Connection, guild_id: int) -> None:
	"""Serialize log configuration writes per guild inside the active transaction."""
	await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('log:' || $1::text, 0))", str(guild_id))


def _config(row: Mapping[str, Any]) -> GuildLogConfig:
	"""Build a log configuration from a ``log`` row.

	Args:
		row: The row.

	Returns:
		The configuration.
	"""
	channels = row["channels"] or {}
	if isinstance(channels, str):  # rows written before the jsonb codec, as a JSON string
		try:
			channels = json.loads(channels)
		except ValueError:
			channels = {}
	return GuildLogConfig(
		guild_id=int(row["guild_id"]),
		enabled=row["is_on"],
		channel_id=snowflake(row["channel"]),
		channels={str(k): int(v) for k, v in channels.items() if v} if isinstance(channels, dict) else {},
		modules=list(row["modules"] or ()),
		webhook_url=row["webhook"],
		excluded_channels=[int(ch) for ch in (row["excluded_channels"] or ())],
	)


def _log_config(row: Mapping[str, Any]) -> LogConfig:
	"""Build a guild-less `LogConfig` from a ``log`` row."""
	full = _config(row)
	return LogConfig(
		enabled=full.enabled,
		channel_id=full.channel_id,
		channels=full.channels,
		modules=full.modules,
		webhook_url=full.webhook_url,
		excluded_channels=full.excluded_channels,
	)


class LogStore:
	"""Reads and writes guilds' log configurations. Announces every write.

	Args:
		db: The database pool.
		announcer: Tells bot instances about changes.
	"""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def _get(self, db: asyncpg.Pool | asyncpg.Connection, guild_id: int) -> LogConfig | None:
		row = await db.fetchrow(f"SELECT {_COLUMNS} FROM log WHERE guild_id = $1", guild_id)
		return _log_config(row) if row else None

	async def _upsert(self, db: asyncpg.Pool | asyncpg.Connection, guild_id: int, config: LogConfig) -> LogConfig:
		modules = sorted(set(config.modules))
		excluded = sorted(set(config.excluded_channels))
		await db.execute(
			"INSERT INTO log (guild_id, is_on, channel, modules, channels, webhook, excluded_channels) "
			"VALUES ($1, $2, $3, $4, $5, $6, $7) "
			"ON CONFLICT (guild_id) DO UPDATE SET is_on = EXCLUDED.is_on, channel = EXCLUDED.channel, "
			"modules = EXCLUDED.modules, channels = EXCLUDED.channels, webhook = EXCLUDED.webhook, "
			"excluded_channels = EXCLUDED.excluded_channels",
			guild_id,
			config.enabled,
			config.channel_id,
			modules,
			{event: str(channel) for event, channel in config.channels.items()},
			config.webhook_url,
			excluded,
		)
		return config.model_copy(update={"modules": modules, "excluded_channels": excluded})

	async def get(self, guild_id: int) -> LogConfig | None:
		"""Get a guild's log configuration.

		Args:
			guild_id: The guild.

		Returns:
			The configuration, or ``None`` if the guild never configured logging.
		"""
		return await self._get(self._db, guild_id)

	async def all(self) -> list[GuildLogConfig]:
		"""List every guild's log configuration.

		Returns:
			The configurations of every guild that configured logging.
		"""
		return [_config(row) for row in await self._db.fetch(f"SELECT {_COLUMNS} FROM log")]

	async def set(self, guild_id: int, config: LogConfig, origin: str | None) -> LogConfig:
		"""Replace a guild's log configuration.

		Args:
			guild_id: The guild.
			config: The configuration.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored configuration.
		"""
		stored = await self._upsert(self._db, guild_id, config)
		await self._announcer.setting_changed(LOG_SETTING, guild_id, origin)
		return stored

	async def patch_config(self, guild_id: int, changes: LogConfigUpdate, origin: str | None) -> LogConfig:
		"""Atomically patch scalar log settings, creating defaults if unconfigured.

		Args:
			guild_id: The guild.
			changes: Partial configuration changes.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored configuration.
		"""
		updates = {
			key: value
			for key, value in changes.model_dump(exclude_unset=True).items()
			if value is not None or key in _NULLABLE_CONFIG_FIELDS
		}
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			base = (await self._get(conn, guild_id)) or LogConfig(enabled=True)
			stored = await self._upsert(conn, guild_id, base.model_copy(update=updates))
		await self._announcer.setting_changed(LOG_SETTING, guild_id, origin)
		return stored

	async def patch_modules(self, guild_id: int, changes: LogModulesUpdate, origin: str | None) -> LogConfig:
		"""Atomically enable or disable log event modules, preserving wildcard expansion semantics.

		Args:
			guild_id: The guild.
			changes: Modules to enable and/or disable.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored configuration.
		"""
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			base = (await self._get(conn, guild_id)) or LogConfig(enabled=True)
			if ALL_LOG_MODULES in changes.enable:
				modules = [ALL_LOG_MODULES]
			else:
				had_all = ALL_LOG_MODULES in base.modules
				current = set(LOG_MODULES) if (had_all and changes.disable) else set(base.modules)
				if ALL_LOG_MODULES in changes.disable:
					current = set()
				current = (current | set(changes.enable)) - set(changes.disable)
				modules = [ALL_LOG_MODULES] if (had_all and not changes.disable) else sorted(current)
			stored = await self._upsert(conn, guild_id, base.model_copy(update={"modules": modules}))
		await self._announcer.setting_changed(LOG_SETTING, guild_id, origin)
		return stored

	async def set_event_channel(
		self, guild_id: int, event: str, channel_id: int | None, origin: str | None
	) -> LogConfig:
		"""Atomically set or clear a per-event channel override.

		Args:
			guild_id: The guild.
			event: The log event name.
			channel_id: The override channel ID, or ``None`` to clear.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored configuration.
		"""
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			base = (await self._get(conn, guild_id)) or LogConfig(enabled=True)
			channels = dict(base.channels)
			if channel_id is None:
				channels.pop(event, None)
			else:
				channels[event] = channel_id
			stored = await self._upsert(conn, guild_id, base.model_copy(update={"channels": channels}))
		await self._announcer.setting_changed(LOG_SETTING, guild_id, origin)
		return stored

	async def delete(self, guild_id: int, origin: str | None) -> None:
		"""Remove a guild's log configuration.

		Args:
			guild_id: The guild.
			origin: The calling bot instance. ``None`` for the dashboard.
		"""
		await self._db.execute("DELETE FROM log WHERE guild_id = $1", guild_id)
		await self._announcer.setting_changed(LOG_SETTING, guild_id, origin)
