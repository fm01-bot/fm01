"""Log configuration routes for the Internal API and Dashboard API."""

from __future__ import annotations

from api import (
	LOG_MODULES,
	ErrorCode,
	GuildLogConfig,
	LogConfig,
	LogConfigUpdate,
	LogEventChannelUpdate,
	LogModulesUpdate,
	Snowflake,
)
from fastapi import APIRouter, Response

from app.auth import ManagedGuildId, Origin, State
from app.dashboard.resources import require_guild_channel
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["log"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/log", tags=["log"])


@internal.get("/settings/log")
async def all_log_configs(state: State) -> list[GuildLogConfig]:
	"""List every guild's log configuration.

	\f
	Args:
		state: The app state.

	Returns:
		The configurations of every guild that configured logging.
	"""
	return await state.log.all()


@internal.get("/guilds/{guild_id}/settings/log")
async def internal_log_config(guild_id: Snowflake, state: State) -> LogConfig | None:
	"""Get a guild's log configuration. `null` if the guild never configured logging.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The configuration, or ``None``.
	"""
	return await state.log.get(guild_id)


@internal.put("/guilds/{guild_id}/settings/log")
async def internal_set_log_config(
	guild_id: Snowflake, body: LogConfig, state: State, origin: Origin = None
) -> LogConfig:
	"""Replace a guild's log configuration.

	\f
	Args:
		guild_id: The guild.
		body: The configuration.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored configuration.
	"""
	return await state.log.set(guild_id, body, origin)


@internal.delete("/guilds/{guild_id}/settings/log", status_code=204)
async def internal_delete_log_config(guild_id: Snowflake, state: State, origin: Origin = None) -> Response:
	"""Remove a guild's log configuration.

	\f
	Args:
		guild_id: The guild.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		An empty response.
	"""
	await state.log.delete(guild_id, origin)
	return Response(status_code=204)


@dashboard.get("/config")
async def log_config(guild_id: ManagedGuildId, state: State) -> LogConfig:
	"""Get a guild's log configuration. Disabled defaults if logging is not configured."""
	return (await state.log.get(guild_id)) or LogConfig(enabled=False)


@dashboard.patch("/config")
async def patch_log_config(guild_id: ManagedGuildId, body: LogConfigUpdate, state: State) -> LogConfig:
	"""Update scalar log settings (enabled, default channel, webhook URL, excluded channels)."""
	if body.channel_id is not None:
		await require_guild_channel(state.discord, guild_id, body.channel_id)
	if body.excluded_channels is not None:
		for channel_id in dict.fromkeys(body.excluded_channels):
			await require_guild_channel(state.discord, guild_id, channel_id)
	return await state.log.patch_config(guild_id, body, origin=None)


@dashboard.delete("/config", status_code=204)
async def delete_log_config(guild_id: ManagedGuildId, state: State) -> Response:
	"""Remove a guild's log configuration."""
	await state.log.delete(guild_id, origin=None)
	return Response(status_code=204)


@dashboard.patch("/modules")
async def patch_log_modules(guild_id: ManagedGuildId, body: LogModulesUpdate, state: State) -> LogConfig:
	"""Enable or disable log event modules."""
	return await state.log.patch_modules(guild_id, body, origin=None)


@dashboard.put("/channels/{event}")
async def set_log_event_channel(
	guild_id: ManagedGuildId, event: str, body: LogEventChannelUpdate, state: State
) -> LogConfig:
	"""Set or clear a per-event log channel override."""
	if event not in LOG_MODULES:
		raise ApiError(ErrorCode.INVALID_REQUEST, f"unknown log event: {event}")
	if body.channel_id is not None:
		await require_guild_channel(state.discord, guild_id, body.channel_id)
	return await state.log.set_event_channel(guild_id, event, body.channel_id, origin=None)
