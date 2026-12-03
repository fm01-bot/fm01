"""CLI config subcommands for server stats channels and Hungarian Community name days."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import discord
from cogs.server_stats import ServerStats, is_nameday_eligible, nameday_setting, stats_setting
from helpers.cli_parser import CLINode, CLIParseError

from api import MAX_STATS_CHANNELS, StatsChannel, StatsMetric

from .helpers import resolve_channel

if TYPE_CHECKING:
	from core import Context

_METRICS = ("members", "humans", "bots", "online", "roles", "channels", "boosts")


def setup_server_utils_subcommands(parent_node: CLINode) -> None:
	# --- Server stats channels ---
	stats_node = parent_node.create_subcommand("stats", description="Configure server statistics voice channels.")

	add_node = stats_node.create_subcommand("add", description="Add a server stats counter channel.")
	add_node.add_argument("metric", required=True, help=f"Metric: {', '.join(_METRICS)}")
	add_node.add_argument(
		"template", required=True, help="Channel name template using {count}, e.g. 'Members: {count}'"
	)
	add_node.add_option("channel", "c", help="Existing voice channel (if omitted, creates a locked voice channel)")

	async def stats_add(
		ctx: Context,
		metric: str | None = None,
		template: str | None = None,
		channel: str | None = None,
		**kwargs: Any,
	):
		assert ctx.guild is not None and metric is not None and template is not None
		m = metric.lower()
		if m not in _METRICS:
			raise CLIParseError(f"Unknown metric `{metric}`. Choose from: {', '.join(_METRICS)}.", add_node)
		setting = stats_setting(ctx.bot.settings, ctx.bot.api)
		cfg = await setting.get(ctx.guild.id)
		if len(cfg.channels) >= MAX_STATS_CHANNELS:
			raise CLIParseError(f"A server can have at most {MAX_STATS_CHANNELS} stats channels.", add_node)

		target_ch: discord.abc.GuildChannel | None = None
		if channel:
			resolved = resolve_channel(ctx.guild, channel)
			if not isinstance(resolved, discord.abc.GuildChannel):
				raise CLIParseError(f"Channel `{channel}` was not found.", add_node)
			target_ch = resolved
		else:
			overwrites: dict[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite] = {
				ctx.guild.default_role: discord.PermissionOverwrite(connect=False)
			}
			target_ch = await ctx.guild.create_voice_channel(
				name=template.replace("{count}", "0")[:100], overwrites=overwrites
			)

		typed_metric: StatsMetric = m
		channels = [c for c in cfg.channels if c.channel_id != target_ch.id]
		channels.append(StatsChannel(channel_id=target_ch.id, metric=typed_metric, template=template))
		updated = cfg.model_copy(update={"channels": channels})
		await setting.set(ctx.guild.id, updated)
		cog = ctx.bot.get_cog("ServerStats")
		if isinstance(cog, ServerStats):
			await cog.refresh_guild_stats(ctx.guild, updated)
		return await ctx.send(content=f"```ansi\n[+] Added {m} stats counter on #{target_ch.name}\n```")

	add_node.callback = stats_add

	rem_node = stats_node.create_subcommand("remove", description="Remove a server stats counter channel.")
	rem_node.add_argument("channel", required=True, help="Channel mention, ID, or name")

	async def stats_remove(ctx: Context, channel: str | None = None, **kwargs: Any):
		assert ctx.guild is not None and channel is not None
		resolved = resolve_channel(ctx.guild, channel)
		raw = channel.strip().removeprefix("<#").removesuffix(">")
		cid = resolved.id if resolved else int(raw) if raw.isdigit() else None
		if cid is None:
			raise CLIParseError(f"Channel `{channel}` was not found.", rem_node)
		setting = stats_setting(ctx.bot.settings, ctx.bot.api)
		cfg = await setting.get(ctx.guild.id)
		channels = [c for c in cfg.channels if c.channel_id != cid]
		await setting.set(ctx.guild.id, cfg.model_copy(update={"channels": channels}))
		return await ctx.send(content=f"```ansi\n[-] Removed stats counter for {channel}\n```")

	rem_node.callback = stats_remove

	list_node = stats_node.create_subcommand("list", description="List server stats counter channels.")

	async def stats_list(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		cfg = await stats_setting(ctx.bot.settings, ctx.bot.api).get(ctx.guild.id)
		if not cfg.channels:
			return await ctx.send(content="```ansi\nNo server stats channels configured.\n```")
		lines = [f"- <#{c.channel_id}> [{c.metric}]: {c.template}" for c in cfg.channels]
		return await ctx.send(content="```ansi\nServer Stats Channels:\n" + "\n".join(lines) + "\n```")

	list_node.callback = stats_list

	# --- Namedays (Hungarian Community-only) ---
	nd_node = parent_node.create_subcommand(
		"namedays", description="Configure daily Hungarian name-day posts (Hungarian Community servers only)."
	)

	nd_enable = nd_node.create_subcommand("enable", description="Enable daily Hungarian name-day announcements.")
	nd_enable.add_argument("channel", required=True, help="Target text channel")
	nd_enable.add_option("message", "m", help="Custom message template using {names} and {other}")

	async def namedays_enable(ctx: Context, channel: str | None = None, message: str | None = None, **kwargs: Any):
		assert ctx.guild is not None
		if not is_nameday_eligible(ctx.bot, ctx.guild):
			raise CLIParseError(
				"Name days are only available on Hungarian-language Community servers where the bot is present.",
				nd_enable,
			)
		target = resolve_channel(ctx.guild, channel)
		if not isinstance(target, discord.abc.Messageable):
			raise CLIParseError(f"Channel `{channel}` was not found or is not a text channel.", nd_enable)
		setting = nameday_setting(ctx.bot.settings, ctx.bot.api)
		cfg = await setting.get(ctx.guild.id)
		updated = cfg.model_copy(update={"enabled": True, "channel_id": target.id, "message": message})
		await setting.set(ctx.guild.id, updated)
		return await ctx.send(content=f"```ansi\n[+] Daily name-day announcements enabled in #{target.name}\n```")

	nd_enable.callback = namedays_enable

	nd_disable = nd_node.create_subcommand("disable", description="Disable daily name-day announcements.")

	async def namedays_disable(ctx: Context, **kwargs: Any):
		assert ctx.guild is not None
		setting = nameday_setting(ctx.bot.settings, ctx.bot.api)
		cfg = await setting.get(ctx.guild.id)
		await setting.set(ctx.guild.id, cfg.model_copy(update={"enabled": False}))
		return await ctx.send(content="```ansi\n[-] Daily name-day announcements disabled\n```")

	nd_disable.callback = namedays_disable
