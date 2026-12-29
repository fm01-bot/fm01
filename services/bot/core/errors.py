"""What users and developers see when a command fails."""

from __future__ import annotations

import traceback
from io import StringIO
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands
from helpers import seconds_to_text

from core import slash_localization
from core.api import ApiUnavailable
from core.blacklist import Blacklisted
from core.command import Command
from core.context import Context

if TYPE_CHECKING:
	from core.bot import Bot

__all__ = ("handle_error",)


async def handle_error(bot: Bot, ctx: Context, error: commands.CommandError | app_commands.AppCommandError) -> None:
	"""Answer a failed command: a localized message for an expected error, a report for anything else.

	Args:
		bot: The bot.
		ctx: Where the command was used.
		error: What it raised.
	"""
	command = None
	if isinstance(ctx, (Context, commands.Context)) or hasattr(ctx, "command") and ctx.command:
		command = Command.from_ctx(ctx)

	if isinstance(error, commands.HybridCommandError):
		error = error.original

	if isinstance(error, Blacklisted):
		# Text commands are ignored silently; an unanswered interaction would show Discord's own error instead.
		if ctx.interaction is not None:
			await ctx.send("errors.blacklisted")
		return

	root: BaseException = error
	while isinstance(root, (commands.CommandInvokeError, app_commands.CommandInvokeError)):
		root = root.original
	if isinstance(root, ApiUnavailable):
		bot.logger.warning(f"API unavailable during {command}: {root}")
		await ctx.send("errors.api_unavailable", command=command)
		return

	match error:
		case commands.MissingRequiredArgument():
			if l10n := slash_localization.slash_command_localization:
				name = l10n(error.param.name, ctx)
			else:
				name = "-"
			parameter = f"[{name if error.param.required else f'({name})'}]"

			await ctx.send("errors.missing_required_argument", command=command, parameter=parameter)
		case commands.BotMissingPermissions() | app_commands.BotMissingPermissions():
			permissions: list[str] = [
				(await bot.custom_response(f"permissions.{permission}", ctx))
				for permission in error.missing_permissions
			]

			await ctx.send("errors.bot_missing_permissions", command=command, permissions=", ".join(permissions))
		case commands.MissingPermissions() | app_commands.MissingPermissions():
			permissions: list[str] = [
				(await bot.custom_response(f"permissions.{permission}", ctx))
				for permission in error.missing_permissions
			]

			await ctx.send("errors.missing_permissions", command=command, permissions=", ".join(permissions))
		case commands.CommandOnCooldown():
			retry_after = seconds_to_text(int(error.retry_after))
			await ctx.send("errors.command_on_cooldown", command=command, retry_after=retry_after)
		case commands.MaxConcurrencyReached():
			await ctx.send("errors.max_concurrency", command=command)
		case commands.ChannelNotFound():
			await ctx.send("errors.channel_not_found", command=command)
		case commands.EmojiNotFound():
			await ctx.send("errors.emoji_not_found", command=command)
		case commands.MemberNotFound():
			await ctx.send("errors.member_not_found", command=command)
		case commands.UserNotFound():
			await ctx.send("errors.user_not_found", command=command)
		case commands.RoleNotFound():
			await ctx.send("errors.role_not_found", command=command)
		case commands.BadArgument() | commands.BadUnionArgument():
			await ctx.send("errors.bad_argument", command=command)
			raise error
		case discord.Forbidden():
			await ctx.send("errors.forbidden", command=command)
		case commands.NotOwner():
			await ctx.send("errors.not_owner", command=command)
		case (
			commands.CommandNotFound()
			| app_commands.CommandNotFound()
			| commands.PrivateMessageOnly()
			| commands.NoPrivateMessage()
		):
			return
		case app_commands.CommandSignatureMismatch():
			await ctx.send(
				content=f"The signature for {error.command.qualified_name} is mismatched.\n```{error.command}```"
			)
		case _:
			await _report(bot, ctx, error)


