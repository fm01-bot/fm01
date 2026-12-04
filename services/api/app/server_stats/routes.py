"""Internal and Dashboard routes for server statistics counter channels."""

from __future__ import annotations

from api import GuildServerStats, ServerStatsConfig, Snowflake
from fastapi import APIRouter

from app.auth import ManagedGuildId, Origin, State

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["server_stats"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/server-stats", tags=["server_stats"])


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
async def set_server_stats(guild_id: ManagedGuildId, body: ServerStatsConfig, state: State) -> ServerStatsConfig:
	"""Replace a guild's server stats channels."""
	return await state.server_stats.set(guild_id, body, origin=None)
