from __future__ import annotations

from typing import TYPE_CHECKING, Any

import discord
from cogs.join_leave import autorole_setting
from helpers.cli_parser import CLINode, CLIParseError

from api import MAX_AUTOROLES, AutoRoles

from .helpers import resolve_role

if TYPE_CHECKING:
	from core import Context


async def _current(ctx: Context) -> AutoRoles:
	assert ctx.guild is not None
	return await autorole_setting(ctx.bot.settings, ctx.bot.api).get(ctx.guild.id)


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
		current = (await _current(ctx)).role_ids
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
		current = (await _current(ctx)).role_ids
		if role_id not in current:
			raise CLIParseError(f"`{role}` is not an autorole.", remove_node)

		_remember(ctx, await ctx.bot.api.autorole.remove(ctx.guild.id, role_id))
		return await ctx.send(content=f"```ansi\n[-] Members who join no longer get {role}\n```")

	remove_node.callback = autorole_remove

	list_node = autorole_node.create_subcommand("list", description="Show the roles members who join get.")

	async def autorole_list(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		stored = await _current(ctx)
		current = stored.role_ids
		bot_current = stored.bot_role_ids
		if not current and not bot_current:
			return await ctx.send(content="```ansi\nNo autoroles are configured for this server.\n```")
		lines = [f"@{r.name}" if (r := ctx.guild.get_role(i)) else f"{i} (deleted)" for i in current]
		bot_lines = [f"@{r.name}" if (r := ctx.guild.get_role(i)) else f"{i} (deleted)" for i in bot_current]
		sections = []
		if lines:
			sections.append(f"Members ({len(current)}/{MAX_AUTOROLES}):\n" + "\n".join(lines))
		if bot_lines:
			sections.append(f"Bots ({len(bot_current)}/{MAX_AUTOROLES}):\n" + "\n".join(bot_lines))
		body = "\n\n".join(sections)
		return await ctx.send(content=f"```ansi\nAutoroles ({ctx.guild.name})\n\n{body}\n```")

	list_node.callback = autorole_list

	bot_node = autorole_node.create_subcommand("bot", description="Configure roles given to bots that join.")
	bot_add_node = bot_node.create_subcommand("add", description="Give a role to bots that join.")
	bot_add_node.add_argument("role", required=True, help="Role mention, ID, or name")

	async def bot_autorole_add(ctx: Context, role: str | None = None, **kwargs: Any):
		assert ctx.guild is not None
		target = resolve_role(ctx.guild, role)
		if target is None:
			raise CLIParseError(f"Role `{role}` was not found.", bot_add_node)
		current = (await _current(ctx)).bot_role_ids
		if target.id in current:
			raise CLIParseError(f"@{target.name} is already a bot autorole.", bot_add_node)
		if len(current) >= MAX_AUTOROLES:
			raise CLIParseError(f"A server can have at most {MAX_AUTOROLES} bot autoroles.", bot_add_node)
		if not target.is_assignable():
			raise CLIParseError(
				f"The bot can't give @{target.name}: it is @everyone, managed by an integration, "
				"or not below the bot's top role.",
				bot_add_node,
			)
		author = ctx.author
		if ctx.guild.owner_id != author.id and (
			not isinstance(author, discord.Member) or target.position >= author.top_role.position
		):
			raise CLIParseError("You can only add roles below your own top role.", bot_add_node)
		_remember(ctx, await ctx.bot.api.autorole.add_bot(ctx.guild.id, target.id))
		return await ctx.send(content=f"```ansi\n[+] Bots that join now get @{target.name}\n```")

	bot_add_node.callback = bot_autorole_add

	bot_remove_node = bot_node.create_subcommand("remove", description="Stop giving a role to bots that join.")
	bot_remove_node.add_argument("role", required=True, help="Role mention, ID, or name")

	async def bot_autorole_remove(ctx: Context, role: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and role is not None
		target = resolve_role(ctx.guild, role)
		raw = role.strip().removeprefix("<@&").removesuffix(">")
		role_id = target.id if target else int(raw) if raw.isdigit() else None
		current = (await _current(ctx)).bot_role_ids
		if role_id not in current:
			raise CLIParseError(f"`{role}` is not a bot autorole.", bot_remove_node)
		_remember(ctx, await ctx.bot.api.autorole.remove_bot(ctx.guild.id, role_id))
		return await ctx.send(content=f"```ansi\n[-] Bots that join no longer get {role}\n```")

	bot_remove_node.callback = bot_autorole_remove

	return autorole_node
