from __future__ import annotations

from logging import getLogger
from typing import TYPE_CHECKING, Any

import discord
from discord.ext import commands

if TYPE_CHECKING:
	from core import Bot

logger = getLogger(__name__)


def format_channel(channel: discord.abc.GuildChannel) -> dict[str, Any]:
	return {
		"id": channel.id,
		"name": channel.name,
		"type": str(channel.type),
		"position": getattr(channel, "position", 0),
		"parent_id": getattr(channel, "category_id", None),
	}


def format_role(role: discord.Role) -> dict[str, Any]:
	return {
		"id": role.id,
		"name": role.name,
		"color": role.color.value,
		"position": role.position,
		"permissions": role.permissions.value,
		"managed": role.managed,
		"mentionable": role.mentionable,
	}


def format_guild(guild: discord.Guild) -> dict[str, Any]:
	raw_mfa = guild.mfa_level
	mfa_level = raw_mfa if isinstance(raw_mfa, int) else int(raw_mfa.value)
	return {
		"id": guild.id,
		"name": guild.name,
		"icon": guild.icon.url if guild.icon else None,
		"owner_id": guild.owner_id,
		"member_count": guild.member_count,
		"shard_id": guild.shard_id,
		"mfa_level": mfa_level,
		"preferred_locale": str(guild.preferred_locale),
	}


class StateSync(commands.Cog, name="StateSync"):
	"""Synchronizes minimal guild, channel, and role state projections to the StateStore."""

	def __init__(self, client: Bot) -> None:
		self.client = client

	async def _sync_channels(self, guild: discord.Guild) -> None:
		"""Mirrors the guild's channels into the state store."""
		await self.client.state_store.set_channels(guild.id, [format_channel(c) for c in guild.channels])

	async def _sync_roles(self, guild: discord.Guild) -> None:
		"""Mirrors the guild's roles into the state store."""
		await self.client.state_store.set_roles(guild.id, [format_role(r) for r in guild.roles])

	async def _sync_guild(self, guild: discord.Guild) -> None:
		try:
			await self.client.state_store.set_guild(guild.id, format_guild(guild))
			await self._sync_channels(guild)
			await self._sync_roles(guild)
			await self.client.state_store.add_bot_guild(guild.id)
		except Exception:
			logger.exception(f"Failed to sync state projection for guild {guild.id}")

	@commands.Cog.listener()
	async def on_ready(self) -> None:
		logger.info(f"Syncing state projections for {len(self.client.guilds)} guilds...")
		for guild in self.client.guilds:
			await self._sync_guild(guild)
		logger.info("State projections synchronized.")

	@commands.Cog.listener()
	async def on_guild_join(self, guild: discord.Guild) -> None:
		# Before the sync, which makes the dashboard open the guild: it has to know about the setup by then.
		try:
			await self.client.api.settings.start_first_setup(guild.id)
		except Exception:
			logger.exception(f"Failed to start the first setup of guild {guild.id}")
		await self._sync_guild(guild)

	@commands.Cog.listener()
	async def on_guild_update(self, _before: discord.Guild, after: discord.Guild) -> None:
		await self._sync_guild(after)

	@commands.Cog.listener()
	async def on_guild_remove(self, guild: discord.Guild) -> None:
		try:
			await self.client.state_store.remove_guild(guild.id)
		except Exception:
			logger.exception(f"Failed to remove state projection for guild {guild.id}")

	@commands.Cog.listener()
	async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
		await self._sync_channels(channel.guild)

	@commands.Cog.listener()
	async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
		await self._sync_channels(channel.guild)

	@commands.Cog.listener()
	async def on_guild_channel_update(self, _before: discord.abc.GuildChannel, after: discord.abc.GuildChannel) -> None:
		await self._sync_channels(after.guild)

	@commands.Cog.listener()
	async def on_guild_role_create(self, role: discord.Role) -> None:
		await self._sync_roles(role.guild)

	@commands.Cog.listener()
	async def on_guild_role_delete(self, role: discord.Role) -> None:
		await self._sync_roles(role.guild)

	@commands.Cog.listener()
	async def on_guild_role_update(self, _before: discord.Role, after: discord.Role) -> None:
		await self._sync_roles(after.guild)


async def setup(client: Bot) -> None:
	await client.add_cog(StateSync(client))
