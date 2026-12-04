"""Store for Hungarian Community name-day announcements."""

from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import Any

import asyncpg
from api import NAMEDAY_SETTING, GuildNamedayConfig, NamedayConfig

from app.db import snowflake
from app.events import Announcer

__all__ = ("NamedayStore",)


def _nameday(row: Mapping[str, Any]) -> GuildNamedayConfig:
	return GuildNamedayConfig(
		guild_id=int(row["guild_id"]),
		enabled=bool(row["enabled"]),
		channel_id=snowflake(row["channel_id"]),
		message=row["message"],
		last_sent_date=row["last_sent_date"],
	)


class NamedayStore:
	"""Reads and writes guild name-day announcement settings."""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def get(self, guild_id: int) -> NamedayConfig:
		row = await self._db.fetchrow(
			"SELECT guild_id, enabled, channel_id, message, last_sent_date FROM nameday_config WHERE guild_id = $1",
			guild_id,
		)
		if row is None:
			return NamedayConfig()
		return NamedayConfig.model_validate(_nameday(row).model_dump(exclude={"guild_id"}))

	async def all(self) -> list[GuildNamedayConfig]:
		rows = await self._db.fetch(
			"SELECT guild_id, enabled, channel_id, message, last_sent_date FROM nameday_config WHERE enabled = true"
		)
		return [_nameday(r) for r in rows]

	async def set(self, guild_id: int, config: NamedayConfig, origin: str | None) -> NamedayConfig:
		await self._db.execute(
			"INSERT INTO nameday_config (guild_id, enabled, channel_id, message, last_sent_date) "
			"VALUES ($1, $2, $3, $4, $5) "
			"ON CONFLICT (guild_id) DO UPDATE SET "
			"enabled = EXCLUDED.enabled, channel_id = EXCLUDED.channel_id, "
			"message = EXCLUDED.message, last_sent_date = COALESCE(EXCLUDED.last_sent_date, nameday_config.last_sent_date)",
			guild_id,
			config.enabled,
			config.channel_id,
			config.message,
			config.last_sent_date,
		)
		await self._announcer.setting_changed(NAMEDAY_SETTING, guild_id, origin)
		return await self.get(guild_id)

	async def mark_sent(self, guild_id: int, sent_date: datetime.date) -> None:
		await self._db.execute(
			"UPDATE nameday_config SET last_sent_date = $2 WHERE guild_id = $1",
			guild_id,
			sent_date,
		)
