"""The rule for which roles a dashboard user may have the bot hand out."""

from __future__ import annotations

from collections.abc import Iterable

from api import ErrorCode

from app.dashboard.discord import DiscordClient
from app.errors import ApiError

__all__ = ("check_roles",)


async def check_roles(discord: DiscordClient, guild_id: int, user_id: int, role_ids: Iterable[int]) -> None:
	"""Check that the bot may hand out each role on the user's behalf.

	A role is allowed only if it is a plain role of the guild (not ``@everyone``, not managed by an integration) below
	the bot's top role, and below the user's top role unless the user owns the guild: otherwise a setting would hand
	out roles its author couldn't.

	Args:
		discord: The Discord client.
		guild_id: The guild.
		user_id: The dashboard user writing the setting.
		role_ids: The roles.

	Raises:
		ApiError: ``invalid_role``, or ``not_found`` if the bot isn't in the guild.
	"""
	guild = await discord.guild(guild_id)
	if guild is None:
		raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
	roles = {int(role["id"]): role for role in guild.get("roles", [])}

	async def top_position(member_id: int) -> float:
		member = await discord.guild_member(guild_id, member_id)
		if member is None:
			return 0
		return max((roles[int(r)]["position"] for r in member.get("roles", []) if int(r) in roles), default=0)

	limit = await top_position(await discord.bot_user_id())
	if int(guild.get("owner_id", 0)) != user_id:
		limit = min(limit, await top_position(user_id))
	for role_id in role_ids:
		role = roles.get(role_id)
		if role is None or role_id == guild_id or role.get("managed") or role["position"] >= limit:
			raise ApiError(ErrorCode.INVALID_ROLE, f"role {role_id} can't be handed out by the bot for you")
