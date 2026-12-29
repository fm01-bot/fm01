"""Server statistics counter channels."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any

import discord
from core import Bot
from discord.ext import commands, tasks
from helpers.formatting import SafeFormatter
from helpers.scheduler import is_guild_on_shard

from api import STATS_SETTING, ServerStatsConfig, StatsMetric

if TYPE_CHECKING:
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings

__all__ = (
	"ServerStats",
	"compute_metric",
	"stats_setting",
)

logger = logging.getLogger(__name__)


def stats_setting(settings: GuildSettings, api: ApiClient, bot: Bot | None = None) -> GuildSetting[ServerStatsConfig]:
	"""Register a guild's server stats channel config behind the API, refreshing channels on change."""

	async def save(guild_id: int, value: ServerStatsConfig) -> None:
		await api.server_utils.set_stats(guild_id, value)

	async def load_all() -> dict[int, ServerStatsConfig]:
		return {
			entry.guild_id: ServerStatsConfig(channels=entry.channels) for entry in await api.server_utils.all_stats()
		}

	def on_change(guild_id: int, value: ServerStatsConfig | None) -> None:
		if bot is None:
			return
		cog = bot.get_cog("ServerStats")
		if isinstance(cog, ServerStats) and value is not None and value.channels:
			cog.schedule_refresh(guild_id)

	return settings.add_remote(STATS_SETTING, api.server_utils.get_stats, save, load_all=load_all, on_change=on_change)


def compute_metric(guild: discord.Guild, metric: StatsMetric) -> int:
	"""Compute the numeric value for one server-statistics counter."""
	match metric:
		case "members":
			return guild.member_count or len(guild.members)
		case "humans":
			return sum(1 for m in guild.members if not m.bot)
		case "bots":
			return sum(1 for m in guild.members if m.bot)
		case "roles":
			return len(guild.roles)
		case "channels":
			return len(guild.channels)
		case "boosts":
			return guild.premium_subscription_count or 0


class ServerStats(commands.Cog, name="ServerStats"):
	def __init__(self, client: Bot) -> None:
		self.client = client
		self.stats: GuildSetting[ServerStatsConfig] = stats_setting(client.settings, client.api, client)
		self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
		self._background: set[asyncio.Task[Any]] = set()

	async def cog_load(self) -> None:
		if not self.stats_loop.is_running():
			self.stats_loop.start()

	async def cog_unload(self) -> None:
		self.stats_loop.cancel()
		for task in self._background:
			task.cancel()

	def _spawn(self, coro: Awaitable[Any]) -> None:
		async def runner() -> None:
			try:
				await coro
			except Exception:
				logger.exception("Server stats background task failed")

		task = asyncio.create_task(runner())
		self._background.add(task)
		task.add_done_callback(self._background.discard)

	def schedule_refresh(self, guild_id: int) -> None:
		"""Refresh a guild's stats channels in the background if this instance handles its shard."""
		if is_guild_on_shard(self.client, guild_id):
			self._spawn(self._refresh_by_id(guild_id))

	async def _refresh_by_id(self, guild_id: int) -> None:
		await self.client.wait_until_ready()
		if not is_guild_on_shard(self.client, guild_id):
			return
		guild = self.client.get_guild(guild_id)
		if guild is not None:
			await self.refresh_guild_stats(guild, fetch_missing=True)

	async def refresh_guild_stats(
		self, guild: discord.Guild, config: ServerStatsConfig | None = None, *, fetch_missing: bool = False
	) -> int:
		"""Update all changed stats channel names in ``guild``. Returns how many channels were edited."""
		async with self._locks[guild.id]:
			cfg = config if config is not None else await self.stats.get(guild.id)
			if not guild.chunked and any(entry.metric in ("humans", "bots") for entry in cfg.channels):
				await guild.chunk(cache=True)  # most members aren't cached, so they wouldn't be counted
			edited = 0
			for entry in cfg.channels:
				channel = guild.get_channel(entry.channel_id)
				if channel is None and fetch_missing:
					try:
						fetched = await guild.fetch_channel(entry.channel_id)
						if isinstance(fetched, discord.abc.GuildChannel):
							channel = fetched
					except discord.HTTPException:
						logger.debug(f"Failed to fetch stats channel {entry.channel_id} in guild {guild.id}")
				if channel is None:
					continue
				value = compute_metric(guild, entry.metric)
				rendered = SafeFormatter().format(entry.template, count=value)[:100]
				if not rendered or rendered == channel.name:
					continue
				try:
					await channel.edit(name=rendered)
					edited += 1
				except discord.HTTPException:
					logger.debug(f"Failed to update stats channel {channel.id} in guild {guild.id}")
			return edited

	@tasks.loop(minutes=10)
	async def stats_loop(self) -> None:
		try:
			for entry in await self.client.api.server_utils.all_stats():
				if not is_guild_on_shard(self.client, entry.guild_id):
					continue
				guild = self.client.get_guild(entry.guild_id)
				if guild is not None:
					await self.refresh_guild_stats(guild, entry)
		except Exception:
			logger.exception("Unhandled error in server stats refresh loop")

	@stats_loop.before_loop
	async def _before_stats_loop(self) -> None:
		await self.client.wait_until_ready()


async def setup(client: Bot) -> None:
	await client.add_cog(ServerStats(client))
