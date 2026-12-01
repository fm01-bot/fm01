from __future__ import annotations

from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any

import discord
from core.api import ApiError, ApiUnavailable
from helpers.cli_parser import CLINode, CLIParseError
from pydantic import TypeAdapter, ValidationError

from api import MAX_PANELS, ErrorCode, ReactionRolePanel, ReactionsPanel

from .helpers import resolve_channel, resolve_role

if TYPE_CHECKING:
	from cogs.reaction_roles import ReactionRoles
	from core import Context

_ERRORS = {
	ErrorCode.REACTION_ROLE_LIMIT: f"A server can have at most {MAX_PANELS} role panels.",
	ErrorCode.REACTION_ROLE_NAME_TAKEN: "Another role panel already has that name.",
	ErrorCode.NOT_FOUND: "There is no role panel with that name.",
}
_panel: TypeAdapter[ReactionRolePanel] = TypeAdapter(ReactionRolePanel)


def setup_reaction_roles_subcommands(parent_node: CLINode) -> CLINode:
	"""Set up CLI commands for reaction role panels."""
	node = parent_node.create_subcommand(
		"reactionroles", description="Configure role panels: members pick roles with reactions or a select menu."
	)

	def cog(ctx: Context) -> ReactionRoles:
		from cogs.reaction_roles import ReactionRoles

		found = ctx.bot.get_cog("ReactionRoles")
		if not isinstance(found, ReactionRoles):
			raise CLIParseError("The reaction roles module is not loaded.", node)
		return found

	def panel_channel(ctx: Context, raw: str, at: CLINode) -> discord.TextChannel:
		assert ctx.guild is not None
		target = resolve_channel(ctx.guild, raw)
		if not isinstance(target, discord.TextChannel):
			raise CLIParseError(f"Channel `{raw}` was not found or is not a text channel.", at)
		from cogs.reaction_roles import missing_permissions

		if missing := missing_permissions(target):
			raise CLIParseError(f"I need these permissions in #{target.name}: {', '.join(missing)}", at)
		return target

	def role(ctx: Context, raw: str, at: CLINode) -> discord.Role:
		assert ctx.guild is not None
		target = resolve_role(ctx.guild, raw)
		if target is None:
			raise CLIParseError(f"Role `{raw}` was not found.", at)
		if not target.is_assignable():
			raise CLIParseError(f"I can't hand out {target.name}: it is managed, @everyone, or above my role.", at)
		author = ctx.author
		if author.id != ctx.guild.owner_id and (not isinstance(author, discord.Member) or target >= author.top_role):
			raise CLIParseError("You can only hand out roles below your own top role.", at)
		return target

	def emoji(ctx: Context, raw: str, at: CLINode) -> str:
		assert ctx.guild is not None
		parsed = discord.PartialEmoji.from_str(raw.strip())
		if parsed.id is None:
			return parsed.name
		if ctx.guild.get_emoji(parsed.id) is None:
			raise CLIParseError(f"`{raw}` is not an emoji of this server.", at)
		return str(parsed.id)

	def switch(raw: str, flag: str, at: CLINode) -> bool:
		if raw.lower() not in ("on", "off"):
			raise CLIParseError(f"--{flag} is `on` or `off`.", at)
		return raw.lower() == "on"

	def build(fields: dict[str, Any], at: CLINode) -> ReactionRolePanel:
		try:
			return _panel.validate_python(fields)
		except ValidationError as exc:
			raise CLIParseError(f"Invalid panel: {exc.errors()[0]['msg']}", at) from exc

	async def find(ctx: Context, name: str, at: CLINode) -> ReactionRolePanel:
		assert ctx.guild is not None
		panel = next((p for p in await cog(ctx).setting.get(ctx.guild.id) if p.name == name.lower()), None)
		if panel is None:
			raise CLIParseError(_ERRORS[ErrorCode.NOT_FOUND], at)
		return panel

	async def write[T](ctx: Context, at: CLINode, operation: Awaitable[T]) -> T:
		assert ctx.guild is not None
		try:
			result = await operation
		except ApiError as exc:
			raise CLIParseError(_ERRORS.get(exc.code, exc.message), at) from exc
		except ValueError as exc:
			raise CLIParseError(str(exc), at) from exc
		except ApiUnavailable as exc:
			raise CLIParseError("The reaction roles service is unavailable. Try again later.", at) from exc
		await cog(ctx).reload(ctx.guild.id)
		return result

	def describe(ctx: Context, panel: ReactionRolePanel) -> str:
		assert ctx.guild is not None
		channel = ctx.guild.get_channel(panel.channel_id)
		where = f"#{channel.name}" if channel else str(panel.channel_id)
		state = "on" if panel.enabled else "off"
		mode = "exclusive" if panel.exclusive else "inclusive"
		options = []
		for option in panel.options:
			found = ctx.guild.get_role(option.role_id)
			name = f"@{found.name}" if found else str(option.role_id)
			options.append(f"{option.emoji} {name}" if option.emoji else name)
		return f"{panel.name} [{state}] {panel.kind}, {mode} -> {where}: {', '.join(options)}"

	async def status(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		panels = await cog(ctx).setting.get(ctx.guild.id)
		lines = [describe(ctx, panel) for panel in panels] or ["No role panels."]
		return await ctx.send(content="```ansi\n" + "\n".join(lines) + "\n```")

	node.callback = status

	async def save(ctx: Context, at: CLINode, name: str, fields: dict[str, Any]):
		assert ctx.guild is not None
		panel = build(fields, at)
		stored = await write(ctx, at, ctx.bot.api.reaction_roles.replace(ctx.guild.id, name, panel))
		return await ctx.send(content=f"```ansi\n[+] {describe(ctx, stored)}\n```")

	create_node = node.create_subcommand("create", description="Add a role panel. The bot posts it in the channel.")
	create_node.add_argument("name", help="Name (lowercase letters, digits, - and _)")
	create_node.add_argument("channel", help="Channel to post in (e.g. #roles)")
	create_node.add_argument("kind", help="reactions or select")
	create_node.add_argument("role", help="The first role (add more with `add`)")
	create_node.add_option("emoji", "e", help="The first role's emoji (needed for reactions)")
	create_node.add_option("exclusive", "x", help="on: members hold one role of the panel at most (default off)")
	create_node.add_option("title", "t", help="Title shown on the panel")
	create_node.add_option("description", "d", help="Text shown on the panel")

	async def create(ctx: Context, name: str, channel: str, kind: str, **kwargs: Any):
		assert ctx.guild is not None
		option: dict[str, Any] = {"role_id": role(ctx, kwargs["role"], create_node).id}
		if kwargs.get("emoji"):
			option["emoji"] = emoji(ctx, kwargs["emoji"], create_node)
		fields: dict[str, Any] = {
			"name": name.lower(),
			"kind": kind.lower(),
			"channel_id": panel_channel(ctx, channel, create_node).id,
			"options": [option],
			"title": kwargs.get("title"),
			"description": kwargs.get("description"),
		}
		if kwargs.get("exclusive"):
			fields["exclusive"] = switch(kwargs["exclusive"], "exclusive", create_node)
		panel = build(fields, create_node)
		stored = await write(ctx, create_node, ctx.bot.api.reaction_roles.create(ctx.guild.id, panel))
		return await ctx.send(content=f"```ansi\n[+] {describe(ctx, stored)}\n```")

	create_node.callback = create

	add_node = node.create_subcommand("add", description="Add a role to a panel.")
	add_node.add_argument("name", help="The panel")
	add_node.add_argument("role", help="The role")
	add_node.add_option("emoji", "e", help="Emoji (needed for reactions)")
	add_node.add_option("label", "l", help="Label in the select menu (default: the role's name)")
	add_node.add_option("description", "d", help="Description in the select menu")

	async def add(ctx: Context, name: str, **kwargs: Any):
		panel = await find(ctx, name, add_node)
		option: dict[str, Any] = {"role_id": role(ctx, kwargs["role"], add_node).id}
		if kwargs.get("emoji"):
			option["emoji"] = emoji(ctx, kwargs["emoji"], add_node)
		if not isinstance(panel, ReactionsPanel):
			option.update(label=kwargs.get("label"), description=kwargs.get("description"))
		fields = panel.model_dump()
		fields["options"] = [*fields["options"], option]
		return await save(ctx, add_node, panel.name, fields)

	add_node.callback = add

	remove_node = node.create_subcommand("remove", description="Remove a role from a panel.")
	remove_node.add_argument("name", help="The panel")
	remove_node.add_argument("role", help="The role")

	async def remove(ctx: Context, name: str, **kwargs: Any):
		assert ctx.guild is not None
		panel = await find(ctx, name, remove_node)
		target = resolve_role(ctx.guild, kwargs["role"])
		role_id = target.id if target else int(kwargs["role"]) if str(kwargs["role"]).isdigit() else None
		fields = panel.model_dump()
		fields["options"] = [o for o in fields["options"] if int(o["role_id"]) != role_id]
		if len(fields["options"]) == len(panel.options):
			raise CLIParseError("That role is not on the panel.", remove_node)
		if not fields["options"]:
			raise CLIParseError("A panel needs at least one role. Delete the panel instead.", remove_node)
		return await save(ctx, remove_node, panel.name, fields)

	remove_node.callback = remove

	edit_node = node.create_subcommand("edit", description="Change a panel. The bot updates its message.")
	edit_node.add_argument("name", help="The panel to change")
	edit_node.add_option("rename", "r", help="New name")
	edit_node.add_option("channel", "c", help="Channel to post in")
	edit_node.add_option("exclusive", "x", help="on or off")
	edit_node.add_option("enabled", help="on or off")
	edit_node.add_option("title", "t", help="Title, or none")
	edit_node.add_option("description", "d", help="Text, or none")

	async def edit(ctx: Context, name: str, **kwargs: Any):
		assert ctx.guild is not None
		panel = await find(ctx, name, edit_node)
		fields = panel.model_dump()
		if kwargs.get("rename"):
			fields["name"] = kwargs["rename"].lower()
		if kwargs.get("channel"):
			fields["channel_id"] = panel_channel(ctx, kwargs["channel"], edit_node).id
		for flag in ("exclusive", "enabled"):
			if kwargs.get(flag):
				fields[flag] = switch(kwargs[flag], flag, edit_node)
		for text in ("title", "description"):
			if kwargs.get(text):
				fields[text] = None if kwargs[text].lower() == "none" else kwargs[text]
		if fields == panel.model_dump():
			raise CLIParseError("Nothing to change.", edit_node)
		return await save(ctx, edit_node, panel.name, fields)

	edit_node.callback = edit

	delete_node = node.create_subcommand("delete", description="Remove a panel and its message.")
	delete_node.add_argument("name", help="The panel to remove")

	async def delete(ctx: Context, name: str, **kwargs: Any):
		assert ctx.guild is not None
		await write(ctx, delete_node, ctx.bot.api.reaction_roles.delete(ctx.guild.id, name.lower()))
		return await ctx.send(content=f"```ansi\n[-] Role panel {name.lower()} removed\n```")

	delete_node.callback = delete
	return node
