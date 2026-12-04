"""Hungarian Community name days (névnapok)."""

from __future__ import annotations

import datetime
import json
import logging
import pathlib
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import discord
from core import Bot, Context, command
from discord.ext import commands, tasks
from helpers.formatting import SafeFormatter
from helpers.scheduler import is_guild_on_shard

from api import NAMEDAY_SETTING, NamedayConfig

if TYPE_CHECKING:
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings

__all__ = (
	"Namedays",
	"is_nameday_eligible",
	"lookup_namedays",
	"nameday_setting",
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

	Name days work only on Hungarian-language Community servers.
	"""
	if guild is None:
		return False
	if "COMMUNITY" not in guild.features:
		return False
	override = bot.locale_cache.get(guild.id)
	if override is not None:
		return override.lower() == "hu"
	return guild.preferred_locale == discord.Locale.hungarian


def nameday_setting(settings: GuildSettings, api: ApiClient) -> GuildSetting[NamedayConfig]:
	"""Register a guild's name-day config behind the API."""

	async def save(guild_id: int, value: NamedayConfig) -> None:
		await api.server_utils.set_namedays(guild_id, value)

	return settings.add_remote(NAMEDAY_SETTING, api.server_utils.get_namedays, save)


class Namedays(commands.Cog, name="Namedays"):
	def __init__(self, client: Bot) -> None:
		self.client = client
		self.namedays: GuildSetting[NamedayConfig] = nameday_setting(client.settings, client.api)
		self._webhooks: dict[int, discord.Webhook] = {}

	async def cog_load(self) -> None:
		if not self.nameday_loop.is_running():
			self.nameday_loop.start()

	async def cog_unload(self) -> None:
		self.nameday_loop.cancel()

	async def _webhook_for(self, guild: discord.Guild, channel: discord.TextChannel) -> discord.Webhook | None:
		webhook = self._webhooks.get(channel.id)
		if webhook is not None or not self.client.user:
			return webhook
		name = f"{self.client.user.display_name} Name Days"
		try:
			webhooks = await channel.webhooks()
			webhook = discord.utils.get(webhooks, name=name)
			if not webhook:
				avatar = await guild.me.avatar.read() if guild.me.avatar else None
				webhook = await channel.create_webhook(name=name, avatar=avatar)
			self._webhooks[channel.id] = webhook
			return webhook
		except discord.HTTPException as e:
			logger.warning(f"Failed to fetch or create nameday webhook in guild {guild.id}: {e}")
			return None

	async def dispatch_namedays(self, today: datetime.date | None = None) -> int:
		"""Send daily Hungarian name days via webhook to every eligible guild due for today's post."""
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
			thread: discord.Thread | None = None
			if isinstance(channel, discord.TextChannel):
				webhook_channel = channel
			elif isinstance(channel, discord.Thread) and isinstance(channel.parent, discord.TextChannel):
				webhook_channel = channel.parent
				thread = channel
			else:
				continue

			webhook = await self._webhook_for(guild, webhook_channel)
			if webhook is None:
				continue

			send_kwargs: dict[str, Any] = {"thread": thread} if thread is not None else {}
			try:
				if entry.message:
					text = SafeFormatter().format(entry.message, name=main_text, names=main_text, other=other_text)
					await webhook.send(content=text, **send_kwargs)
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
						await webhook.send(**payload, **send_kwargs)
					else:
						await webhook.send(content=str(payload), **send_kwargs)
				await self.client.api.server_utils.mark_nameday_sent(guild.id, day)
				sent_count += 1
			except discord.NotFound:
				self._webhooks.pop(webhook_channel.id, None)
				logger.warning(f"Nameday webhook vanished in guild {guild.id}")
			except discord.HTTPException as e:
				logger.warning(f"Failed to send daily nameday webhook in guild {guild.id}: {e}")
		return sent_count

	@tasks.loop(minutes=5)
	async def nameday_loop(self) -> None:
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
	await client.add_cog(Namedays(client))
