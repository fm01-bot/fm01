from __future__ import annotations

import copy
import datetime
from collections.abc import Mapping
from logging import getLogger
from typing import TYPE_CHECKING, Any

import discord
from args import AutoModAction, AutoModRule, Invite, Message
from args.channel import convert_to_custom_channel
from discord.ext import commands
from helpers import custom_response

if TYPE_CHECKING:
	from core import Bot

from cogs.log.audit import UnknownActor, find_audit_entry, find_overwrite_audit_entry, format_overwrite_diff, user_arg
from cogs.log.settings import LogSettings

logger = getLogger(__name__)


class Logging(commands.Cog, name="Logging"):
	def __init__(self, client: Bot):
		self.client = client
		self.custom_response = custom_response.CustomResponse(client, "log")
		self.config = LogSettings(client)

	@staticmethod
	def _event_channel_ids(guild: discord.Guild, kwargs: Mapping[str, Any]) -> tuple[int | None, int | None]:
		"""Extract the source channel ID (and thread parent ID, if any) from event kwargs."""
		source_id = kwargs.get("source_channel_id")
		if isinstance(source_id, int):
			ch = guild.get_channel_or_thread(source_id)
			parent = getattr(ch, "parent_id", None) if ch is not None else None
			return source_id, parent if isinstance(parent, int) else None
		for candidate_key in ("channel", "thread", "after", "before", "message"):
			obj = kwargs.get(candidate_key)
			if obj is None:
				continue
			if candidate_key == "message" or hasattr(obj, "channel"):
				ch_obj = getattr(obj, "channel", None)
				if ch_obj is not None and isinstance(getattr(ch_obj, "id", None), int):
					parent = getattr(ch_obj, "parent_id", None)
					return ch_obj.id, parent if isinstance(parent, int) else None
			ch_id = getattr(obj, "id", None)
			if candidate_key in ("channel", "thread") and isinstance(ch_id, int):
				parent = getattr(obj, "parent_id", None)
				return ch_id, parent if isinstance(parent, int) else None
		return None, None

	async def _send(self, guild: discord.Guild, event_name: str, key: str, /, **kwargs: Any):
		"""Resolve the localized payload and send it to the configured log channel.

		Args:
			guild: The guild the event occurred in.
			event_name: The event name as stored in the ``modules`` column (e.g. ``on_message_delete``).
			key: The full localization key (e.g. ``log.on_message_delete.delete``).
			**kwargs: Formatting variables, converted to custom args where applicable.

		"""
		source_channel_id = kwargs.pop("source_channel_id", None)
		cfg = await self.config.get(guild.id)
		if not cfg or not cfg.is_enabled(event_name):
			return

		ev_channel_id, ev_parent_id = self._event_channel_ids(guild, {**kwargs, "source_channel_id": source_channel_id})
		if cfg.is_channel_excluded(ev_channel_id, ev_parent_id):
			return

		channel_id = cfg.channel_for(event_name)
		if not channel_id:
			return

		channel = guild.get_channel_or_thread(channel_id)
		if not isinstance(channel, discord.abc.Messageable):
			return

		unnamed = [name for name, value in kwargs.items() if isinstance(value, UnknownActor) and not value.name]
		if unnamed:
			unknown = UnknownActor(str(await self.custom_response.get_message("log.unknown_user", guild)))
			kwargs.update(dict.fromkeys(unnamed, unknown))

		payload = await self.custom_response.get_message(key, guild, convert_embeds=True, **kwargs)
		if not isinstance(payload, dict):
			return

		try:
			await channel.send(**payload)
		except discord.HTTPException:
			logger.debug(f"Failed to send log in {channel_id} for guild {guild.id}")

	async def _author(self, guild: discord.Guild, user_id: int) -> discord.Member | discord.User | None:
		"""Find a message's author, also when they aren't cached or have left the guild."""
		if user := guild.get_member(user_id) or self.client.get_user(user_id):
			return user
		try:
			return await self.client.fetch_user(user_id)
		except discord.HTTPException:
			return None

	async def on_message_delete(self, message: discord.Message):
		if not message.guild or message.author.bot:
			return

		entry = await find_audit_entry(
			message.guild,
			discord.AuditLogAction.message_delete,
			message.author,
			channel=message.channel,
			within=4.0,
			retry=False,
		)
		deleted_by = user_arg(entry.user) if entry and entry.user else user_arg(message.author)

		await self._send(
			message.guild,
			"on_message_delete",
			"log.on_message_delete.delete",
			message=Message.from_message(message),
			deleted_by=deleted_by,
		)

	@commands.Cog.listener()
	async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent):
		if not payload.guild_id or not payload.message_ids:
			return

		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return
		channel = guild.get_channel_or_thread(payload.channel_id)
		if not channel:
			return

		await self._send(
			guild,
			"on_bulk_message_delete",
			"log.on_bulk_message_delete.delete",
			channel=convert_to_custom_channel(channel),
			count=len(payload.message_ids),
		)

	@commands.Cog.listener()
	async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
		if not payload.guild_id:
			return

		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return

		if payload.cached_message:
			await self.on_message_delete(payload.cached_message)
			return

		snapshot = await self.client.message_buffer.get_message(payload.channel_id, payload.message_id)
		if not snapshot:
			return

		channel = guild.get_channel_or_thread(payload.channel_id)
		author_id = snapshot.get("author_id", 0)
		author = await self._author(guild, author_id)
		deleted_by = user_arg(author) if author else UnknownActor(snapshot.get("author_name", ""))

		entry = await find_audit_entry(
			guild,
			discord.AuditLogAction.message_delete,
			target=discord.Object(author_id),
			channel=channel,
			within=4.0,
			retry=False,
		)
		if entry and entry.user:
			deleted_by = user_arg(entry.user)

		msg_arg = Message.from_snapshot(snapshot, guild=guild, channel=channel, author=author)
		await self._send(
			guild,
			"on_message_delete",
			"log.on_message_delete.delete",
			source_channel_id=payload.channel_id,
			message=msg_arg,
			deleted_by=deleted_by,
		)

	@commands.Cog.listener()
	async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
		guild_id = payload.data.get("guild_id")
		if not guild_id:
			return
		guild = self.client.get_guild(int(guild_id))
		if not guild:
			return

		new_content = payload.data.get("content")
		if new_content is None:
			return

		channel = guild.get_channel_or_thread(payload.channel_id)
		snapshot = await self.client.message_buffer.get_message(payload.channel_id, payload.message_id)
		if snapshot:
			old_content = snapshot.get("content", "")
			if old_content == new_content:
				return
			author = await self._author(guild, snapshot.get("author_id", 0))
			before_msg = Message.from_snapshot(snapshot, guild=guild, channel=channel, author=author)
			after_snapshot = dict(snapshot)
			after_snapshot["content"] = new_content
			after_msg = Message.from_snapshot(after_snapshot, guild=guild, channel=channel, author=author)
		elif payload.cached_message and not payload.cached_message.author.bot:
			if payload.cached_message.content == new_content:
				return
			before_msg = Message.from_message(payload.cached_message)
			after_msg = Message.from_snapshot(
				{
					"id": payload.message_id,
					"content": new_content,
					"author_id": payload.cached_message.author.id,
					"author_name": str(payload.cached_message.author),
				},
				guild=guild,
				channel=channel,
			)
		else:
			return

		await self._send(
			guild,
			"on_message_edit",
			"log.on_message_edit.content",
			source_channel_id=payload.channel_id,
			before=before_msg,
			after=after_msg,
		)

	@commands.Cog.listener()
	async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
		entry = await find_audit_entry(channel.guild, discord.AuditLogAction.channel_create, channel)
		created_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(
			channel.guild,
			"on_guild_channel_create",
			"log.on_guild_channel_create.create",
			channel=convert_to_custom_channel(channel),
			created_by=created_by,
		)

	@commands.Cog.listener()
	async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
		entry = await find_audit_entry(channel.guild, discord.AuditLogAction.channel_delete, channel)
		deleted_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(
			channel.guild,
			"on_guild_channel_delete",
			"log.on_guild_channel_delete.delete",
			channel=convert_to_custom_channel(channel),
			deleted_by=deleted_by,
		)

	@commands.Cog.listener()
	async def on_guild_channel_update(self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel):
		changed_keys = [
			key
			for key, changed in (
				("log.on_guild_channel_update.name", getattr(before, "name", None) != getattr(after, "name", None)),
				("log.on_guild_channel_update.topic", getattr(before, "topic", None) != getattr(after, "topic", None)),
				("log.on_guild_channel_update.nsfw", getattr(before, "nsfw", None) != getattr(after, "nsfw", None)),
				(
					"log.on_guild_channel_update.slowmode_delay",
					getattr(before, "slowmode_delay", None) != getattr(after, "slowmode_delay", None),
				),
				("log.on_guild_channel_update.position", before.position != after.position),
			)
			if changed
		]
		overwrites_changed = before.overwrites != after.overwrites
		if not changed_keys and not overwrites_changed:
			return

		before_arg = convert_to_custom_channel(before)
		after_arg = convert_to_custom_channel(after)
		channel_entry: discord.AuditLogEntry | None = None

		if changed_keys:
			channel_entry = await find_audit_entry(after.guild, discord.AuditLogAction.channel_update, after)
			updated_by = user_arg(channel_entry.user) if channel_entry and channel_entry.user else UnknownActor()
			base_kwargs: dict[str, object] = {"before": before_arg, "after": after_arg, "updated_by": updated_by}
			for key in changed_keys:
				await self._send(after.guild, "on_guild_channel_update", key, **base_kwargs)

		if overwrites_changed:
			overwrite_entry = await find_overwrite_audit_entry(after.guild, after, before.overwrites, after.overwrites)
			if overwrite_entry is None:
				overwrite_entry = (
					channel_entry
					if changed_keys
					else await find_audit_entry(after.guild, discord.AuditLogAction.channel_update, after)
				)
			perms_updated_by = (
				user_arg(overwrite_entry.user) if overwrite_entry and overwrite_entry.user else UnknownActor()
			)
			diff = format_overwrite_diff(before.overwrites, after.overwrites)
			await self._send(
				after.guild,
				"on_guild_channel_update",
				"log.on_guild_channel_update.permissions",
				channel=after_arg,
				updated_by=perms_updated_by,
				diff=diff,
			)

	@commands.Cog.listener()
	async def on_guild_channel_pins_update(
		self, channel: discord.abc.GuildChannel | discord.Thread, last_pin: datetime.datetime | None
	):
		last_pin_str = discord.utils.format_dt(last_pin, "R") if last_pin else "None"

		await self._send(
			channel.guild,
			"on_guild_channel_pins_update",
			"log.on_guild_channel_pins_update.pins",
			channel=convert_to_custom_channel(channel),
			last_pin=last_pin_str,
		)

	@commands.Cog.listener()
	async def on_guild_role_create(self, role: discord.Role):
		entry = await find_audit_entry(role.guild, discord.AuditLogAction.role_create, role)
		created_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(
			role.guild, "on_guild_role_create", "log.on_guild_role_create.create", role=role, created_by=created_by
		)

	@commands.Cog.listener()
	async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
		if before.name == after.name and before.color == after.color and before.permissions == after.permissions:
			return

		entry = await find_audit_entry(after.guild, discord.AuditLogAction.role_update, after)
		updated_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(
			after.guild,
			"on_guild_role_update",
			"log.on_guild_role_update.update",
			before=before,
			after=after,
			updated_by=updated_by,
		)

	@commands.Cog.listener()
	async def on_guild_role_delete(self, role: discord.Role):
		entry = await find_audit_entry(role.guild, discord.AuditLogAction.role_delete, role)
		deleted_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(
			role.guild, "on_guild_role_delete", "log.on_guild_role_delete.delete", role=role, deleted_by=deleted_by
		)

	@commands.Cog.listener()
	async def on_member_join(self, member: discord.Member):
		await self._send(member.guild, "on_member_join", "log.on_member_join.join", member=member)

	@commands.Cog.listener()
	async def on_member_remove(self, member: discord.Member):
		entry = await find_audit_entry(member.guild, discord.AuditLogAction.kick, member)
		kicked_by = user_arg(entry.user) if entry and entry.user else None
		reason = entry.reason if entry else None

		if kicked_by:
			await self._send(
				member.guild,
				"on_member_remove",
				"log.on_member_remove.kick",
				member=member,
				kicked_by=kicked_by,
				reason=reason or "No reason provided",
			)
		else:
			await self._send(member.guild, "on_member_remove", "log.on_member_remove.leave", member=member)

	@commands.Cog.listener()
	async def on_member_update(self, before: discord.Member, after: discord.Member):
		guild = after.guild
		# `after` is the cached member: another update can change it while this one waits, and would be logged twice.
		after = copy.copy(after)

		if before.roles != after.roles:
			added = set(after.roles) - set(before.roles)
			removed = set(before.roles) - set(after.roles)

			if added or removed:
				entry = await find_audit_entry(guild, discord.AuditLogAction.member_role_update, after)
				updated_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

				added_str = ", ".join(r.mention for r in added) if added else "None"
				removed_str = ", ".join(r.mention for r in removed) if removed else "None"

				await self._send(
					guild,
					"on_member_update",
					"log.on_member_update.roles",
					member=after,
					updated_by=updated_by,
					added=added_str,
					removed=removed_str,
				)

		if before.nick != after.nick:
			entry = await find_audit_entry(guild, discord.AuditLogAction.member_update, after)
			updated_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

			await self._send(
				guild,
				"on_member_update",
				"log.on_member_update.nickname",
				member=after,
				updated_by=updated_by,
				before_nick=before.display_name,
				after_nick=after.display_name,
			)

		if after.timed_out_until != before.timed_out_until:
			entry = await find_audit_entry(guild, discord.AuditLogAction.member_update, after)
			reason = entry.reason if entry else None

			if after.timed_out_until:
				timed_out_by = user_arg(entry.user) if entry and entry.user else UnknownActor()
				await self._send(
					guild,
					"on_member_update",
					"log.on_member_update.timeout",
					member=after,
					timed_out_by=timed_out_by,
					until=discord.utils.format_dt(after.timed_out_until, "R"),
					reason=reason or "No reason provided",
				)
			else:
				removed_by = user_arg(entry.user) if entry and entry.user else UnknownActor()
				await self._send(
					guild,
					"on_member_update",
					"log.on_member_update.timeout_removed",
					member=after,
					removed_by=removed_by,
				)

		if before.guild_avatar != after.guild_avatar:
			await self._send(guild, "on_member_update", "log.on_member_update.avatar", member=after)

	@commands.Cog.listener()
	async def on_member_ban(self, guild: discord.Guild, user: discord.User | discord.Member):
		entry = await find_audit_entry(guild, discord.AuditLogAction.ban, user)
		banned_by = user_arg(entry.user) if entry and entry.user else UnknownActor()
		reason = entry.reason if entry else None

		await self._send(
			guild,
			"on_member_ban",
			"log.on_member_ban.ban",
			user=user,
			banned_by=banned_by,
			reason=reason or "No reason provided",
		)

	@commands.Cog.listener()
	async def on_member_unban(self, guild: discord.Guild, user: discord.User):
		entry = await find_audit_entry(guild, discord.AuditLogAction.unban, user)
		unbanned_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(guild, "on_member_unban", "log.on_member_unban.unban", user=user, unbanned_by=unbanned_by)

	@commands.Cog.listener()
	async def on_voice_state_update(
		self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
	):
		guild = member.guild

		if not before.channel and after.channel:
			await self._send(
				guild,
				"on_voice_state_update",
				"log.on_voice_state_update.join",
				member=member,
				channel=convert_to_custom_channel(after.channel),
			)
		elif before.channel and not after.channel:
			await self._send(
				guild,
				"on_voice_state_update",
				"log.on_voice_state_update.leave",
				member=member,
				channel=convert_to_custom_channel(before.channel),
			)
		elif before.channel and after.channel and before.channel != after.channel:
			await self._send(
				guild,
				"on_voice_state_update",
				"log.on_voice_state_update.move",
				member=member,
				before_channel=convert_to_custom_channel(before.channel),
				after_channel=convert_to_custom_channel(after.channel),
			)

		if before.deaf != after.deaf:
			await self._send(
				guild,
				"on_voice_state_update",
				"log.on_voice_state_update.deafen" if after.deaf else "log.on_voice_state_update.undeafen",
				member=member,
				channel=convert_to_custom_channel(after.channel or before.channel),
			)

		if before.mute != after.mute:
			await self._send(
				guild,
				"on_voice_state_update",
				"log.on_voice_state_update.mute" if after.mute else "log.on_voice_state_update.unmute",
				member=member,
				channel=convert_to_custom_channel(after.channel or before.channel),
			)

	@commands.Cog.listener()
	async def on_automod_rule_create(self, rule: discord.AutoModRule):
		await self._send(
			rule.guild,
			"on_automod_rule_create",
			"log.on_automod_rule_create.create",
			rule=await AutoModRule.from_rule(rule),
		)

	@commands.Cog.listener()
	async def on_automod_rule_update(self, rule: discord.AutoModRule):
		await self._send(
			rule.guild,
			"on_automod_rule_update",
			"log.on_automod_rule_update.update",
			rule=await AutoModRule.from_rule(rule),
		)

	@commands.Cog.listener()
	async def on_automod_rule_delete(self, rule: discord.AutoModRule):
		await self._send(
			rule.guild,
			"on_automod_rule_delete",
			"log.on_automod_rule_delete.delete",
			rule=await AutoModRule.from_rule(rule),
		)

	@commands.Cog.listener()
	async def on_automod_action(self, execution: discord.AutoModAction):
		await self._send(
			execution.guild,
			"on_automod_action",
			"log.on_automod_action.action",
			execution=AutoModAction.from_action(execution),
		)

	@commands.Cog.listener()
	async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
		if before.name == after.name and before.icon == after.icon:
			return

		entry = await find_audit_entry(after, discord.AuditLogAction.guild_update)
		updated_by = user_arg(entry.user) if entry and entry.user else UnknownActor()

		await self._send(
			after, "on_guild_update", "log.on_guild_update.update", before=before, after=after, updated_by=updated_by
		)

	@commands.Cog.listener()
	async def on_guild_emojis_update(
		self, guild: discord.Guild, before: list[discord.Emoji], after: list[discord.Emoji]
	):
		before_ids = {e.id for e in before}
		after_ids = {e.id for e in after}

		added = [e for e in after if e.id not in before_ids]
		removed = [e for e in before if e.id not in after_ids]

		if added:
			await self._send(
				guild,
				"on_guild_emojis_update",
				"log.on_guild_emojis_update.add",
				emojis=" ".join(str(e) for e in added[:20]),
			)
		if removed:
			await self._send(
				guild,
				"on_guild_emojis_update",
				"log.on_guild_emojis_update.remove",
				emojis=", ".join(f"`:{e.name}:`" for e in removed[:20]),
			)

	@commands.Cog.listener()
	async def on_guild_stickers_update(
		self, guild: discord.Guild, before: list[discord.GuildSticker], after: list[discord.GuildSticker]
	):
		before_ids = {s.id for s in before}
		after_ids = {s.id for s in after}

		added = [s for s in after if s.id not in before_ids]
		removed = [s for s in before if s.id not in after_ids]

		if added:
			await self._send(
				guild,
				"on_guild_stickers_update",
				"log.on_guild_stickers_update.add",
				stickers=", ".join(f"`{s.name}`" for s in added),
			)
		if removed:
			await self._send(
				guild,
				"on_guild_stickers_update",
				"log.on_guild_stickers_update.remove",
				stickers=", ".join(f"`{s.name}`" for s in removed),
			)

	@commands.Cog.listener()
	async def on_invite_create(self, invite: discord.Invite):
		if not invite.guild or not isinstance(invite.guild, discord.Guild):
			return

		await self._send(
			invite.guild, "on_invite_create", "log.on_invite_create.create", invite=Invite.from_invite(invite)
		)

	@commands.Cog.listener()
	async def on_invite_delete(self, invite: discord.Invite):
		if not invite.guild or not isinstance(invite.guild, discord.Guild):
			return

		await self._send(
			invite.guild, "on_invite_delete", "log.on_invite_delete.delete", invite=Invite.from_invite(invite)
		)

	@commands.Cog.listener()
	async def on_webhooks_update(self, channel: discord.abc.GuildChannel):
		await self._send(
			channel.guild,
			"on_webhooks_update",
			"log.on_webhooks_update.update",
			channel=convert_to_custom_channel(channel),
		)

	@commands.Cog.listener()
	async def on_guild_integrations_update(self, guild: discord.Guild):
		await self._send(guild, "on_guild_integrations_update", "log.on_guild_integrations_update.update")

	@commands.Cog.listener()
	async def on_raw_integration_delete(self, payload: discord.RawIntegrationDeleteEvent):
		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return
		await self._send(
			guild,
			"on_raw_integration_delete",
			"log.on_raw_integration_delete.delete",
			integration_id=payload.integration_id,
			application_id=payload.application_id,
		)

	@commands.Cog.listener()
	async def on_thread_create(self, thread: discord.Thread):
		await self._send(thread.guild, "on_thread_create", "log.on_thread_create.create", thread=thread)

	@commands.Cog.listener()
	async def on_thread_delete(self, thread: discord.Thread):
		await self._send(thread.guild, "on_thread_delete", "log.on_thread_delete.delete", thread=thread)

	@commands.Cog.listener()
	async def on_thread_update(self, before: discord.Thread, after: discord.Thread):
		if before.name == after.name and before.archived == after.archived and before.locked == after.locked:
			return

		await self._send(after.guild, "on_thread_update", "log.on_thread_update.update", before=before, after=after)

	@commands.Cog.listener()
	async def on_thread_join(self, thread: discord.Thread):
		await self._send(thread.guild, "on_thread_join", "log.on_thread_join.join", thread=thread)

	@commands.Cog.listener()
	async def on_thread_remove(self, thread: discord.Thread):
		await self._send(thread.guild, "on_thread_remove", "log.on_thread_remove.remove", thread=thread)

	@commands.Cog.listener()
	async def on_thread_member_join(self, member: discord.ThreadMember):
		if not member.thread:
			return
		await self._send(
			member.thread.guild,
			"on_thread_member_join",
			"log.on_thread_member_join.join",
			thread=member.thread,
			user_id=member.id,
		)

	@commands.Cog.listener()
	async def on_thread_member_remove(self, member: discord.ThreadMember):
		if not member.thread:
			return
		await self._send(
			member.thread.guild,
			"on_thread_member_remove",
			"log.on_thread_member_remove.leave",
			thread=member.thread,
			user_id=member.id,
		)

	@commands.Cog.listener()
	async def on_scheduled_event_create(self, event: discord.ScheduledEvent):
		if not event.guild:
			return
		await self._send(event.guild, "on_scheduled_event_create", "log.on_scheduled_event_create.create", event=event)

	@commands.Cog.listener()
	async def on_scheduled_event_delete(self, event: discord.ScheduledEvent):
		if not event.guild:
			return
		await self._send(event.guild, "on_scheduled_event_delete", "log.on_scheduled_event_delete.delete", event=event)

	@commands.Cog.listener()
	async def on_scheduled_event_update(self, before: discord.ScheduledEvent, after: discord.ScheduledEvent):
		if not after.guild:
			return
		if before.name == after.name and before.status == after.status:
			return

		await self._send(
			after.guild, "on_scheduled_event_update", "log.on_scheduled_event_update.update", before=before, after=after
		)

	@commands.Cog.listener()
	async def on_soundboard_sound_create(self, sound: discord.SoundboardSound):
		if not sound.guild:
			return
		await self._send(
			sound.guild, "on_soundboard_sound_create", "log.on_soundboard_sound_create.create", sound=sound
		)

	@commands.Cog.listener()
	async def on_soundboard_sound_delete(self, sound: discord.SoundboardSound):
		if not sound.guild:
			return
		await self._send(
			sound.guild, "on_soundboard_sound_delete", "log.on_soundboard_sound_delete.delete", sound=sound
		)

	@commands.Cog.listener()
	async def on_soundboard_sound_update(self, before: discord.SoundboardSound, after: discord.SoundboardSound):
		if not after.guild:
			return
		await self._send(
			after.guild,
			"on_soundboard_sound_update",
			"log.on_soundboard_sound_update.update",
			before=before,
			after=after,
		)

	@commands.Cog.listener()
	async def on_stage_instance_create(self, stage: discord.StageInstance):
		await self._send(stage.guild, "on_stage_instance_create", "log.on_stage_instance_create.create", stage=stage)

	@commands.Cog.listener()
	async def on_stage_instance_delete(self, stage: discord.StageInstance):
		await self._send(stage.guild, "on_stage_instance_delete", "log.on_stage_instance_delete.delete", stage=stage)

	@commands.Cog.listener()
	async def on_stage_instance_update(self, before: discord.StageInstance, after: discord.StageInstance):
		if before.topic == after.topic:
			return
		await self._send(
			after.guild, "on_stage_instance_update", "log.on_stage_instance_update.update", before=before, after=after
		)

	@commands.Cog.listener()
	async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
		if not payload.guild_id:
			return
		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return
		user: discord.Member | discord.User | None = (
			payload.member or guild.get_member(payload.user_id) or self.client.get_user(payload.user_id)
		)
		if user and user.bot:
			return
		message_url = f"https://discord.com/channels/{payload.guild_id}/{payload.channel_id}/{payload.message_id}"
		await self._send(
			guild,
			"on_reaction_add",
			"log.on_reaction_add.add",
			source_channel_id=payload.channel_id,
			user=user_arg(user) if user else UnknownActor(f"<@{payload.user_id}>"),
			emoji=str(payload.emoji),
			message_url=message_url,
		)

	@commands.Cog.listener()
	async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
		if not payload.guild_id:
			return
		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return
		user: discord.Member | discord.User | None = guild.get_member(payload.user_id) or self.client.get_user(
			payload.user_id
		)
		if user and user.bot:
			return
		message_url = f"https://discord.com/channels/{payload.guild_id}/{payload.channel_id}/{payload.message_id}"
		await self._send(
			guild,
			"on_reaction_remove",
			"log.on_reaction_remove.remove",
			source_channel_id=payload.channel_id,
			user=user_arg(user) if user else UnknownActor(f"<@{payload.user_id}>"),
			emoji=str(payload.emoji),
			message_url=message_url,
		)

	@commands.Cog.listener()
	async def on_raw_reaction_clear(self, payload: discord.RawReactionClearEvent):
		if not payload.guild_id:
			return
		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return
		message_url = f"https://discord.com/channels/{payload.guild_id}/{payload.channel_id}/{payload.message_id}"
		await self._send(
			guild,
			"on_reaction_clear",
			"log.on_reaction_clear.clear",
			source_channel_id=payload.channel_id,
			message_url=message_url,
		)

	@commands.Cog.listener()
	async def on_raw_reaction_clear_emoji(self, payload: discord.RawReactionClearEmojiEvent):
		if not payload.guild_id:
			return
		guild = self.client.get_guild(payload.guild_id)
		if not guild:
			return
		message_url = f"https://discord.com/channels/{payload.guild_id}/{payload.channel_id}/{payload.message_id}"
		await self._send(
			guild,
			"on_reaction_clear_emoji",
			"log.on_reaction_clear_emoji.clear",
			source_channel_id=payload.channel_id,
			emoji=str(payload.emoji),
			message_url=message_url,
		)

	@commands.Cog.listener()
	async def on_raw_poll_vote_add(self, payload: discord.RawPollVoteActionEvent):
		guild = self.client.get_guild(payload.guild_id) if payload.guild_id else None
		if not guild:
			return
		await self._send(
			guild,
			"on_poll_vote_add",
			"log.on_poll_vote_add.add",
			source_channel_id=payload.channel_id,
			user_id=payload.user_id,
			message_id=payload.message_id,
			answer_id=payload.answer_id,
		)

	@commands.Cog.listener()
	async def on_raw_poll_vote_remove(self, payload: discord.RawPollVoteActionEvent):
		guild = self.client.get_guild(payload.guild_id) if payload.guild_id else None
		if not guild:
			return
		await self._send(
			guild,
			"on_poll_vote_remove",
			"log.on_poll_vote_remove.remove",
			source_channel_id=payload.channel_id,
			user_id=payload.user_id,
			message_id=payload.message_id,
			answer_id=payload.answer_id,
		)


async def setup(client: Bot):
	await client.add_cog(Logging(client))
