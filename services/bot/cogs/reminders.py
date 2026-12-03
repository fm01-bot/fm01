"""Personal reminders persisted behind the API and delivered via a shard-aware scheduler."""

from __future__ import annotations

import datetime
import logging

import discord
from args import FormatDateTime
from core import Bot, Context, group
from discord.ext import commands
from helpers import seconds_to_text, text_to_seconds
from helpers.pagination import PaginationView
from helpers.scheduler import ExpiryScheduler

from api import ReminderCreate

__all__ = ("ReminderScheduler", "Reminders")

logger = logging.getLogger(__name__)

MAX_REMINDER_SECONDS = 365 * 24 * 60 * 60  # 1 year


class ReminderScheduler(ExpiryScheduler[int]):
	"""Fires due personal reminders in their origin channel (or DM fallback)."""

	async def fetch_pending(self) -> list[tuple[int, int, datetime.datetime]]:
		return [(r.id, r.guild_id or 0, r.remind_at) for r in await self.bot.api.server_utils.pending_reminders()]

	async def process_expired(self, key: int, guild_id: int) -> None:
		record = await self.bot.api.server_utils.get_reminder(key)
		if record is None:
			return
		user = self.bot.get_user(record.user_id)
		if user is None:
			try:
				user = await self.bot.fetch_user(record.user_id)
			except discord.HTTPException:
				user = None

		delivered = False
		guild = self.bot.get_guild(record.guild_id) if record.guild_id else None

		if guild is not None:
			channel = guild.get_channel_or_thread(record.channel_id)
			if isinstance(channel, discord.abc.Messageable):
				payload = await self.bot.custom_response.get_message(
					"reminders.deliver.channel",
					guild,
					convert_embeds=True,
					user_mention=f"<@{record.user_id}>",
					content=record.content,
					jump_url=record.message_url,
				)
				try:
					if isinstance(payload, dict):
						await channel.send(
							**payload, allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False)
						)
					else:
						await channel.send(
							content=str(payload),
							allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
						)
					delivered = True
				except discord.HTTPException:
					delivered = False

		if not delivered and user is not None:
			payload = await self.bot.custom_response.get_message(
				"reminders.deliver.dm",
				guild,
				convert_embeds=True,
				content=record.content,
				jump_url=record.message_url,
			)
			try:
				if isinstance(payload, dict):
					await user.send(**payload)
				else:
					await user.send(content=str(payload))
			except discord.HTTPException:
				logger.debug(f"Could not deliver reminder {record.id} to user {record.user_id}")

		await self.bot.api.server_utils.delete_reminder(record.id)


class Reminders(commands.Cog, name="Reminders"):
	"""Create, list, and delete personal reminders."""

	def __init__(self, client: Bot, scheduler: ReminderScheduler | None = None) -> None:
		self.client = client
		self.scheduler = scheduler or ReminderScheduler(client)

	async def cog_load(self) -> None:
		self.scheduler.start()

	async def cog_unload(self) -> None:
		self.scheduler.stop()

	@group(l10n_key="remind", name="remind", aliases=["reminder", "remindme"])
	async def remind(self, ctx: Context, duration: str, *, message: commands.Range[str, 1, 1000]):
		try:
			seconds = text_to_seconds(duration)
		except (ValueError, TypeError):
			raise commands.BadArgument("duration")
		if seconds <= 0 or seconds > MAX_REMINDER_SECONDS:
			raise commands.BadArgument("duration")

		remind_at = datetime.datetime.now(tz=datetime.UTC) + datetime.timedelta(seconds=seconds)
		guild_id = ctx.guild.id if ctx.guild else None
		channel_id = ctx.channel.id
		jump_url = ctx.message.jump_url if ctx.message else None
		try:
			record = await self.client.api.server_utils.create_reminder(
				ReminderCreate(
					user_id=ctx.author.id,
					guild_id=guild_id,
					channel_id=channel_id,
					message_url=jump_url,
					content=message,
					remind_at=remind_at,
				)
			)
		except ValueError:
			await ctx.send("reminders.errors.limit_reached")
			return
		self.scheduler.schedule_at(record.id, guild_id or 0, remind_at)
		await ctx.send(
			"reminders.created",
			id=record.id,
			duration=seconds_to_text(seconds),
			when=FormatDateTime(remind_at, "R"),
			content=message,
		)

	@remind.command(l10n_key="remind_list", full_aliases=["reminders"])
	async def list(self, ctx: Context):
		items = await self.client.api.server_utils.user_reminders(ctx.author.id)
		rows = [{"id": r.id, "content": r.content[:120], "when": FormatDateTime(r.remind_at, "R")} for r in items]
		pages = await self.client.custom_response.get_list("reminders.list", ctx, rows, page_size=10)
		if len(pages) == 1:
			await ctx.send(**pages[0])
			return
		view = PaginationView([page["embeds"][0] for page in pages], author_id=ctx.author.id)
		view.message = await ctx.send(embed=pages[0]["embeds"][0], view=view)

	@remind.command(l10n_key="remind_delete", full_aliases=["delreminder"])
	async def delete(self, ctx: Context, reminder_id: int):
		existing = await self.client.api.server_utils.get_reminder(reminder_id)
		if existing is None or existing.user_id != ctx.author.id:
			await ctx.send("reminders.errors.not_found", id=reminder_id)
			return
		self.scheduler.cancel(reminder_id)
		await self.client.api.server_utils.delete_reminder(reminder_id, user_id=ctx.author.id)
		await ctx.send("reminders.deleted", id=reminder_id)


async def setup(client: Bot) -> None:
	await client.add_cog(Reminders(client))
