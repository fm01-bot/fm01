"""CLI config subcommands for server defense (antialt, whitelist, verification) and role-based auto-nicknames."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import discord
from cogs.defense import Defense, autonick_setting, defense_setting
from helpers.cli_parser import CLINode, CLIParseError

from api import MAX_AUTONICK_RULES, MAX_WHITELIST_USERS, AutoNickRule, VerificationMode

from .helpers import resolve_channel, resolve_role

if TYPE_CHECKING:
	from core import Context


def _parse_user_id(raw: str) -> int | None:
	cleaned = raw.strip().removeprefix("<@").removeprefix("!").removesuffix(">")
	return int(cleaned) if cleaned.isdigit() else None


def setup_defense_subcommands(parent_node: CLINode) -> CLINode:
	root = parent_node.create_subcommand(
		"defense", description="Configure antialt, whitelist, verification, and role auto-nicknames."
	)

	# --- Antialt ---
	antialt_node = root.create_subcommand("antialt", description="Auto-kick accounts younger than N days.")
	aa_enable = antialt_node.create_subcommand("enable", description="Enable antialt protection.")
	aa_enable.add_argument("days", required=False, help="Minimum account age in days (default: 7)")

	async def antialt_enable(ctx: Context, days: str | None = None, **kwargs: Any):
		assert ctx.guild is not None
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		min_days = cfg.antialt.min_account_age_days
		if days is not None:
			if not days.isdigit() or not (1 <= int(days) <= 3650):
				raise CLIParseError("Minimum age must be a number of days between 1 and 3650.", aa_enable)
			min_days = int(days)
		updated = cfg.model_copy(
			update={"antialt": cfg.antialt.model_copy(update={"enabled": True, "min_account_age_days": min_days})}
		)
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content=f"```ansi\n[+] Antialt enabled (min age: {min_days} days)\n```")

	aa_enable.callback = antialt_enable

	aa_disable = antialt_node.create_subcommand("disable", description="Disable antialt protection.")

	async def antialt_disable(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		updated = cfg.model_copy(update={"antialt": cfg.antialt.model_copy(update={"enabled": False})})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content="```ansi\n[-] Antialt disabled\n```")

	aa_disable.callback = antialt_disable

	# --- Whitelist ---
	wl_node = root.create_subcommand("whitelist", description="Manage server-entry whitelist (also bypasses antialt).")
	wl_on = wl_node.create_subcommand("enable", description="Enable server-entry whitelist.")

	async def wl_enable(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		updated = cfg.model_copy(update={"whitelist": cfg.whitelist.model_copy(update={"enabled": True})})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content="```ansi\n[+] Whitelist enabled\n```")

	wl_on.callback = wl_enable

	wl_off = wl_node.create_subcommand("disable", description="Disable server-entry whitelist.")

	async def wl_disable(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		updated = cfg.model_copy(update={"whitelist": cfg.whitelist.model_copy(update={"enabled": False})})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content="```ansi\n[-] Whitelist disabled\n```")

	wl_off.callback = wl_disable

	wl_add = wl_node.create_subcommand("add", description="Add a user ID to the whitelist.")
	wl_add.add_argument("user", required=True, help="User mention or ID")

	async def wl_add_cb(ctx: Context, user: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and user is not None
		uid = _parse_user_id(user)
		if uid is None:
			raise CLIParseError(f"`{user}` is not a valid user ID or mention.", wl_add)
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		users = list(cfg.whitelist.user_ids)
		if uid not in users:
			if len(users) >= MAX_WHITELIST_USERS:
				raise CLIParseError(f"Whitelist is full (max {MAX_WHITELIST_USERS}).", wl_add)
			users.append(uid)
		updated = cfg.model_copy(update={"whitelist": cfg.whitelist.model_copy(update={"user_ids": users})})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content=f"```ansi\n[+] Added {uid} to whitelist ({len(users)} total)\n```")

	wl_add.callback = wl_add_cb

	wl_rem = wl_node.create_subcommand("remove", description="Remove a user ID from the whitelist.")
	wl_rem.add_argument("user", required=True, help="User mention or ID")

	async def wl_rem_cb(ctx: Context, user: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and user is not None
		uid = _parse_user_id(user)
		if uid is None:
			raise CLIParseError(f"`{user}` is not a valid user ID or mention.", wl_rem)
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		users = [u for u in cfg.whitelist.user_ids if u != uid]
		updated = cfg.model_copy(update={"whitelist": cfg.whitelist.model_copy(update={"user_ids": users})})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content=f"```ansi\n[-] Removed {uid} from whitelist ({len(users)} total)\n```")

	wl_rem.callback = wl_rem_cb

	# --- Verification ---
	ver_node = root.create_subcommand("verify", description="Configure the verification panel.")
	ver_set = ver_node.create_subcommand("setup", description="Configure and post the verification panel.")
	ver_set.add_argument("channel", required=True, help="Verification channel")
	ver_set.add_argument("role", required=True, help="Verified role to grant")
	ver_set.add_option("mode", "m", help="Verification mode: code, image, or audio (default: code)")
	ver_set.add_option("attempts", "a", help="Max attempts 1-10 (default: 3)")

	async def ver_setup_cb(
		ctx: Context,
		channel: str | None = None,
		role: str | None = None,
		mode: str | None = None,
		attempts: str | None = None,
		**kwargs: Any,
	):
		assert ctx.guild is not None
		ch = resolve_channel(ctx.guild, channel)
		if not isinstance(ch, discord.TextChannel):
			raise CLIParseError(f"Text channel `{channel}` was not found.", ver_set)
		target_role = resolve_role(ctx.guild, role)
		if target_role is None or not target_role.is_assignable():
			raise CLIParseError(f"Role `{role}` was not found or cannot be assigned by the bot.", ver_set)
		raw_mode = (mode or "code").lower()
		if raw_mode not in ("code", "image", "audio"):
			raise CLIParseError("Mode must be `code`, `image`, or `audio`.", ver_set)
		max_att = 3
		if attempts is not None:
			if not attempts.isdigit() or not (1 <= int(attempts) <= 10):
				raise CLIParseError("Attempts must be between 1 and 10.", ver_set)
			max_att = int(attempts)

		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		typed_mode: VerificationMode = raw_mode
		updated = cfg.model_copy(
			update={
				"verification": cfg.verification.model_copy(
					update={
						"enabled": True,
						"channel_id": ch.id,
						"role_id": target_role.id,
						"mode": typed_mode,
						"max_attempts": max_att,
					}
				)
			}
		)
		await setting.set(ctx.guild.id, updated)
		cog = ctx.bot.get_cog("Defense")
		if isinstance(cog, Defense):
			await cog.reconcile_verification(ctx.guild.id, verify=True)
		return await ctx.send(
			content=f"```ansi\n[+] Verification enabled in #{ch.name} (role: @{target_role.name}, mode: {raw_mode})\n```"
		)

	ver_set.callback = ver_setup_cb

	ver_off = ver_node.create_subcommand("disable", description="Disable verification.")

	async def ver_disable_cb(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		setting = defense_setting(ctx.bot.settings, ctx.bot.api, ctx.bot)
		cfg = await setting.get(ctx.guild.id)
		updated = cfg.model_copy(update={"verification": cfg.verification.model_copy(update={"enabled": False})})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content="```ansi\n[-] Verification disabled\n```")

	ver_off.callback = ver_disable_cb

	# --- Auto-nickname ---
	an_node = root.create_subcommand("autonick", description="Configure role-based auto-nicknames.")
	an_set = an_node.create_subcommand("set", description="Set a nickname template for a role (e.g. '[VIP] {user}').")
	an_set.add_argument("role", required=True, help="Role mention, ID, or name")
	an_set.add_argument("template", required=True, help="Nickname template using {user}, {user.name}, {role}, {guild}")

	async def an_set_cb(ctx: Context, role: str | None = None, template: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and template is not None
		target_role = resolve_role(ctx.guild, role)
		if target_role is None:
			raise CLIParseError(f"Role `{role}` was not found.", an_set)
		setting = autonick_setting(ctx.bot.settings, ctx.bot.api)
		cfg = await setting.get(ctx.guild.id)
		rules = [r for r in cfg.rules if r.role_id != target_role.id]
		if len(rules) >= MAX_AUTONICK_RULES:
			raise CLIParseError(f"At most {MAX_AUTONICK_RULES} auto-nickname rules are allowed.", an_set)
		rules.append(AutoNickRule(role_id=target_role.id, template=template))
		await setting.set(ctx.guild.id, cfg.model_copy(update={"rules": rules}))
		return await ctx.send(content=f"```ansi\n[+] Auto-nickname for @{target_role.name} set to `{template}`\n```")

	an_set.callback = an_set_cb

	an_rem = an_node.create_subcommand("remove", description="Remove a role's auto-nickname rule.")
	an_rem.add_argument("role", required=True, help="Role mention, ID, or name")

	async def an_rem_cb(ctx: Context, role: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and role is not None
		target_role = resolve_role(ctx.guild, role)
		raw = role.strip().removeprefix("<@&").removesuffix(">")
		rid = target_role.id if target_role else int(raw) if raw.isdigit() else None
		if rid is None:
			raise CLIParseError(f"Role `{role}` was not found.", an_rem)
		setting = autonick_setting(ctx.bot.settings, ctx.bot.api)
		cfg = await setting.get(ctx.guild.id)
		rules = [r for r in cfg.rules if r.role_id != rid]
		await setting.set(ctx.guild.id, cfg.model_copy(update={"rules": rules}))
		return await ctx.send(content=f"```ansi\n[-] Removed auto-nickname rule for {role}\n```")

	an_rem.callback = an_rem_cb

	return root
