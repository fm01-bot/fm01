"""Join and leave message routes for the Internal API and Dashboard API."""

from __future__ import annotations

from api import DashboardGreetingUpdate, GreetingConfig, GreetingKind, Snowflake
from fastapi import APIRouter

from app.auth import ManagedGuildId, State
from app.dashboard.resources import require_guild_channel

__all__ = ("dashboard", "internal")

internal = APIRouter(prefix="/guilds/{guild_id}/settings/greetings/{kind}", tags=["greetings"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/greetings", tags=["greetings"])


@internal.get("")
async def internal_greeting(guild_id: Snowflake, kind: GreetingKind, state: State) -> GreetingConfig | None:
	"""Get a guild's join or leave configuration. `null` if the guild never configured it.

	\f
	Args:
		guild_id: The guild.
		kind: Join or leave messages.
		state: The app state.

	Returns:
		The configuration, or ``None``.
	"""
	return await state.greetings.get(kind, guild_id)


@dashboard.get("/{kind}")
async def greeting_config(guild_id: ManagedGuildId, kind: GreetingKind, state: State) -> GreetingConfig:
	"""Get a guild's join or leave configuration. Disabled defaults if unconfigured."""
	return (await state.greetings.get(kind, guild_id)) or GreetingConfig(enabled=False)


@dashboard.patch("/{kind}")
async def patch_greeting_config(
	guild_id: ManagedGuildId, kind: GreetingKind, body: DashboardGreetingUpdate, state: State
) -> GreetingConfig:
	"""Change a guild's join or leave configuration."""
	if body.channel_id is not None:
		await require_guild_channel(state.discord, guild_id, body.channel_id)
	return await state.greetings.patch(kind, guild_id, body, origin=None)
