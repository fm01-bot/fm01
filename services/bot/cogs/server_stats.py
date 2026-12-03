"""Server statistics counter channels and Hungarian Community name days (névnapok)."""

from __future__ import annotations

import datetime
import json
import logging
import pathlib
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import discord
from core import Bot, Context, command
from discord.ext import commands, tasks
from helpers.formatting import SafeFormatter
from helpers.scheduler import is_guild_on_shard

from api import NAMEDAY_SETTING, STATS_SETTING, NamedayConfig, ServerStatsConfig, StatsMetric

if TYPE_CHECKING:
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings

__all__ = (
	"ServerStats",
	"compute_metric",
	"is_nameday_eligible",
	"lookup_namedays",
	"nameday_setting",
	"stats_setting",
)

logger = logging.getLogger(__name__)

_BUDAPEST = ZoneInfo("Europe/Budapest")
_NAMEDAYS_PATH = pathlib.Path(__file__).resolve().parent.parent / "assets" / "namedays.json"
_NAMEDAYS_DATA: dict[str, dict[str, dict[str, list[str]]]] | None = None


def _load_namedays() -> dict[str, dict[str, dict[str, list[str]]]]:
	global _NAMEDAYS_DATA
	if _NAMEDAYS_DATA is None:
		_NAMEDAYS_DATA = json.loads(_NAMEDAYS_PATH.read_text(encoding="utf-8"))
	return _NAMEDAYS_DATA


def lookup_namedays(month: int, day: int) -> tuple[list[str], list[str]] | None:
	"""Return ``(main_names, other_names)`` for a Hungarian calendar date, or ``None`` if invalid."""
	data = _load_namedays()
	entry = data.get(str(month), {}).get(str(day))
	if not entry:
		return None
	main = [n for n in entry.get("main", []) if n]
	other = [n for n in entry.get("other", []) if n]
	return main, other


def is_nameday_eligible(bot: Bot, guild: discord.Guild | None) -> bool:
	"""Check whether ``guild`` qualifies for Hungarian name days (névnapok).

	Name days work ONLY on Hungarian-language servers, ONLY when the server is a Community server,
	and ONLY on servers the bot is currently in.
	"""
	if guild is None:
		return False
	if bot.get_guild(guild.id) is None:
		return False
	if "COMMUNITY" not in guild.features:
		return False
	override = bot.locale_cache.get(guild.id)
	if override is not None:
		return override.lower() == "hu"
	return guild.preferred_locale == discord.Locale.hungarian


def stats_setting(settings: GuildSettings, api: ApiClient) -> GuildSetting[ServerStatsConfig]:
	"""Register a guild's server stats channel config behind the API."""

	async def save(guild_id: int, value: ServerStatsConfig) -> None:
		await api.server_utils.set_stats(guild_id, value)

	return settings.add_remote(STATS_SETTING, api.server_utils.get_stats, save)


def nameday_setting(settings: GuildSettings, api: ApiClient) -> GuildSetting[NamedayConfig]:
	"""Register a guild's name-day config behind the API."""

	async def save(guild_id: int, value: NamedayConfig) -> None:
		await api.server_utils.set_namedays(guild_id, value)

	return settings.add_remote(NAMEDAY_SETTING, api.server_utils.get_namedays, save)


def compute_metric(guild: discord.Guild, metric: StatsMetric) -> int:
	"""Compute the numeric value for one server-statistics counter."""
	match metric:
		case "members":
			return guild.member_count or len(guild.members)
		case "humans":
			return sum(1 for m in guild.members if not m.bot)
		case "bots":
			return sum(1 for m in guild.members if m.bot)
		case "online":
			return sum(1 for m in guild.members if m.status != discord.Status.offline)
		case "roles":
			return len(guild.roles)
		case "channels":
			return len(guild.channels)
		case "boosts":
			return guild.premium_subscription_count or 0


