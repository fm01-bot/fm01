"""Reaction role routes for the Internal API and the Dashboard API."""

from __future__ import annotations

from api import ErrorCode, GuildReactionRoles, PanelMessage, PanelName, ReactionRolePanel, Snowflake
from fastapi import APIRouter, Response

from app.auth import CurrentSession, ManagedGuildId, Origin, RoleManagedGuildId, State
from app.errors import ApiError
from app.state import AppState

__all__ = ("dashboard", "internal")

GUILD_TEXT = 0
"""Discord's channel type for a plain text channel, the only kind a panel can be posted in."""

internal = APIRouter(tags=["reaction_roles"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/reaction-roles", tags=["reaction_roles"])


@internal.get("/settings/reaction-roles")
async def all_reaction_roles(state: State) -> list[GuildReactionRoles]:
	"""List the panels of every guild that has any.

	\f
	Args:
		state: The app state.
	"""
	return await state.reaction_roles.all()


@internal.get("/guilds/{guild_id}/settings/reaction-roles")
async def internal_panels(guild_id: Snowflake, state: State) -> list[ReactionRolePanel]:
	"""List a guild's panels, by name.

	\f
	Args:
		guild_id: The guild.
		state: The app state.
	"""
	return await state.reaction_roles.panels(guild_id)


@internal.post("/guilds/{guild_id}/settings/reaction-roles", status_code=201)
async def internal_create_panel(
	guild_id: Snowflake, body: ReactionRolePanel, state: State, origin: Origin = None
) -> ReactionRolePanel:
	"""Add a panel to a guild. The bot checks the roles itself, against the member who asked.

	\f
	Args:
		guild_id: The guild.
		body: The panel.
		state: The app state.
		origin: The calling bot instance.
	"""
	return await state.reaction_roles.create(guild_id, body, origin)


@internal.put("/guilds/{guild_id}/settings/reaction-roles/{name}")
async def internal_replace_panel(
	guild_id: Snowflake, name: PanelName, body: ReactionRolePanel, state: State, origin: Origin = None
) -> ReactionRolePanel:
	"""Replace a panel's configuration, possibly renaming it. Its kind can't change.

	\f
	Args:
		guild_id: The guild.
		name: The panel's current name.
		body: The new configuration.
		state: The app state.
		origin: The calling bot instance.
	"""
	return await state.reaction_roles.replace(guild_id, name, body, origin)


@internal.delete("/guilds/{guild_id}/settings/reaction-roles/{name}", status_code=204)
async def internal_delete_panel(guild_id: Snowflake, name: PanelName, state: State, origin: Origin = None) -> Response:
	"""Remove a panel. The bot deletes its message.

	\f
	Args:
		guild_id: The guild.
		name: The panel.
		state: The app state.
		origin: The calling bot instance.
	"""
	await state.reaction_roles.delete(guild_id, name, origin)
	return Response(status_code=204)


@internal.put("/guilds/{guild_id}/settings/reaction-roles/{name}/message")
async def internal_set_panel_message(
	guild_id: Snowflake, name: PanelName, body: PanelMessage, state: State, origin: Origin = None
) -> ReactionRolePanel:
	"""Record the panel message the bot posted. `null` fields record that it removed it.

	\f
	Args:
		guild_id: The guild.
		name: The panel.
		body: The message.
		state: The app state.
		origin: The calling bot instance.
	"""
	return await state.reaction_roles.set_message(guild_id, name, body, origin)


async def _check_panel(state: AppState, guild_id: int, user_id: int, panel: ReactionRolePanel) -> None:
	"""Check a panel's channel, emojis and roles against Discord.

	A role is allowed only if it is a plain role of the guild (not ``@everyone``, not managed by an integration) below
	the bot's top role, and below the caller's top role unless the caller owns the guild: otherwise a panel would hand
	out roles its author couldn't.

	Args:
		state: The app state.
		guild_id: The guild.
		user_id: The dashboard user writing the panel.
		panel: The panel.

	Raises:
		ApiError: ``invalid_channel``, ``invalid_emoji`` or ``invalid_role``.
	"""
	channel = await state.discord.guild_channel(guild_id, panel.channel_id)
	if channel is None or channel.get("type") != GUILD_TEXT:
		raise ApiError(ErrorCode.INVALID_CHANNEL, "the channel is not a text channel in this guild")
	for option in panel.options:
		emoji = option.emoji
		if emoji is not None and emoji.isdigit() and await state.discord.guild_emoji(guild_id, int(emoji)) is None:
			raise ApiError(ErrorCode.INVALID_EMOJI, "the emoji is not a custom emoji of this guild")

	guild = await state.discord.guild(guild_id)
	if guild is None:
		raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
	roles = {int(role["id"]): role for role in guild.get("roles", [])}

	async def top_position(member_id: int) -> float:
		member = await state.discord.guild_member(guild_id, member_id)
		if member is None:
			return 0
		return max((roles[int(r)]["position"] for r in member.get("roles", []) if int(r) in roles), default=0)

	limit = await top_position(await state.discord.bot_user_id())
	if int(guild.get("owner_id", 0)) != user_id:
		limit = min(limit, await top_position(user_id))
	for option in panel.options:
		role = roles.get(option.role_id)
		if role is None or option.role_id == guild_id or role.get("managed") or role["position"] >= limit:
			raise ApiError(ErrorCode.INVALID_ROLE, f"role {option.role_id} can't be handed out by this panel")


@dashboard.get("")
async def panels(guild_id: ManagedGuildId, state: State) -> list[ReactionRolePanel]:
	"""List a guild's panels, by name.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.
	"""
	return await state.reaction_roles.panels(guild_id)


@dashboard.post("", status_code=201)
async def create_panel(
	guild_id: RoleManagedGuildId, body: ReactionRolePanel, state: State, session: CurrentSession
) -> ReactionRolePanel:
	"""Add a panel. A guild can have at most 10. The bot posts it in its channel.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		body: The panel. Its channel must be a text channel in the guild, custom emojis the guild's, and every role
			one the caller and the bot can manage.
		state: The app state.
		session: The caller's session.

	Raises:
		ApiError: ``invalid_channel``, ``invalid_emoji``, ``invalid_role``, ``reaction_role_limit`` or
			``reaction_role_name_taken``.
	"""
	await _check_panel(state, guild_id, session.user.id, body)
	return await state.reaction_roles.create(guild_id, body, origin=None)


@dashboard.put("/{name}")
async def replace_panel(
	guild_id: RoleManagedGuildId, name: PanelName, body: ReactionRolePanel, state: State, session: CurrentSession
) -> ReactionRolePanel:
	"""Replace a panel's configuration, possibly renaming it. Its kind can't change. The bot updates its message.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		name: The panel's current name.
		body: The new configuration, checked like on create.
		state: The app state.
		session: The caller's session.

	Raises:
		ApiError: ``not_found``, ``invalid_request`` (another kind), ``invalid_channel``, ``invalid_emoji``,
			``invalid_role`` or ``reaction_role_name_taken``.
	"""
	await _check_panel(state, guild_id, session.user.id, body)
	return await state.reaction_roles.replace(guild_id, name, body, origin=None)


@dashboard.delete("/{name}", status_code=204)
async def delete_panel(guild_id: RoleManagedGuildId, name: PanelName, state: State) -> Response:
	"""Remove a panel. The bot deletes its message.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		name: The panel.
		state: The app state.

	Raises:
		ApiError: ``not_found`` if the guild has no such panel.
	"""
	await state.reaction_roles.delete(guild_id, name, origin=None)
	return Response(status_code=204)
