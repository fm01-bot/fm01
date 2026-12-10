"""Leveling routes for the Internal API and the Dashboard API: XP, levels, configuration, role rewards and overrides."""

from __future__ import annotations

from typing import Annotated, Literal

from api import (
	Leaderboard,
	LevelConfig,
	LevelConfigUpdate,
	LevelOverride,
	LevelOverrides,
	LevelOverrideUpdate,
	LevelReward,
	MemberLevel,
	Snowflake,
	UserIds,
	XpAward,
	XpResult,
)
from fastapi import APIRouter, Query, Response

from app.auth import CurrentSession, ManagedGuildId, Origin, RoleManagedGuildId, State
from app.dashboard.resources import require_guild_channel, require_guild_roles
from app.dashboard.roles import check_roles

__all__ = ("dashboard", "internal")

internal = APIRouter(prefix="/guilds/{guild_id}", tags=["leveling"])
dashboard = APIRouter(prefix="/guilds/{guild_id}", tags=["leveling"])


@internal.get("/settings/leveling")
async def internal_level_config(guild_id: Snowflake, state: State) -> LevelConfig:
	"""Get a guild's leveling configuration. The defaults if the guild never configured leveling.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The configuration.
	"""
	return await state.levels.config(guild_id)


@internal.patch("/settings/leveling")
async def internal_update_level_config(
	guild_id: Snowflake, body: LevelConfigUpdate, state: State, origin: Origin = None
) -> LevelConfig:
	"""Change a guild's leveling configuration. Fields left out keep their value; `null` clears the channel or message.

	\f
	Args:
		guild_id: The guild.
		body: The changes.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored configuration.
	"""
	return await state.levels.update_config(guild_id, body, origin)


@internal.get("/settings/leveling/rewards")
async def internal_level_rewards(guild_id: Snowflake, state: State) -> list[LevelReward]:
	"""List a guild's role rewards, lowest level first.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The rewards.
	"""
	return await state.levels.rewards(guild_id)


@internal.post("/settings/leveling/rewards", status_code=204)
async def internal_add_level_reward(
	guild_id: Snowflake, body: LevelReward, state: State, origin: Origin = None
) -> Response:
	"""Add a role reward. Adding one that exists does nothing.

	\f
	Args:
		guild_id: The guild.
		body: The reward.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		An empty response.
	"""
	await state.levels.add_reward(guild_id, body, origin)
	return Response(status_code=204)


@internal.delete("/settings/leveling/rewards/{level}", status_code=204)
async def internal_remove_level_rewards(
	guild_id: Snowflake,
	level: int,
	state: State,
	role_id: Annotated[Snowflake | None, Query()] = None,
	origin: Origin = None,
) -> Response:
	"""Remove a level's role rewards: one role's, or every one.

	\f
	Args:
		guild_id: The guild.
		level: The level.
		state: The app state.
		role_id: Only this role's reward.
		origin: The calling bot instance.

	Returns:
		An empty response.
	"""
	await state.levels.remove_rewards(guild_id, level, role_id, origin)
	return Response(status_code=204)


@internal.get("/settings/leveling/overrides")
async def internal_level_overrides(guild_id: Snowflake, state: State) -> LevelOverrides:
	"""List a guild's channel and role XP overrides.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The overrides.
	"""
	return await state.levels.overrides(guild_id)


@internal.patch("/settings/leveling/overrides/{kind}/{target_id}")
async def internal_update_level_override(
	guild_id: Snowflake,
	kind: Literal["channel", "role"],
	target_id: Snowflake,
	body: LevelOverrideUpdate,
	state: State,
	origin: Origin = None,
) -> LevelOverride:
	"""Change a channel's or role's XP override. `null` fields keep their value.

	\f
	Args:
		guild_id: The guild.
		kind: A channel or a role override.
		target_id: The channel or role.
		body: The changes.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored override.
	"""
	return await state.levels.update_override(guild_id, kind, target_id, body, origin)


@internal.post("/levels/{user_id}/xp")
async def internal_award_xp(guild_id: Snowflake, user_id: Snowflake, body: XpAward, state: State) -> XpResult:
	"""Give a member XP and update their level.

	\f
	Args:
		guild_id: The guild.
		user_id: The member.
		body: The XP.
		state: The app state.

	Returns:
		The member's new XP and level, and the level they had before.
	"""
	return await state.levels.award(guild_id, user_id, body.amount)


@internal.post("/levels/lookup")
async def internal_member_levels(guild_id: Snowflake, body: UserIds, state: State) -> list[MemberLevel]:
	"""Get several members' XP and level, without ranks. Members without XP are left out.

	\f
	Args:
		guild_id: The guild.
		body: The members.
		state: The app state.

	Returns:
		The levels.
	"""
	return await state.levels.members(guild_id, body.user_ids)