async def _report(bot: Bot, ctx: Context, error: Exception) -> None:
	"""Report an unexpected error: to the channel in debug mode, else to Sentry, else to the error webhook."""
	bot.logger.error("An unknown error has occured", exc_info=error)

	# show original error for chained exceptions
	root_exc = getattr(error, "original", None) or error.__cause__
	if not root_exc and error.__context__ and not error.__suppress_context__:
		root_exc = error.__context__
	target_exc = root_exc or error

	stack = "".join(traceback.format_exception(type(target_exc), target_exc, target_exc.__traceback__))

	file: discord.File = discord.utils.MISSING
	if len(stack) > 1700:
		file = discord.File(StringIO(stack), filename="error.txt")  # type: ignore # stringIO is supported
		message_stack = "The stack trace was too long to send in a message, so it was saved as a file."
	else:
		message_stack = stack

	if bot.debug:
		await ctx.reply(content=f"```{message_stack}```", file=file, mention_author=False)
		return

	if bot._sentry_enabled:
		report_id = _capture_with_sentry(ctx, target_exc)
		if not report_id:
			report_id = ctx.message.id if ctx.message else (ctx.interaction.id if ctx.interaction else 0)
	else:
		await _send_to_webhook(bot, ctx, message_stack, file)
		report_id = ctx.message.id if ctx.message else 0

	await ctx.reply(
		content=f"An error has occured and has been reported to the developers. Report ID: `{report_id}`",
		mention_author=False,
	)


def _capture_with_sentry(ctx: Context, error: BaseException) -> str | None:
	"""Send an error to Sentry with the command's context. Returns the event ID."""
	import sentry_sdk

	with sentry_sdk.new_scope() as scope:
		if ctx.author:
			scope.set_user({"id": str(ctx.author.id), "username": str(ctx.author)})
		if ctx.command:
			scope.set_tag("command", ctx.command.qualified_name)
		if ctx.guild:
			scope.set_tag("guild_id", str(ctx.guild.id))
			scope.set_extra("guild_name", ctx.guild.name)
		else:
			scope.set_tag("guild_id", "DM")
		if ctx.channel:
			scope.set_tag("channel_id", str(ctx.channel.id))
			scope.set_extra("channel_name", getattr(ctx.channel, "name", str(ctx.channel)))
		if ctx.message:
			scope.set_extra("message_id", ctx.message.id)
		elif ctx.interaction:
			scope.set_extra("interaction_id", ctx.interaction.id)

		return sentry_sdk.capture_exception(error, scope=scope)


async def _send_to_webhook(bot: Bot, ctx: Context, message_stack: str, file: discord.File) -> None:
	"""Post an error through a webhook in the log channel, creating the webhook if there is none."""
	channel = await bot.fetch_channel(bot.config.log_channel_id)
	if not isinstance(channel, discord.TextChannel):
		return

	webhook = bot._error_webhook
	if not webhook and bot.user:
		try:
			webhooks = await channel.webhooks()
			webhook = discord.utils.get(webhooks, name=f"{bot.user.display_name} Errors")
			if not webhook:
				avatar = await ctx.me.avatar.read() if ctx.me.avatar else None
				webhook = await channel.create_webhook(name=f"{bot.user.display_name} Errors", avatar=avatar)
			bot._error_webhook = webhook
		except discord.HTTPException as e:
			bot.logger.warning(f"Failed to fetch or create error webhook: {e}")
			webhook = None
	if webhook:
		try:
			await webhook.send(
				content=f"**ID:** {ctx.message.id if ctx.message else 0}\n"
				f"**Guild:** {ctx.guild.name if ctx.guild else 'DMs'} / {ctx.guild.id if ctx.guild else 0}\n"
				f"**User:** {ctx.author} / {ctx.author.id if ctx.author else 0}\n"
				f"**Command:** {ctx.command}\n"
				f"```{message_stack}```",
				file=file,
			)
		except discord.HTTPException as e:
			bot.logger.warning(f"Failed to send error to webhook: {e}")
