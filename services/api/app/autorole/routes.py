"""Autorole routes for the Internal API and the Dashboard API."""

from __future__ import annotations

from api import AutoRoles, Snowflake
from fastapi import APIRouter

from app.auth import CurrentSession, ManagedGuildId, RoleManagedGuildId, State
from app.dashboard.roles import check_roles

__all__ = ("dashboard", "internal")

internal = APIRouter(prefix="/guilds/{guild_id}/settings/autorole", tags=["autorole"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/autorole", tags=["autorole"])


@internal.get("")
async def internal_autoroles(guild_id: Snowflake, state: State) -> AutoRoles:
	"""Get the roles a guild grants members who join. Empty if it has none.

	\f
	Args:
		guild_id: The guild.
		state: The app state.
	"""
	return await state.autoroles.get(guild_id)


@dashboard.get("")
async def autoroles(guild_id: ManagedGuildId, state: State) -> AutoRoles:
	"""Get the roles a guild grants members who join. Empty if it has none.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.
	"""
	return await state.autoroles.get(guild_id)


@dashboard.put("")
async def set_autoroles(
	guild_id: RoleManagedGuildId, body: AutoRoles, state: State, session: CurrentSession
) -> AutoRoles:
	"""Replace a guild's autoroles. An empty list removes them.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		body: The new autoroles, at most 10. Every role must be one the caller and the bot can manage.
		state: The app state.
		session: The caller's session.

	Raises:
		ApiError: ``invalid_role``.
	"""
	await check_roles(state.discord, guild_id, session.user.id, [*body.role_ids, *body.bot_role_ids])
	return await state.autoroles.set(guild_id, body, origin=None)
