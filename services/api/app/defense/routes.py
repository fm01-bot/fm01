"""Server defense and role-based auto-nickname routes for the Internal API and Dashboard API."""

from __future__ import annotations

from api import AutoNickConfig, ServerDefenseConfig, Snowflake, VerificationMessage
from fastapi import APIRouter

from app.auth import CurrentSession, ManagedGuildId, Origin, State
from app.dashboard.access import KICK_MEMBERS, MANAGE_ROLES
from app.dashboard.roles import check_roles

__all__ = ("dashboard", "internal")

internal = APIRouter(prefix="/guilds/{guild_id}/settings", tags=["defense"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings", tags=["defense"])


@internal.get("/defense")
async def internal_get_defense(guild_id: Snowflake, state: State) -> ServerDefenseConfig:
	"""Get a guild's server defense configuration."""
	return await state.defense.get(guild_id)


@internal.put("/defense")
async def internal_set_defense(
	guild_id: Snowflake, body: ServerDefenseConfig, state: State, origin: Origin = None
) -> ServerDefenseConfig:
	"""Replace a guild's server defense configuration."""
	return await state.defense.set(guild_id, body, origin)


@internal.put("/defense/verification-message")
async def internal_set_verification_message(
	guild_id: Snowflake, body: VerificationMessage, state: State, origin: Origin = None
) -> ServerDefenseConfig:
	"""Record the verification panel message ID."""
	return await state.defense.set_verification_message(guild_id, body.message_id, origin)


@internal.get("/autonick")
async def internal_get_autonick(guild_id: Snowflake, state: State) -> AutoNickConfig:
	"""Get a guild's role-based auto-nickname rules."""
	return await state.defense.get_autonick(guild_id)


@internal.put("/autonick")
async def internal_set_autonick(
	guild_id: Snowflake, body: AutoNickConfig, state: State, origin: Origin = None
) -> AutoNickConfig:
	"""Replace a guild's role-based auto-nickname rules."""
	return await state.defense.set_autonick(guild_id, body, origin)


@dashboard.get("/defense")
async def get_defense(guild_id: ManagedGuildId, state: State) -> ServerDefenseConfig:
	"""Get a guild's server defense configuration."""
	return await state.defense.get(guild_id)


@dashboard.put("/defense")
async def set_defense(
	guild_id: ManagedGuildId, body: ServerDefenseConfig, state: State, session: CurrentSession
) -> ServerDefenseConfig:
	"""Replace a guild's server defense configuration.

	Enabling antialt or whitelist requires Kick Members; configuring a verification role requires Manage Roles
	and role hierarchy clearance.
	"""
	if body.antialt.enabled or body.whitelist.enabled:
		await state.access.require_manager(session, guild_id, KICK_MEMBERS)
	if body.verification.role_id is not None:
		await state.access.require_manager(session, guild_id, MANAGE_ROLES)
		await check_roles(state.discord, guild_id, session.user.id, [body.verification.role_id])
	return await state.defense.set(guild_id, body, origin=None)


@dashboard.get("/autonick")
async def get_autonick(guild_id: ManagedGuildId, state: State) -> AutoNickConfig:
	"""Get a guild's role-based auto-nickname rules."""
	return await state.defense.get_autonick(guild_id)


@dashboard.put("/autonick")
async def set_autonick(guild_id: ManagedGuildId, body: AutoNickConfig, state: State) -> AutoNickConfig:
	"""Replace a guild's role-based auto-nickname rules."""
	return await state.defense.set_autonick(guild_id, body, origin=None)