@internal.get("/levels/leaderboard")
async def internal_level_leaderboard(
	guild_id: Snowflake,
	state: State,
	offset: Annotated[int, Query(ge=0)] = 0,
	limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> Leaderboard:
	"""List one page of a guild's members by XP, most first.

	\f
	Args:
		guild_id: The guild.
		state: The app state.
		offset: How many members to skip.
		limit: The most members to return.

	Returns:
		The page, and how many members have XP.
	"""
	return await state.levels.leaderboard(guild_id, offset, limit)


@internal.get("/levels/{user_id}")
async def internal_member_level(guild_id: Snowflake, user_id: Snowflake, state: State) -> MemberLevel:
	"""Get a member's XP, level and rank. All zero, without a rank, if they have no XP.

	\f
	Args:
		guild_id: The guild.
		user_id: The member.
		state: The app state.

	Returns:
		The member's level.
	"""
	return await state.levels.member(guild_id, user_id)


@dashboard.get("/settings/levels/config")
async def level_config(guild_id: ManagedGuildId, state: State) -> LevelConfig:
	"""Get a guild's leveling configuration.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The configuration.
	"""
	return await state.levels.config(guild_id)


@dashboard.patch("/settings/levels/config")
async def update_level_config(guild_id: ManagedGuildId, body: LevelConfigUpdate, state: State) -> LevelConfig:
	"""Change a guild's leveling configuration. Fields left out keep their value; `null` clears channel or message.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		body: The changes.
		state: The app state.

	Returns:
		The stored configuration.

	Raises:
		ApiError: ``invalid_channel`` if ``message_channel_id`` isn't in the guild; ``invalid_request`` if ``min_xp``
			would exceed ``max_xp``.
	"""
	if body.message_channel_id is not None:
		await require_guild_channel(state.discord, guild_id, body.message_channel_id)
	return await state.levels.update_config(guild_id, body, origin=None)


@dashboard.get("/settings/levels/rewards")
async def level_rewards(guild_id: ManagedGuildId, state: State) -> list[LevelReward]:
	"""List a guild's role rewards, lowest level first.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The rewards.
	"""
	return await state.levels.rewards(guild_id)


@dashboard.post("/settings/levels/rewards", status_code=204)
async def add_level_reward(
	guild_id: RoleManagedGuildId, body: LevelReward, state: State, session: CurrentSession
) -> Response:
	"""Add a role reward. Adding one that exists does nothing.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		body: The reward.
		state: The app state.
		session: The caller's session.

	Returns:
		An empty response.

	Raises:
		ApiError: ``invalid_role`` if the role cannot be handed out by the bot for the caller.
	"""
	await check_roles(state.discord, guild_id, session.user.id, [body.role_id])
	await state.levels.add_reward(guild_id, body, origin=None)
	return Response(status_code=204)


@dashboard.delete("/settings/levels/rewards/{level}", status_code=204)
async def remove_level_rewards(
	guild_id: RoleManagedGuildId,
	level: int,
	state: State,
	role_id: Annotated[Snowflake | None, Query()] = None,
) -> Response:
	"""Remove a level's role rewards: one role's, or every one.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		level: The level.
		state: The app state.
		role_id: Only this role's reward.

	Returns:
		An empty response.
	"""
	await state.levels.remove_rewards(guild_id, level, role_id, origin=None)
	return Response(status_code=204)


@dashboard.get("/settings/levels/overrides")
async def level_overrides(guild_id: ManagedGuildId, state: State) -> LevelOverrides:
	"""List a guild's channel and role XP overrides.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The overrides.
	"""
	return await state.levels.overrides(guild_id)


@dashboard.patch("/settings/levels/overrides/{kind}/{target_id}")
async def update_level_override(
	guild_id: ManagedGuildId,
	kind: Literal["channel", "role"],
	target_id: Snowflake,
	body: LevelOverrideUpdate,
	state: State,
) -> LevelOverride:
	"""Change a channel's or role's XP override. `null` fields keep their value.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		kind: A channel or a role override.
		target_id: The channel or role.
		body: The changes.
		state: The app state.

	Returns:
		The stored override.

	Raises:
		ApiError: ``invalid_channel`` or ``invalid_role`` if the target does not belong to the guild.
	"""
	if kind == "channel":
		await require_guild_channel(state.discord, guild_id, target_id)
	else:
		await require_guild_roles(state.discord, guild_id, [target_id])
	return await state.levels.update_override(guild_id, kind, target_id, body, origin=None)


@dashboard.get("/levels/leaderboard")
async def level_leaderboard(
	guild_id: ManagedGuildId,
	state: State,
	offset: Annotated[int, Query(ge=0)] = 0,
	limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> Leaderboard:
	"""List one page of a guild's members by XP, most first.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.
		offset: How many members to skip.
		limit: The most members to return.

	Returns:
		The page, and how many members have XP.
	"""
	return await state.levels.leaderboard(guild_id, offset, limit)