class ServerStats(commands.Cog, name="ServerStats"):
	"""Periodic server stats voice channel updater and Hungarian Community name-day announcements."""

	def __init__(self, client: Bot) -> None:
		self.client = client
		self.stats: GuildSetting[ServerStatsConfig] = stats_setting(client.settings, client.api)
		self.namedays: GuildSetting[NamedayConfig] = nameday_setting(client.settings, client.api)

	async def cog_load(self) -> None:
		if not self.stats_loop.is_running():
			self.stats_loop.start()
		if not self.nameday_loop.is_running():
			self.nameday_loop.start()

	async def cog_unload(self) -> None:
		self.stats_loop.cancel()
		self.nameday_loop.cancel()

	async def refresh_guild_stats(self, guild: discord.Guild, config: ServerStatsConfig | None = None) -> int:
		"""Update all changed stats channel names in ``guild``. Returns how many channels were edited."""
		cfg = config if config is not None else await self.stats.get(guild.id)
		edited = 0
		for entry in cfg.channels:
			channel = guild.get_channel(entry.channel_id)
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
		"""Refresh server statistics channels every 10 minutes to stay within Discord rename rate limits."""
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

	async def dispatch_namedays(self, today: datetime.date | None = None) -> int:
		"""Send daily Hungarian name days to every eligible guild that has not received today's post."""
		day = today or datetime.datetime.now(tz=_BUDAPEST).date()
		found = lookup_namedays(day.month, day.day)
		if not found:
			return 0
		main_names, other_names = found
		main_text = ", ".join(main_names)
		other_text = ", ".join(other_names)
		sent_count = 0

		for entry in await self.client.api.server_utils.all_namedays():
			if not entry.enabled or entry.channel_id is None or entry.last_sent_date == day:
				continue
			if not is_guild_on_shard(self.client, entry.guild_id):
				continue
			guild = self.client.get_guild(entry.guild_id)
			if not is_nameday_eligible(self.client, guild):
				continue
			assert guild is not None
			channel = guild.get_channel_or_thread(entry.channel_id)
			if not isinstance(channel, discord.abc.Messageable):
				continue
			try:
				if entry.message:
					text = SafeFormatter().format(entry.message, name=main_text, names=main_text, other=other_text)
					await channel.send(content=text)
				else:
					payload = await self.client.custom_response.get_message(
						"namedays.daily",
						guild,
						convert_embeds=True,
						names=main_text,
						other=other_text,
						date=day.isoformat(),
					)
					if isinstance(payload, dict):
						await channel.send(**payload)
					else:
						await channel.send(content=str(payload))
				await self.client.api.server_utils.mark_nameday_sent(guild.id, day)
				sent_count += 1
			except discord.HTTPException:
				logger.debug(f"Failed to send daily nameday announcement in guild {guild.id}")
		return sent_count

	@tasks.loop(minutes=5)
	async def nameday_loop(self) -> None:
		"""Check periodically whether eligible Hungarian Community guilds are due for today's name-day post."""
		try:
			await self.dispatch_namedays()
		except Exception:
			logger.exception("Unhandled error in nameday dispatch loop")

	@nameday_loop.before_loop
	async def _before_nameday_loop(self) -> None:
		await self.client.wait_until_ready()

	@command(user=False, l10n_key="nameday", name="nameday", aliases=["nevnap", "névnap", "névnapok"])
	async def nameday(self, ctx: Context, date: str | None = None):
		if not is_nameday_eligible(self.client, ctx.guild):
			await ctx.send("namedays.errors.not_eligible")
			return
		if date is None:
			target = datetime.datetime.now(tz=_BUDAPEST).date()
			month, day = target.month, target.day
		else:
			parts = date.strip().replace(".", "-").replace("/", "-").split("-")
			if len(parts) != 2 or not all(p.isdigit() for p in parts):
				raise commands.BadArgument("date")
			month, day = int(parts[0]), int(parts[1])

		found = lookup_namedays(month, day)
		if not found:
			raise commands.BadArgument("date")
		main_names, other_names = found
		await ctx.send(
			"namedays.response",
			date=f"{month:02d}-{day:02d}",
			names=", ".join(main_names),
			other=", ".join(other_names) if other_names else "—",
		)


async def setup(client: Bot) -> None:
	await client.add_cog(ServerStats(client))
