"""Server defense and role-based auto-nickname routes for the Internal API and Dashboard API."""

from __future__ import annotations

from api import AutoNickConfig, ErrorCode, GuildServerDefense, ServerDefenseConfig, Snowflake, VerificationMessage
from fastapi import APIRouter

from app.auth import CurrentSession, ManagedGuildId, Origin, State
from app.dashboard.access import KICK_MEMBERS, MANAGE_NICKNAMES, MANAGE_ROLES
from app.dashboard.resources import require_guild_channel
from app.dashboard.roles import check_roles
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["defense"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings", tags=["defense"])


@internal.get("/settings/defense")
async def internal_all_defense(state: State) -> list[GuildServerDefense]:
	"""List every guild's server defense configuration."""
	return await state.defense.all()


@internal.get("/guilds/{guild_id}/settings/defense")
async def internal_get_defense(guild_id: Snowflake, state: State) -> ServerDefenseConfig:
	"""Get a guild's server defense configuration."""
	return await state.defense.get(guild_id)


@internal.put("/guilds/{guild_id}/settings/defense")
async def internal_set_defense(
	guild_id: Snowflake, body: ServerDefenseConfig, state: State, origin: Origin = None
) -> ServerDefenseConfig:
	"""Replace a guild's server defense configuration."""
	return await state.defense.set(guild_id, body, origin)


@internal.put("/guilds/{guild_id}/settings/defense/verification-message")
async def internal_set_verification_message(
	guild_id: Snowflake, body: VerificationMessage, state: State, origin: Origin = None
) -> ServerDefenseConfig:
	"""Record the verification panel message location."""
	return await state.defense.set_verification_message(guild_id, body.channel_id, body.message_id, origin)


@internal.get("/guilds/{guild_id}/settings/autonick")
async def internal_get_autonick(guild_id: Snowflake, state: State) -> AutoNickConfig:
	"""Get a guild's role-based auto-nickname rules."""
	return await state.defense.get_autonick(guild_id)


@internal.put("/guilds/{guild_id}/settings/autonick")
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

	Changing antialt or whitelist requires Kick Members; changing verification requires Manage Roles and role
	hierarchy clearance for the configured role. Sections sent back unchanged need neither.
	"""
	existing = await state.defense.get(guild_id)
	if body.antialt != existing.antialt or body.whitelist != existing.whitelist:
		await state.access.require_manager(session, guild_id, KICK_MEMBERS)
	if body.verification != existing.verification:
		await state.access.require_manager(session, guild_id, MANAGE_ROLES)
		if body.verification.role_id is not None:
			await check_roles(state.discord, guild_id, session.user.id, [body.verification.role_id])
		if (
			body.verification.channel_id is not None
			and body.verification.channel_id != existing.verification.channel_id
		):
			await require_guild_channel(state.discord, guild_id, body.verification.channel_id, allowed_types=(0,))
	return await state.defense.set(guild_id, body, origin=None)


@dashboard.get("/autonick")
async def get_autonick(guild_id: ManagedGuildId, state: State) -> AutoNickConfig:
	"""Get a guild's role-based auto-nickname rules."""
	return await state.defense.get_autonick(guild_id)


@dashboard.put("/autonick")
async def set_autonick(
	guild_id: ManagedGuildId, body: AutoNickConfig, state: State, session: CurrentSession
) -> AutoNickConfig:
	"""Replace a guild's role-based auto-nickname rules (requires Manage Nicknames and valid guild roles)."""
	await state.access.require_manager(session, guild_id, MANAGE_NICKNAMES)
	if body.rules:
		guild = await state.discord.guild(guild_id)
		if guild is None:
			raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
		valid_role_ids = {int(role["id"]) for role in guild.get("roles", [])}
		for rule in body.rules:
			if rule.role_id not in valid_role_ids:
				raise ApiError(ErrorCode.INVALID_ROLE, f"role {rule.role_id} does not exist in guild {guild_id}")
	return await state.defense.set_autonick(guild_id, body, origin=None)
