from __future__ import annotations

from typing import TYPE_CHECKING, Any

import discord
from cogs.join_leave import autorole_setting
from helpers.cli_parser import CLINode, CLIParseError

from api import MAX_AUTOROLES, AutoRoles

from .helpers import resolve_role

if TYPE_CHECKING:
	from core import Context


async def _current(ctx: Context) -> list[int]:
	assert ctx.guild is not None
	return (await autorole_setting(ctx.bot.settings, ctx.bot.api).get(ctx.guild.id)).role_ids


def _remember(ctx: Context, stored: AutoRoles) -> None:
	assert ctx.guild is not None
	autorole_setting(ctx.bot.settings, ctx.bot.api).remember(ctx.guild.id, stored)


def setup_autorole_subcommands(parent_node: CLINode) -> CLINode:
	autorole_node = parent_node.create_subcommand("autorole", description="Configure roles given to members who join.")

	add_node = autorole_node.create_subcommand(
		"add", description=f"Give a role to every member who joins (at most {MAX_AUTOROLES})."
	)
	add_node.add_argument("role", required=True, help="Role mention, ID, or name")

	async def autorole_add(ctx: Context, role: str | None = None, **kwargs: Any):
		assert ctx.guild is not None
		target = resolve_role(ctx.guild, role)
		if target is None:
			raise CLIParseError(f"Role `{role}` was not found.", add_node)
		current = await _current(ctx)
		if target.id in current:
			raise CLIParseError(f"@{target.name} is already an autorole.", add_node)
		if len(current) >= MAX_AUTOROLES:
			raise CLIParseError(f"A server can have at most {MAX_AUTOROLES} autoroles.", add_node)
		if not target.is_assignable():
			raise CLIParseError(
				f"The bot can't give @{target.name}: it is @everyone, managed by an integration, "
				"or not below the bot's top role.",
				add_node,
			)
		author = ctx.author
		if ctx.guild.owner_id != author.id and (
			not isinstance(author, discord.Member) or target.position >= author.top_role.position
		):
			raise CLIParseError("You can only add roles below your own top role.", add_node)

		_remember(ctx, await ctx.bot.api.autorole.add(ctx.guild.id, target.id))
		return await ctx.send(content=f"```ansi\n[+] Members who join now get @{target.name}\n```")

	add_node.callback = autorole_add

	remove_node = autorole_node.create_subcommand("remove", description="Stop giving a role to members who join.")
	remove_node.add_argument("role", required=True, help="Role mention, ID, or name")

	async def autorole_remove(ctx: Context, role: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and role is not None
		target = resolve_role(ctx.guild, role)
		raw = role.strip().removeprefix("<@&").removesuffix(">")
		# A deleted role can only be named by its ID.
		role_id = target.id if target else int(raw) if raw.isdigit() else None
		current = await _current(ctx)
		if role_id not in current:
			raise CLIParseError(f"`{role}` is not an autorole.", remove_node)

		_remember(ctx, await ctx.bot.api.autorole.remove(ctx.guild.id, role_id))
		return await ctx.send(content=f"```ansi\n[-] Members who join no longer get {role}\n```")

	remove_node.callback = autorole_remove

	list_node = autorole_node.create_subcommand("list", description="Show the roles members who join get.")

	async def autorole_list(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		current = await _current(ctx)
		if not current:
			return await ctx.send(content="```ansi\nNo autoroles are configured for this server.\n```")
		lines = [f"@{r.name}" if (r := ctx.guild.get_role(i)) else f"{i} (deleted)" for i in current]
		body = "\n".join(lines)
		return await ctx.send(
			content=f"```ansi\nAutoroles ({ctx.guild.name}, {len(current)}/{MAX_AUTOROLES})\n\n{body}\n```"
		)

	list_node.callback = autorole_list

	return autorole_node
