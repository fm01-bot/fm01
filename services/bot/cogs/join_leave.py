from __future__ import annotations

import datetime
import logging
from typing import TYPE_CHECKING

import discord
from args.channel import convert_to_custom_channel
from args.guild import Guild
from args.member import Member
from cogs.defense import Defense
from discord.ext import commands
from helpers.formatting import SafeFormatter

from api import AUTOROLE_SETTING, AutoRoles, GreetingConfig, GreetingKind, GreetingUpdate

if TYPE_CHECKING:
	from core import Bot
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings

logger = logging.getLogger(__name__)


def greeting_setting(
	settings: GuildSettings, api: ApiClient, kind: GreetingKind
) -> GuildSetting[GreetingConfig | None]:
	"""Register a guild's join or leave configuration, stored behind the API (usable without the cog loaded).

	Args:
		settings: The registry to add it to.
		api: The API client it loads through.
		kind: Join or leave messages.

	Returns:
		The setting. ``None`` for guilds that never configured it.
	"""

	async def load(guild_id: int) -> GreetingConfig | None:
		return await api.greetings.get(kind, guild_id)

	return settings.add_remote(kind, load, None)


def autorole_setting(settings: GuildSettings, api: ApiClient) -> GuildSetting[AutoRoles]:
	"""Register a guild's autoroles, stored behind the API (usable without the cog loaded).

	Args:
		settings: The registry to add it to.
		api: The API client it loads through.

	Returns:
		The setting. Empty for guilds without autoroles.
	"""
	return settings.add_remote(AUTOROLE_SETTING, api.autorole.get, None)


async def update_greeting(bot: Bot, kind: GreetingKind, guild_id: int, changes: GreetingUpdate) -> GreetingConfig:
	"""Change a guild's join or leave configuration and cache what the API stored.

	Args:
		bot: The bot.
		kind: Join or leave messages.
		guild_id: The guild.
		changes: The changes. ``None`` fields keep their value; a new configuration starts on.

	Returns:
		The stored configuration.
	"""
	config = await bot.api.greetings.update(kind, guild_id, changes)
	greeting_setting(bot.settings, bot.api, kind).remember(guild_id, config)
	return config


class JoinLeave(commands.Cog, name="JoinLeave"):
	def __init__(self, client: Bot):
		self.client = client
		self.join: GuildSetting[GreetingConfig | None] = greeting_setting(client.settings, client.api, "join")
		self.leave: GuildSetting[GreetingConfig | None] = greeting_setting(client.settings, client.api, "leave")
		self.autorole: GuildSetting[AutoRoles] = autorole_setting(client.settings, client.api)

	def format_message(
		self, template: str, member: discord.Member, channel: discord.abc.Messageable | None = None
	) -> str:
		try:
			member_arg = Member.from_member(member)
			guild_arg = Guild.from_guild(member.guild) if member.guild else None
			channel_arg = (
				convert_to_custom_channel(channel)
				if isinstance(channel, (discord.abc.GuildChannel, discord.Thread))
				else None
			)
			return SafeFormatter().format(
				template,
				member=member_arg,
				user=member_arg,
				author=member_arg,
				guild=guild_arg,
				server=guild_arg,
				channel=channel_arg,
				now=datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
				username=member.name,
				member_count=member.guild.member_count if member.guild else 1,
			)
		except Exception as e:  # noqa: BLE001
			logger.warning(f"Failed to format member event template '{template}': {e}")
			return template

	async def _greet(self, kind: GreetingKind, cfg: GreetingConfig | None, member: discord.Member) -> None:
		"""Sends the join or leave message for ``member``, if the guild has one configured and enabled."""
		if not cfg or not cfg.enabled or not cfg.channel_id or not cfg.message:
			return
		channel = member.guild.get_channel(cfg.channel_id)
		if not isinstance(channel, discord.abc.Messageable):
			return
		try:
			await channel.send(self.format_message(cfg.message, member, channel=channel))
		except discord.HTTPException:
			logger.debug(f"Failed to send {kind} message in {cfg.channel_id} for guild {member.guild.id}")

	async def _grant_autoroles(self, member: discord.Member, *, is_bot: bool = False) -> None:
		"""Gives ``member`` the guild's human or bot autoroles that still exist."""
		config = await self.autorole.get(member.guild.id)
		role_ids = config.bot_role_ids if is_bot else config.role_ids
		roles = [role for role in map(member.guild.get_role, role_ids) if role is not None]
		if not roles:
			return
		reason = await self.client.custom_response.get_message("autorole.reason", member.guild)
		try:
			await member.add_roles(*roles, reason=reason if isinstance(reason, str) else None)
		except discord.HTTPException:
			logger.debug(f"Failed to grant autoroles to {member.id} in guild {member.guild.id}")

	@commands.Cog.listener()
	async def on_member_join(self, member: discord.Member):
		if member.bot:
			await self._grant_autoroles(member, is_bot=True)
			return
		defense = self.client.get_cog("Defense")
		if isinstance(defense, Defense) and await defense.rejection(member):
			return
		if not member.pending:
			await self._grant_autoroles(member)
		await self._greet("join", await self.join.get(member.guild.id), member)

	@commands.Cog.listener()
	async def on_member_update(self, before: discord.Member, after: discord.Member):
		# Members in membership screening get their autoroles once they pass it, not on join.
		if before.pending and not after.pending and not after.bot:
			await self._grant_autoroles(after)

	@commands.Cog.listener()
	async def on_member_remove(self, member: discord.Member):
		if not member.bot:
			await self._greet("leave", await self.leave.get(member.guild.id), member)


async def setup(client: Bot):
	await client.add_cog(JoinLeave(client))
