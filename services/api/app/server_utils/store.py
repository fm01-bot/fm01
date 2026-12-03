"""Store for server stats channels, personal reminders, and Hungarian name-day announcements."""

from __future__ import annotations

import datetime
from collections import defaultdict
from collections.abc import Mapping
from typing import Any, Literal, cast

import asyncpg
from api import (
	MAX_USER_REMINDERS,
	NAMEDAY_SETTING,
	STATS_SETTING,
	ErrorCode,
	GuildNamedayConfig,
	GuildServerStats,
	NamedayConfig,
	Reminder,
	ReminderCreate,
	ServerStatsConfig,
	StatsChannel,
	StatsMetric,
)

from app.db import snowflake
from app.errors import ApiError
from app.events import Announcer

__all__ = ("ServerUtilsStore",)

_METRICS: frozenset[str] = frozenset({"members", "humans", "bots", "online", "roles", "channels", "boosts"})


def _metric(raw: str) -> StatsMetric:
	return cast(
		Literal["members", "humans", "bots", "online", "roles", "channels", "boosts"],
		raw if raw in _METRICS else "members",
	)


def _reminder(row: Mapping[str, Any]) -> Reminder:
	return Reminder(
		id=int(row["id"]),
		user_id=int(row["user_id"]),
		guild_id=snowflake(row["guild_id"]),
		channel_id=int(row["channel_id"]),
		message_url=row["message_url"],
		content=row["content"],
		remind_at=row["remind_at"],
		created_at=row["created_at"],
	)


def _nameday(row: Mapping[str, Any]) -> GuildNamedayConfig:
	return GuildNamedayConfig(
		guild_id=int(row["guild_id"]),
		enabled=bool(row["enabled"]),
		channel_id=snowflake(row["channel_id"]),
		message=row["message"],
		last_sent_date=row["last_sent_date"],
	)


class ServerUtilsStore:
	"""Reads and writes server stats channels, reminders, and name-day configs."""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	# --- Server stats channels ---

	async def get_stats(self, guild_id: int) -> ServerStatsConfig:
		rows = await self._db.fetch(
			"SELECT channel_id, metric, template FROM server_stats_channels WHERE guild_id = $1 ORDER BY id", guild_id
		)
		return ServerStatsConfig(
			channels=[
				StatsChannel(channel_id=int(r["channel_id"]), metric=_metric(r["metric"]), template=r["template"])
				for r in rows
			]
		)

	async def all_stats(self) -> list[GuildServerStats]:
		rows = await self._db.fetch(
			"SELECT guild_id, channel_id, metric, template FROM server_stats_channels ORDER BY guild_id, id"
		)
		by_guild: dict[int, list[StatsChannel]] = defaultdict(list)
		for r in rows:
			by_guild[int(r["guild_id"])].append(
				StatsChannel(channel_id=int(r["channel_id"]), metric=_metric(r["metric"]), template=r["template"])
			)
		return [GuildServerStats(guild_id=gid, channels=chs) for gid, chs in by_guild.items()]

	async def set_stats(self, guild_id: int, config: ServerStatsConfig, origin: str | None) -> ServerStatsConfig:
		async with self._db.acquire() as conn, conn.transaction():
			await conn.execute(
				"SELECT pg_advisory_xact_lock(hashtextextended('server_stats:' || $1::numeric::text, 0))", guild_id
			)
			await conn.execute("DELETE FROM server_stats_channels WHERE guild_id = $1", guild_id)
			if config.channels:
				await conn.executemany(
					"INSERT INTO server_stats_channels (guild_id, channel_id, metric, template) "
					"VALUES ($1, $2, $3, $4)",
					[(guild_id, c.channel_id, c.metric, c.template) for c in config.channels],
				)
		await self._announcer.setting_changed(STATS_SETTING, guild_id, origin)
		return config

	# --- Reminders ---

	async def create_reminder(self, body: ReminderCreate) -> Reminder:
		async with self._db.acquire() as conn, conn.transaction():
			await conn.execute(
				"SELECT pg_advisory_xact_lock(hashtextextended('reminders:' || $1::numeric::text, 0))", body.user_id
			)
			count = await conn.fetchval("SELECT COUNT(*) FROM reminders WHERE user_id = $1", body.user_id)
			if count >= MAX_USER_REMINDERS:
				raise ApiError(ErrorCode.INVALID_REQUEST, f"at most {MAX_USER_REMINDERS} active reminders per user")
			row = await conn.fetchrow(
				"INSERT INTO reminders (user_id, guild_id, channel_id, message_url, content, remind_at) "
				"VALUES ($1, $2, $3, $4, $5, $6) "
				"RETURNING id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at",
				body.user_id,
				body.guild_id,
				body.channel_id,
				body.message_url,
				body.content,
				body.remind_at,
			)
			assert row is not None
			return _reminder(row)

	async def list_user_reminders(self, user_id: int) -> list[Reminder]:
		rows = await self._db.fetch(
			"SELECT id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at "
			"FROM reminders WHERE user_id = $1 ORDER BY remind_at, id",
			user_id,
		)
		return [_reminder(r) for r in rows]

	async def pending_reminders(self) -> list[Reminder]:
		rows = await self._db.fetch(
			"SELECT id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at "
			"FROM reminders ORDER BY remind_at, id"
		)
		return [_reminder(r) for r in rows]

	async def get_reminder(self, reminder_id: int) -> Reminder | None:
		row = await self._db.fetchrow(
			"SELECT id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at "
			"FROM reminders WHERE id = $1",
			reminder_id,
		)
		return _reminder(row) if row else None

	async def delete_reminder(self, reminder_id: int, user_id: int | None = None) -> bool:
		if user_id is not None:
			res = await self._db.execute("DELETE FROM reminders WHERE id = $1 AND user_id = $2", reminder_id, user_id)
		else:
			res = await self._db.execute("DELETE FROM reminders WHERE id = $1", reminder_id)
		return res.endswith("1")

	# --- Namedays ---

	async def get_namedays(self, guild_id: int) -> NamedayConfig:
		row = await self._db.fetchrow(
			"SELECT guild_id, enabled, channel_id, message, last_sent_date FROM nameday_config WHERE guild_id = $1",
			guild_id,
		)
		if row is None:
			return NamedayConfig()
		return NamedayConfig.model_validate(_nameday(row).model_dump(exclude={"guild_id"}))

	async def all_namedays(self) -> list[GuildNamedayConfig]:
		rows = await self._db.fetch(
			"SELECT guild_id, enabled, channel_id, message, last_sent_date FROM nameday_config WHERE enabled = true"
		)
		return [_nameday(r) for r in rows]

	async def set_namedays(self, guild_id: int, config: NamedayConfig, origin: str | None) -> NamedayConfig:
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
		return await self.get_namedays(guild_id)

	async def mark_nameday_sent(self, guild_id: int, sent_date: datetime.date) -> None:
		await self._db.execute(
			"UPDATE nameday_config SET last_sent_date = $2 WHERE guild_id = $1",
			guild_id,
			sent_date,
		)
