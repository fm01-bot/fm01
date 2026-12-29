from __future__ import annotations

import asyncio
import html
import io
import logging
import re
from collections import defaultdict
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any, cast

import chat_exporter
import discord
from core.api import api_actor
from core.context import VALID_SEND_KWARGS
from discord.ext import commands
from helpers.scheduler import is_guild_on_shard

from api import TICKET_SETTING, TicketConfigState, TicketConfigUpdate, TicketOpen
from api import Ticket as TicketRecord

if TYPE_CHECKING:
	from core import Bot
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings

logger = logging.getLogger(__name__)


def ticket_config_setting(settings: GuildSettings, api: ApiClient, bot: Bot) -> GuildSetting[TicketConfigState | None]:
	"""Register the guild's ticket configuration, stored behind the API (usable without the cog loaded).

	It is preloaded, so a panel channel set while the bot was offline is caught up on at startup. Changes reach the
	loaded `Ticket` cog, which reconciles the ticket panel.

	Writers change it through ``api.tickets.update_config`` and `GuildSetting.remember` what the API returns.

	Args:
		settings: The registry to add it to.
		api: The API client it loads through.
		bot: The bot, to find the cog on.

	Returns:
		The setting. ``None`` for guilds that never configured tickets.
	"""

	def on_change(guild_id: int, config: TicketConfigState | None) -> None:
		# Not isinstance: AutoMod imports this module before the bot loads it as an extension, which runs the file again,
		# so this `Ticket` may not be the loaded cog's class.
		cog = cast("Ticket | None", bot.get_cog("Ticket"))
		if cog is not None and config is not None and cog.panel_outdated(guild_id, config):
			cog.schedule_reconcile(guild_id)

	return settings.add_remote(
		TICKET_SETTING, api.tickets.config, None, load_all=api.tickets.all_configs, on_change=on_change
	)


def _panel_channel(config: TicketConfigState) -> int | None:
	"""The channel the ticket panel belongs in: none while tickets are off."""
	return config.panel_channel_id if config.enabled else None


def needs_reconcile(config: TicketConfigState) -> bool:
	"""Check whether the ticket panel has to be posted, moved or deleted.

	Args:
		config: The guild's ticket configuration.

	Returns:
		Whether the posted panel isn't where the configuration wants it.
	"""
	return config.panel_message_channel_id != _panel_channel(config)


def _panel_text(config: TicketConfigState) -> tuple[str | None, str | None, str | None]:
	return config.panel_title, config.panel_description, config.panel_button


TICKET_OPEN_ID = "ticket:open"
TICKET_ARCHIVE_ID = "ticket:archive"
TICKET_CLOSE_ID = "ticket:close"
TICKET_SAVE_ID = "ticket:save"
TICKET_REOPEN_ID = "ticket:reopen"


class TicketModal(discord.ui.Modal):
	def __init__(
		self,
		cog: Ticket,
		title: str = "Open a Ticket",
		topic_label: str = "Topic / Subject",
		topic_placeholder: str = "Brief summary of the issue",
		desc_label: str = "Description",
		desc_placeholder: str = "Please provide a detailed explanation of your issue...",
		topic_min_length: int = 3,
		topic_max_length: int = 100,
		desc_min_length: int = 10,
		desc_max_length: int = 1800,
	):
		super().__init__(title=title[:45], timeout=300)
		self.cog = cog

		self.topic = discord.ui.TextInput(
			label=topic_label[:45],
			placeholder=topic_placeholder[:100],
			min_length=topic_min_length,
			max_length=topic_max_length,
			required=True,
		)
		self.add_item(self.topic)

		self.description = discord.ui.TextInput(
			label=desc_label[:45],
			style=discord.TextStyle.paragraph,
			placeholder=desc_placeholder[:100],
			min_length=desc_min_length,
			max_length=desc_max_length,
			required=True,
		)
		self.add_item(self.description)

	async def on_submit(self, interaction: discord.Interaction):
		with api_actor(interaction.user.id):
			await self.cog.handle_ticket_create(
				interaction=interaction,
				topic=self.topic.value.strip(),
				description=self.description.value.strip(),
			)

	async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
		logger.exception("Error in TicketModal on_submit", exc_info=error)
		await self.cog.send_response("ticket.modal.error", interaction, ephemeral=True)


def _ticket_cog(interaction: discord.Interaction) -> Ticket | None:
	"""The loaded Ticket cog of the bot the interaction came to, or ``None`` if it isn't loaded."""
	client = interaction.client
	# BotBase, not commands.Bot: the bot is an AutoShardedBot, which doesn't subclass commands.Bot.
	cog = client.get_cog("Ticket") if isinstance(client, commands.bot.BotBase) else None
	return cog if isinstance(cog, Ticket) else None


