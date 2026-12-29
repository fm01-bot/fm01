"""Store for server statistics counter channels."""

from __future__ import annotations

from collections import defaultdict

import asyncpg
from api import STATS_SETTING, GuildServerStats, ServerStatsConfig, StatsChannel, StatsMetric

from app.events import Announcer

__all__ = ("ServerStatsStore",)


def _metric(raw: str) -> StatsMetric | None:
	match raw:
		case "members" | "humans" | "bots" | "roles" | "channels" | "boosts":
			return raw
		case _:
			return None


class ServerStatsStore:
	"""Reads and writes guild server statistics channels."""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def get(self, guild_id: int) -> ServerStatsConfig:
		rows = await self._db.fetch(
			"SELECT channel_id, metric, template FROM server_stats_channels WHERE guild_id = $1 ORDER BY id", guild_id
		)
		channels: list[StatsChannel] = []
		for r in rows:
			metric = _metric(r["metric"])
			if metric is None:
				continue
			channels.append(StatsChannel(channel_id=int(r["channel_id"]), metric=metric, template=r["template"]))
		return ServerStatsConfig(channels=channels)

	async def all(self) -> list[GuildServerStats]:
		rows = await self._db.fetch(
			"SELECT guild_id, channel_id, metric, template FROM server_stats_channels ORDER BY guild_id, id"
		)
		by_guild: dict[int, list[StatsChannel]] = defaultdict(list)
		for r in rows:
			metric = _metric(r["metric"])
			if metric is None:
				continue
			by_guild[int(r["guild_id"])].append(
				StatsChannel(channel_id=int(r["channel_id"]), metric=metric, template=r["template"])
			)
		return [GuildServerStats(guild_id=gid, channels=chs) for gid, chs in by_guild.items()]

	async def set(self, guild_id: int, config: ServerStatsConfig, origin: str | None) -> ServerStatsConfig:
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
