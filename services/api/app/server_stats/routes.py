"""Internal and Dashboard routes for server statistics counter channels."""

from __future__ import annotations

import logging

from api import DashboardServerStatsConfig, GuildServerStats, ServerStatsConfig, Snowflake, StatsChannel
from fastapi import APIRouter

from app.auth import ManagedGuildId, Origin, State
from app.dashboard.resources import require_guild_channel
from app.errors import ApiError

__all__ = ("dashboard", "internal")

logger = logging.getLogger(__name__)

internal = APIRouter(tags=["server_stats"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/server-stats", tags=["server_stats"])

_DISCORD_VOICE_CHANNEL = 2
_DISCORD_CONNECT_PERMISSION = 1 << 20


@internal.get("/settings/server-stats")
async def internal_all_stats(state: State) -> list[GuildServerStats]:
	"""List every guild's server stats channels."""
	return await state.server_stats.all()


@internal.get("/guilds/{guild_id}/settings/server-stats")
async def internal_get_stats(guild_id: Snowflake, state: State) -> ServerStatsConfig:
	"""Get a guild's server stats channels."""
	return await state.server_stats.get(guild_id)


@internal.put("/guilds/{guild_id}/settings/server-stats")
async def internal_set_stats(
	guild_id: Snowflake, body: ServerStatsConfig, state: State, origin: Origin = None
) -> ServerStatsConfig:
	"""Replace a guild's server stats channels."""
	return await state.server_stats.set(guild_id, body, origin)


@dashboard.get("")
async def get_server_stats(guild_id: ManagedGuildId, state: State) -> ServerStatsConfig:
	"""Get a guild's server stats channels."""
	return await state.server_stats.get(guild_id)


@dashboard.put("")
async def set_server_stats(
	guild_id: ManagedGuildId, body: DashboardServerStatsConfig, state: State
) -> ServerStatsConfig:
	"""Replace a guild's server stats channels, creating locked voice channels for entries without ``channel_id``."""
	# A channel already in use isn't checked again: one deleted on Discord must not block saving the others.
	in_use = {entry.channel_id for entry in (await state.server_stats.get(guild_id)).channels}
	for entry in body.channels:
		if entry.channel_id is not None and entry.channel_id not in in_use:
			await require_guild_channel(
				state.discord, guild_id, entry.channel_id, allowed_types={_DISCORD_VOICE_CHANNEL}
			)
	resolved: list[StatsChannel] = []
	created_ids: list[int] = []
	try:
		for entry in body.channels:
			channel_id = entry.channel_id
			if channel_id is None:
				created = await state.discord.create_guild_channel(
					guild_id,
					{
						"name": entry.template.replace("{count}", "0")[:100],
						"type": _DISCORD_VOICE_CHANNEL,
						"permission_overwrites": [
							{
								"id": str(guild_id),
								"type": 0,
								"deny": str(_DISCORD_CONNECT_PERMISSION),
							}
						],
					},
				)
				channel_id = int(created["id"])
				created_ids.append(channel_id)
			resolved.append(StatsChannel(channel_id=channel_id, metric=entry.metric, template=entry.template))
		return await state.server_stats.set(guild_id, ServerStatsConfig(channels=resolved), origin=None)
	except Exception:
		for cid in created_ids:
			try:
				await state.discord.delete_channel(cid)
			except ApiError:
				logger.warning("Failed to clean up created stats channel %s in guild %s", cid, guild_id)
		raise