def _label(text: object, default: str) -> str:
	"""A button label from a localized string, or ``default`` if the key is missing."""
	return str(text) if text and not str(text).startswith("localizer") else default


class TicketLauncherView(discord.ui.View):
	def __init__(self, button_label: str = "Open Ticket"):
		super().__init__(timeout=None)
		self.open_button.label = button_label

	@discord.ui.button(
		style=discord.ButtonStyle.primary,
		label="Open Ticket",
		custom_id=TICKET_OPEN_ID,
		emoji="🎫",
	)
	async def open_button(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if not cog:
			payload = await interaction.client.custom_response.get_message(  # type: ignore
				"ticket.errors.unavailable", interaction
			)
			if isinstance(payload, dict):
				return await interaction.response.send_message(**payload, ephemeral=True)
			return await interaction.response.send_message(content=str(payload), ephemeral=True)
		modal = await cog.create_ticket_modal(interaction)
		await interaction.response.send_modal(modal)


class ActiveTicketControlsView(discord.ui.View):
	def __init__(
		self,
		*,
		archive_label: str = "Archive",
		close_label: str = "Close",
		save_label: str = "Save Transcript",
	):
		super().__init__(timeout=None)
		self.archive_btn.label = archive_label
		self.close_btn.label = close_label
		self.save_btn.label = save_label

	@discord.ui.button(
		label="Archive",
		style=discord.ButtonStyle.blurple,
		custom_id=TICKET_ARCHIVE_ID,
		emoji="📦",
	)
	async def archive_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if cog:
			with api_actor(interaction.user.id):
				await cog.handle_archive_action(interaction)

	@discord.ui.button(
		label="Close",
		style=discord.ButtonStyle.danger,
		custom_id=TICKET_CLOSE_ID,
		emoji="📪",
	)
	async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if cog:
			with api_actor(interaction.user.id):
				await cog.handle_close_action(interaction)

	@discord.ui.button(
		label="Save Transcript",
		style=discord.ButtonStyle.secondary,
		custom_id=TICKET_SAVE_ID,
		emoji="💾",
	)
	async def save_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if cog:
			with api_actor(interaction.user.id):
				await cog.handle_save_action(interaction)


class ArchivedTicketControlsView(discord.ui.View):
	def __init__(
		self,
		*,
		close_label: str = "Close",
		reopen_label: str = "Reopen",
		save_label: str = "Save Transcript",
	):
		super().__init__(timeout=None)
		self.close_btn.label = close_label
		self.reopen_btn.label = reopen_label
		self.save_btn.label = save_label

	@discord.ui.button(
		label="Close",
		style=discord.ButtonStyle.danger,
		custom_id=TICKET_CLOSE_ID,
		emoji="📪",
	)
	async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if cog:
			with api_actor(interaction.user.id):
				await cog.handle_close_action(interaction)

	@discord.ui.button(
		label="Reopen",
		style=discord.ButtonStyle.success,
		custom_id=TICKET_REOPEN_ID,
		emoji="🔁",
	)
	async def reopen_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if cog:
			with api_actor(interaction.user.id):
				await cog.handle_reopen_action(interaction)

	@discord.ui.button(
		label="Save Transcript",
		style=discord.ButtonStyle.secondary,
		custom_id=TICKET_SAVE_ID,
		emoji="💾",
	)
	async def save_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
		cog = _ticket_cog(interaction)
		if cog:
			with api_actor(interaction.user.id):
				await cog.handle_save_action(interaction)


class Ticket(commands.Cog, name="Ticket"):
	def __init__(self, bot: Bot):
		self.bot = bot
		self.config = ticket_config_setting(bot.settings, bot.api, bot)
		self._panel_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
		# shortcut: what each guild's panel last showed. Lost on restart, so every panel is edited once after one. Store it
		# in the API if those edits hit the rate limits.
		self._panel_texts: dict[int, tuple[str | None, str | None, str | None]] = {}
		self._background: set[asyncio.Task[None]] = set()
		self._create_locks: dict[tuple[int, int], asyncio.Lock] = {}
		self._create_users: dict[tuple[int, int], int] = {}

	async def cog_load(self):
		self.bot.add_view(TicketLauncherView())
		self.bot.add_view(ActiveTicketControlsView())
		self.bot.add_view(ArchivedTicketControlsView())
		# The configurations may have been preloaded before this cog loaded (a reload), so catch up on what changed.
		for guild_id, config in self.config.cache.items():
			if config is not None and self.panel_outdated(guild_id, config):
				self.schedule_reconcile(guild_id)

	async def cog_unload(self) -> None:
		for task in self._background:
			task.cancel()

	def panel_outdated(self, guild_id: int, config: TicketConfigState) -> bool:
		"""Whether the guild's ticket panel has to be posted, moved, deleted or edited."""
		return needs_reconcile(config) or (
			config.panel_message_id is not None and self._panel_texts.get(guild_id) != _panel_text(config)
		)

	def _spawn(self, coro: Awaitable[None]) -> None:
		async def runner() -> None:
			with api_actor(None):
				try:
					await coro
				except Exception:
					logger.exception("Ticket panel background task failed")

		task = asyncio.create_task(runner())
		self._background.add(task)
		task.add_done_callback(self._background.discard)

	def schedule_reconcile(self, guild_id: int) -> None:
		"""Reconcile the guild's ticket panel in the background, if this instance handles the guild's shard."""
		if is_guild_on_shard(self.bot, guild_id):
			self._spawn(self.reconcile(guild_id))

	async def reconcile(self, guild_id: int) -> None:
		"""Make the ticket panel match the configuration: delete one that's in the wrong place, post a missing one,
		edit one whose text changed.

		If the bot can't post in the panel's channel, it clears the channel, so the dashboard shows there is no panel.

		Args:
			guild_id: The guild.
		"""
		await self.bot.wait_until_ready()
		guild = self.bot.get_guild(guild_id)
		if guild is None:
			return
		async with self._panel_locks[guild_id]:
			config = await self.config.get(guild_id)
			if config is None or not self.panel_outdated(guild_id, config):
				return
			if not needs_reconcile(config):
				await self._edit_panel(guild, config)
				return
			if config.panel_message_id is not None:
				# Recorded before deleting, so `on_raw_message_delete` doesn't take it for a panel deleted by hand.
				await self._record_panel(guild_id, None)
				await self._delete_panel(guild, config)
			channel_id = _panel_channel(config)
			if channel_id is None:
				return
			message = await self._post_panel(guild, channel_id, config)
			if message is None:
				await self._clear_panel_channel(guild_id)
			else:
				self._panel_texts[guild_id] = _panel_text(config)
				await self._record_panel(guild_id, message)

	async def _record_panel(self, guild_id: int, message: discord.Message | None) -> None:
		stored = await self.bot.api.tickets.set_panel_message(
			guild_id, message.channel.id if message else None, message.id if message else None
		)
		self.config.remember(guild_id, stored)

	async def _clear_panel_channel(self, guild_id: int) -> None:
		stored = await self.bot.api.tickets.update_config(guild_id, TicketConfigUpdate(panel_channel_id=None))
		self.config.remember(guild_id, stored)

	async def _delete_panel(self, guild: discord.Guild, config: TicketConfigState) -> None:
		channel = guild.get_channel(config.panel_message_channel_id or 0)
		if isinstance(channel, discord.TextChannel) and config.panel_message_id is not None:
			try:
				await channel.get_partial_message(config.panel_message_id).delete()
			except discord.HTTPException:
				pass  # already gone, or no longer ours to delete

	async def _edit_panel(self, guild: discord.Guild, config: TicketConfigState) -> None:
		channel = guild.get_channel(config.panel_message_channel_id or 0)
		if not isinstance(channel, discord.TextChannel) or config.panel_message_id is None:
			return
		self._panel_texts[guild.id] = _panel_text(config)
		view = (await self._panel_message(guild, config)).get("view")
		try:
			await channel.get_partial_message(config.panel_message_id).edit(
				view=view, allowed_mentions=discord.AllowedMentions.none()
			)
		except discord.NotFound:
			await self._clear_panel_channel(guild.id)  # deleted by hand while the bot was offline
		except discord.HTTPException:
			logger.warning(f"Couldn't edit the ticket panel in {guild.id}", exc_info=True)

	async def _panel_message(self, guild: discord.Guild, config: TicketConfigState) -> dict[str, Any]:
		"""The panel's send arguments: the guild's own text, or the default one while it has none."""
		view = await self.create_launcher_view(guild, config.panel_button)
		if config.panel_title or config.panel_description:
			parts = (f"# {config.panel_title}" if config.panel_title else None, config.panel_description)
			body = "\n".join(part for part in parts if part)
			payload = await self.bot.custom_response.get_message("ticket.custom_panel", guild, body=body)
		else:
			payload = await self.bot.custom_response.get_message("ticket.panel", guild)
		kwargs: dict[str, Any] = {"content": str(payload)}
		if isinstance(payload, dict):
			kwargs = {k: v for k, v in payload.items() if k in VALID_SEND_KWARGS}
		kwargs["view"] = self.bot.custom_response.merge_views(view, kwargs.get("view"))
		kwargs["allowed_mentions"] = discord.AllowedMentions.none()
		return kwargs

	async def _post_panel(
		self, guild: discord.Guild, channel_id: int, config: TicketConfigState
	) -> discord.Message | None:
		channel = guild.get_channel(channel_id)
		if not isinstance(channel, discord.TextChannel):
			logger.warning(f"Clearing the ticket panel channel in {guild.id}: no text channel {channel_id}")
			return None
		try:
			return await channel.send(**await self._panel_message(guild, config))
		except discord.HTTPException:
			logger.warning(
				f"Clearing the ticket panel channel in {guild.id}: can't post in {channel_id}", exc_info=True
			)
			return None

	async def _panel_deleted_by_hand(self, guild_id: int | None, message_ids: set[int]) -> None:
		config = self.config.cache.get(guild_id or 0)
		if guild_id is not None and config is not None and config.panel_message_id in message_ids:
			with api_actor(None):
				await self._clear_panel_channel(guild_id)

	@commands.Cog.listener()
	async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
		await self._panel_deleted_by_hand(payload.guild_id, {payload.message_id})

	@commands.Cog.listener()
	async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent) -> None:
		await self._panel_deleted_by_hand(payload.guild_id, payload.message_ids)

	async def create_launcher_view(
		self, guild: discord.Guild | None = None, button_label: str | None = None
	) -> TicketLauncherView:
		if not button_label:
			panel_data = await self.bot.custom_response.get_message("ticket.panel", guild)
			if isinstance(panel_data, dict) and "button" in panel_data:
				button_label = str(panel_data["button"])
			if not button_label:
				lbl = await self.bot.custom_response.get_message("ticket.buttons.open", guild)
				button_label = _label(lbl, "Open Ticket")
		return TicketLauncherView(button_label=button_label)

	async def create_controls_view(
		self, guild: discord.Guild | None = None, is_archived: bool = False
	) -> discord.ui.View:
		if is_archived:
			close_lbl = await self.bot.custom_response.get_message("ticket.buttons.close", guild)
			reopen_lbl = await self.bot.custom_response.get_message("ticket.buttons.reopen", guild)
			save_lbl = await self.bot.custom_response.get_message("ticket.buttons.save", guild)
			return ArchivedTicketControlsView(
				close_label=_label(close_lbl, "Close"),
				reopen_label=_label(reopen_lbl, "Reopen"),
				save_label=_label(save_lbl, "Save Transcript"),
			)
		arch_lbl = await self.bot.custom_response.get_message("ticket.buttons.archive", guild)
		close_lbl = await self.bot.custom_response.get_message("ticket.buttons.close", guild)
		save_lbl = await self.bot.custom_response.get_message("ticket.buttons.save", guild)
		return ActiveTicketControlsView(
			archive_label=_label(arch_lbl, "Archive"),
			close_label=_label(close_lbl, "Close"),
			save_label=_label(save_lbl, "Save Transcript"),
		)

	async def send_response(
		self,
		key: str,
		target: discord.Interaction | discord.abc.Messageable,
		*,
		ephemeral: bool = False,
		file: discord.File | None = None,
		view: discord.ui.View | discord.ui.LayoutView | None = None,
		**kwargs: Any,
	) -> discord.Message | discord.InteractionCallbackResponse[Any] | None:
		context: Any = (
			target.guild
			if isinstance(target, (discord.Interaction, discord.abc.GuildChannel)) and target.guild
			else target
		)
		payload = await self.bot.custom_response.get_message(key, context, **kwargs)

		send_kwargs: dict[str, Any] = {}
		if file is not None:
			send_kwargs["file"] = file
		if view is not None:
			send_kwargs["view"] = view

		if isinstance(payload, dict):
			if "view" in payload and "view" in send_kwargs:
				send_kwargs["view"] = self.bot.custom_response.merge_views(send_kwargs["view"], payload.pop("view"))
			send_kwargs.update(payload)
		elif isinstance(payload, str):
			send_kwargs["content"] = payload

		if isinstance(target, discord.Interaction):
			if target.response.is_done():
				return await target.followup.send(**send_kwargs, ephemeral=ephemeral)
			return await target.response.send_message(**send_kwargs, ephemeral=ephemeral)
		return await target.send(**send_kwargs)

	async def _string(self, key: str, guild: discord.Guild, **kwargs: Any) -> str:
		text = await self.bot.custom_response.get_message(f"ticket.strings.{key}", guild, **kwargs)
		return text if isinstance(text, str) else key

	async def get_ticket_config(self, guild_id: int) -> TicketConfigState | None:
		return await self.config.get(guild_id)

	async def get_ticket(self, channel_id: int) -> TicketRecord | None:
		return await self.bot.api.tickets.in_channel(channel_id)

	async def get_active_ticket_count(self, guild_id: int, user_id: int) -> int:
		return await self.bot.api.tickets.open_count(guild_id, user_id)

	async def can_manage_ticket(self, interaction: discord.Interaction, ticket_row: TicketRecord) -> bool:
		if not interaction.guild or not isinstance(interaction.user, discord.Member):
			return False
		if interaction.user.id == ticket_row.user_id:
			return True
		if interaction.user.guild_permissions.administrator or interaction.user.guild_permissions.manage_channels:
			return True
		cfg = await self.get_ticket_config(interaction.guild.id)
		if cfg and cfg.support_role_id:
			role_id = cfg.support_role_id
			if any(r.id == role_id for r in interaction.user.roles):
				return True
		return False

	async def create_ticket_modal(self, interaction: discord.Interaction) -> TicketModal:
		context: Any = interaction.guild or interaction
		title = await self.bot.custom_response.get_message("ticket.modal.title", context)
		topic_label = await self.bot.custom_response.get_message("ticket.modal.topic_label", context)
		topic_placeholder = await self.bot.custom_response.get_message("ticket.modal.topic_placeholder", context)
		desc_label = await self.bot.custom_response.get_message("ticket.modal.desc_label", context)
		desc_placeholder = await self.bot.custom_response.get_message("ticket.modal.desc_placeholder", context)

		cfg = await self.get_ticket_config(interaction.guild.id) if interaction.guild else None
		topic_min = 3
		topic_max = 100
		desc_min = 10
		desc_max = 1800

		if cfg:
			topic_min, topic_max = cfg.topic_min_length, cfg.topic_max_length
			desc_min, desc_max = cfg.description_min_length, cfg.description_max_length

		return TicketModal(
			cog=self,
			title=str(title) if title and not str(title).startswith("localizer") else "Open a Ticket",
			topic_label=str(topic_label)
			if topic_label and not str(topic_label).startswith("localizer")
			else "Topic / Subject",
			topic_placeholder=str(topic_placeholder)
			if topic_placeholder and not str(topic_placeholder).startswith("localizer")
			else "Brief summary of the issue",
			desc_label=str(desc_label) if desc_label and not str(desc_label).startswith("localizer") else "Description",
			desc_placeholder=str(desc_placeholder)
			if desc_placeholder and not str(desc_placeholder).startswith("localizer")
			else "Please provide a detailed explanation of your issue...",
			topic_min_length=topic_min,
			topic_max_length=topic_max,
			desc_min_length=desc_min,
			desc_max_length=desc_max,
		)

	async def export_transcript(self, channel: discord.abc.GuildChannel | discord.Thread, ticket_id: int) -> str:
		transcript_str = ""
		if isinstance(channel, discord.TextChannel):
			try:
				res = await chat_exporter.export(
					channel=channel,
					tz_info="UTC",
					bot=self.bot,
				)
				if isinstance(res, str):
					transcript_str = res
			except (discord.DiscordException, OSError, ValueError) as e:
				logger.warning(f"chat_exporter failed for #{channel.name}: {e}")

		if not transcript_str:
			lines = [
				f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Ticket #{ticket_id}</title></head>",
				f"<body><h1>Ticket #{ticket_id} - #{html.escape(getattr(channel, 'name', 'ticket'))}</h1><ul>",
			]
			if isinstance(channel, discord.TextChannel):
				try:
					async for msg in channel.history(limit=500, oldest_first=True):
						author_str = html.escape(f"{msg.author.display_name} ({msg.author.id})")
						content_str = html.escape(msg.clean_content)
						att_parts = [f"<br>[Attachment: {html.escape(att.filename)}]" for att in msg.attachments]
						att_str = "".join(att_parts)
						lines.append(
							f"<li><strong>{author_str}</strong> [{msg.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')}]: {content_str}{att_str}</li>"
						)
				except (discord.DiscordException, OSError) as e:
					logger.debug("Failed reading message history for fallback transcript: %s", e)
			lines.append("</ul></body></html>")
			transcript_str = "\n".join(lines)

		return transcript_str

	async def handle_ticket_create(self, interaction: discord.Interaction, topic: str, description: str):
		assert interaction.guild is not None
		assert isinstance(interaction.user, discord.Member)
		await interaction.response.defer(thinking=True, ephemeral=True)
		# One creation per member at a time, so quick double submits can't pass the open ticket limit together.
		key = (interaction.guild.id, interaction.user.id)
		lock = self._create_locks.setdefault(key, asyncio.Lock())
		# Counts the holder and every waiter: `lock.locked()` is False while a woken waiter has yet to take the lock,
		# so dropping the lock then would let a later submit make a new one and run alongside that waiter.
		self._create_users[key] = self._create_users.get(key, 0) + 1
		try:
			async with lock:
				return await self._create_ticket(interaction, topic, description)
		finally:
			self._create_users[key] -= 1
			if not self._create_users[key]:
				del self._create_users[key], self._create_locks[key]

	async def _create_ticket(self, interaction: discord.Interaction, topic: str, description: str):
		assert interaction.guild is not None
		assert isinstance(interaction.user, discord.Member)

		cfg = await self.get_ticket_config(interaction.guild.id)
		if cfg and not cfg.enabled:
			return await self.send_response("ticket.errors.disabled", interaction, ephemeral=True)

		max_tickets = cfg.max_tickets if cfg else 1
		if max_tickets > 0:
			count = await self.get_active_ticket_count(interaction.guild.id, interaction.user.id)
			if count >= max_tickets:
				return await self.send_response(
					"ticket.errors.already_open", interaction, count=count, limit=max_tickets, ephemeral=True
				)

		category: discord.CategoryChannel | None = None
		if cfg and cfg.category_id:
			cat = interaction.guild.get_channel(cfg.category_id)
			if isinstance(cat, discord.CategoryChannel):
				category = cat

		if not category:
			category_name = await self._string("category_name", interaction.guild)
			category = discord.utils.get(interaction.guild.categories, name=category_name)
			if not category and interaction.guild.me:
				try:
					cat_overwrites: dict[
						discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite
					] = {
						interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
						interaction.guild.me: discord.PermissionOverwrite(
							view_channel=True,
							send_messages=True,
							manage_channels=True,
							manage_permissions=True,
							read_message_history=True,
							attach_files=True,
							embed_links=True,
						),
					}
					category = await interaction.guild.create_category(
						name=category_name,
						overwrites=cat_overwrites,
						reason=await self._string("category_reason", interaction.guild),
					)
				except discord.Forbidden:
					return await self.send_response("ticket.errors.bot_perms", interaction, ephemeral=True)

		clean_username = re.sub(r"[^a-zA-Z0-9_-]", "", interaction.user.name.lower().replace(" ", "-"))[:20] or "user"
		channel_name = f"ticket-{clean_username}"

		opener_target: discord.Role | discord.Member | discord.Object = interaction.user

		ch_overwrites: dict[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite] = {
			interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
			opener_target: discord.PermissionOverwrite(
				view_channel=True,
				send_messages=True,
				read_message_history=True,
				attach_files=True,
				embed_links=True,
			),
		}
		if interaction.guild.me:
			ch_overwrites[interaction.guild.me] = discord.PermissionOverwrite(
				view_channel=True,
				send_messages=True,
				manage_channels=True,
				manage_permissions=True,
				read_message_history=True,
				attach_files=True,
				embed_links=True,
			)

		if cfg and cfg.support_role_id:
			support_role = interaction.guild.get_role(cfg.support_role_id)
			if support_role:
				ch_overwrites[support_role] = discord.PermissionOverwrite(
					view_channel=True,
					send_messages=True,
					read_message_history=True,
					attach_files=True,
					embed_links=True,
				)

		try:
			ticket_channel = await interaction.guild.create_text_channel(
				name=channel_name,
				category=category,
				overwrites=ch_overwrites,
				reason=await self._string("open_reason", interaction.guild, user=interaction.user),
			)
		except discord.Forbidden:
			return await self.send_response("ticket.errors.bot_perms", interaction, ephemeral=True)

		opened = await self.bot.api.tickets.open(
			interaction.guild.id,
			TicketOpen(channel_id=ticket_channel.id, user_id=interaction.user.id, title=topic, description=description),
		)
		ticket_id = opened.id

		controls_view = await self.create_controls_view(interaction.guild, is_archived=False)
		await self.send_response(
			"ticket.created.message",
			ticket_channel,
			member=interaction.user,
			channel=ticket_channel,
			topic=topic,
			description=description,
			ticket_id=ticket_id,
			view=controls_view,
		)

		if cfg and cfg.log_channel_id:
			log_ch = interaction.guild.get_channel(cfg.log_channel_id)
			if isinstance(log_ch, discord.abc.Messageable):
				try:
					await self.send_response(
						"ticket.logs.created",
						log_ch,
						member=interaction.user,
						channel=ticket_channel,
						topic=topic,
						ticket_id=ticket_id,
					)
				except discord.HTTPException as e:
					logger.warning(f"Failed to send ticket create log: {e}")

		await self.send_response(
			"ticket.created.ephemeral",
			interaction,
			channel=ticket_channel,
			ephemeral=True,
		)

	async def handle_archive_action(self, interaction: discord.Interaction):
		assert interaction.guild is not None
		if not interaction.channel:
			return

		ticket = await self.get_ticket(interaction.channel.id)
		if not ticket:
			return await self.send_response("ticket.errors.not_ticket", interaction, ephemeral=True)

		if not await self.can_manage_ticket(interaction, ticket):
			return await self.send_response("ticket.errors.no_permission", interaction, ephemeral=True)

		if not interaction.response.is_done():
			await interaction.response.defer()

		if interaction.message is not None:
			try:
				v2_view = discord.ui.LayoutView.from_message(interaction.message)
				for item in v2_view.walk_children():
					if isinstance(item, discord.ui.Button):
						item.disabled = True
				await interaction.message.edit(view=v2_view)
			except (discord.HTTPException, TypeError, ValueError, AttributeError) as e:
				logger.debug("Failed to disable buttons on archive message: %s", e)

		opener = interaction.guild.get_member(ticket.user_id)
		if not opener:
			try:
				opener = await interaction.guild.fetch_member(ticket.user_id)
			except discord.HTTPException:
				opener = None
		if opener and isinstance(interaction.channel, discord.TextChannel):
			try:
				await interaction.channel.set_permissions(
					opener, send_messages=False, view_channel=True, read_message_history=True
				)
			except discord.HTTPException as e:
				logger.warning(f"Failed to set opener permissions on archive: {e}")

		await self.bot.api.tickets.archive(interaction.guild.id, ticket.id)

		if isinstance(interaction.channel, discord.abc.Messageable):
			controls_view = await self.create_controls_view(interaction.guild, is_archived=True)
			await self.send_response(
				"ticket.actions.archived",
				interaction.channel,
				author=interaction.user,
				ticket_id=ticket.id,
				view=controls_view,
			)

		cfg = await self.get_ticket_config(interaction.guild.id)
		if cfg and cfg.log_channel_id:
			log_ch = interaction.guild.get_channel(cfg.log_channel_id)
			if isinstance(log_ch, discord.abc.Messageable):
				try:
					await self.send_response(
						"ticket.logs.archived",
						log_ch,
						actor=interaction.user,
						ticket_user_id=ticket.user_id,
						channel=interaction.channel,
						ticket_id=ticket.id,
					)
				except discord.HTTPException as e:
					logger.warning(f"Failed to send archive log: {e}")

	async def handle_reopen_action(self, interaction: discord.Interaction):
		assert interaction.guild is not None
		if not interaction.channel:
			return

		ticket = await self.get_ticket(interaction.channel.id)
		if not ticket:
			return await self.send_response("ticket.errors.not_ticket", interaction, ephemeral=True)

		if not await self.can_manage_ticket(interaction, ticket):
			return await self.send_response("ticket.errors.no_permission", interaction, ephemeral=True)

		if not interaction.response.is_done():
			await interaction.response.defer()

		if interaction.message is not None:
			try:
				v2_view = discord.ui.LayoutView.from_message(interaction.message)
				for item in v2_view.walk_children():
					if isinstance(item, discord.ui.Button):
						item.disabled = True
				await interaction.message.edit(view=v2_view)
			except (discord.HTTPException, TypeError, ValueError, AttributeError) as e:
				logger.debug(f"Failed to disable buttons on reopen message: {e}")

		opener = interaction.guild.get_member(ticket.user_id)
		if not opener:
			try:
				opener = await interaction.guild.fetch_member(ticket.user_id)
			except discord.HTTPException:
				opener = None
		if opener and isinstance(interaction.channel, discord.TextChannel):
			try:
				await interaction.channel.set_permissions(
					opener, send_messages=True, view_channel=True, read_message_history=True
				)
			except discord.HTTPException as e:
				logger.warning(f"Failed to restore opener permissions on reopen: {e}")

		await self.bot.api.tickets.reopen(interaction.guild.id, ticket.id)

		if isinstance(interaction.channel, discord.abc.Messageable):
			controls_view = await self.create_controls_view(interaction.guild, is_archived=False)
			await self.send_response(
				"ticket.actions.reopened",
				interaction.channel,
				author=interaction.user,
				ticket_id=ticket.id,
				view=controls_view,
			)

		cfg = await self.get_ticket_config(interaction.guild.id)
		if cfg and cfg.log_channel_id:
			log_ch = interaction.guild.get_channel(cfg.log_channel_id)
			if isinstance(log_ch, discord.abc.Messageable):
				try:
					await self.send_response(
						"ticket.logs.reopened",
						log_ch,
						actor=interaction.user,
						ticket_user_id=ticket.user_id,
						channel=interaction.channel,
						ticket_id=ticket.id,
					)
				except discord.HTTPException as e:
					logger.warning(f"Failed to send reopen log: {e}")

	async def handle_save_action(self, interaction: discord.Interaction):
		assert interaction.guild is not None
		if not isinstance(interaction.channel, (discord.abc.GuildChannel, discord.Thread)):
			return await self.send_response("ticket.errors.unavailable", interaction, ephemeral=True)

		ticket = await self.get_ticket(interaction.channel.id)
		if not ticket:
			return await self.send_response("ticket.errors.not_ticket", interaction, ephemeral=True)

		if not await self.can_manage_ticket(interaction, ticket):
			return await self.send_response("ticket.errors.no_permission", interaction, ephemeral=True)

		if not interaction.response.is_done():
			await interaction.response.defer()

		transcript = await self.export_transcript(interaction.channel, ticket.id)

		ch_name = interaction.channel.name
		file_to_send = discord.File(io.BytesIO(transcript.encode("utf-8")), filename=f"transcript-{ch_name}.html")

		cfg = await self.get_ticket_config(interaction.guild.id)
		if cfg and cfg.log_channel_id:
			log_ch = interaction.guild.get_channel(cfg.log_channel_id)
			if isinstance(log_ch, discord.abc.Messageable):
				log_file = discord.File(io.BytesIO(transcript.encode("utf-8")), filename=f"transcript-{ch_name}.html")
				try:
					await self.send_response(
						"ticket.logs.saved",
						log_ch,
						actor=interaction.user,
						ticket_user_id=ticket.user_id,
						channel=interaction.channel,
						ticket_id=ticket.id,
						file=log_file,
					)
				except discord.HTTPException as e:
					logger.warning(f"Failed to send save transcript log: {e}")

		await self.send_response(
			"ticket.actions.saved",
			interaction,
			file=file_to_send,
		)

	async def handle_close_action(self, interaction: discord.Interaction):
		assert interaction.guild is not None
		if not isinstance(interaction.channel, (discord.abc.GuildChannel, discord.Thread)):
			return await self.send_response("ticket.errors.unavailable", interaction, ephemeral=True)

		ticket = await self.get_ticket(interaction.channel.id)
		if not ticket:
			return await self.send_response("ticket.errors.not_ticket", interaction, ephemeral=True)

		if not await self.can_manage_ticket(interaction, ticket):
			return await self.send_response("ticket.errors.no_permission", interaction, ephemeral=True)

		if not interaction.response.is_done():
			await interaction.response.defer()

		if interaction.message is not None:
			try:
				v2_view = discord.ui.LayoutView.from_message(interaction.message)
				for item in v2_view.walk_children():
					if isinstance(item, discord.ui.Button):
						item.disabled = True
				await interaction.message.edit(view=v2_view)
			except (discord.HTTPException, TypeError, ValueError, AttributeError) as e:
				logger.debug("Failed to disable buttons on close message: %s", e)

		await self.send_response(
			"ticket.actions.closed.generating",
			interaction,
		)

		transcript = await self.export_transcript(interaction.channel, ticket.id)

		await self.bot.api.tickets.close(interaction.guild.id, ticket.id, interaction.user.id)

		ch_name = interaction.channel.name
		cfg = await self.get_ticket_config(interaction.guild.id)

		if cfg and cfg.log_channel_id:
			log_ch = interaction.guild.get_channel(cfg.log_channel_id)
			if isinstance(log_ch, discord.abc.Messageable):
				log_file = discord.File(io.BytesIO(transcript.encode("utf-8")), filename=f"transcript-{ch_name}.html")
				try:
					await self.send_response(
						"ticket.logs.closed",
						log_ch,
						actor=interaction.user,
						ticket_user_id=ticket.user_id,
						channel=interaction.channel,
						topic=ticket.title,
						ticket_id=ticket.id,
						file=log_file,
					)
				except discord.HTTPException as e:
					logger.warning(f"Failed to send close log: {e}")

		if cfg is None or cfg.dm_transcript:
			opener = interaction.guild.get_member(ticket.user_id)
			if not opener:
				try:
					opener = await self.bot.fetch_user(ticket.user_id)
				except discord.HTTPException:
					opener = None
			if opener:
				dm_file = discord.File(io.BytesIO(transcript.encode("utf-8")), filename=f"transcript-{ch_name}.html")
				try:
					await self.send_response(
						"ticket.dm.closed",
						opener,
						guild=interaction.guild,
						channel_name=ch_name,
						file=dm_file,
					)
				except discord.HTTPException as e:
					logger.debug(f"Could not DM user {ticket.user_id}: {e}")

		if isinstance(interaction.channel, discord.abc.GuildChannel):
			try:
				await interaction.channel.delete(
					reason=await self._string("close_reason", interaction.guild, user=interaction.user)
				)
			except discord.HTTPException as e:
				logger.warning(f"Failed to delete ticket channel: {e}")

	@commands.Cog.listener()
	async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
		await self.bot.api.tickets.channel_deleted(channel.id)


async def setup(bot: Bot):
	await bot.add_cog(Ticket(bot))
