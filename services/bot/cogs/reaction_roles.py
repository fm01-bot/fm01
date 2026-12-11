"""Reaction roles: panels the bot posts that let members pick up roles with a reaction or a select menu.

Panels live behind the API (`ReactionRolesApi`) as the ``reaction_roles`` guild setting, preloaded so reaction events
can read it synchronously. Whoever changes a panel (``?!config reactionroles`` or the dashboard), the instance that owns
the guild's shard reconciles its message: posts, edits, moves or deletes it. The select menu is a `DynamicItem` whose
custom ID carries the panel's name, so any instance can handle it, also after a restart.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

import discord
from core import Bot
from core.api import ApiError, ApiUnavailable, api_actor
from core.context import VALID_SEND_KWARGS
from core.settings import GuildSetting
from discord.ext import commands
from helpers.custom_response import CustomResponse
from helpers.scheduler import is_guild_on_shard

from api import REACTION_ROLES_SETTING, ReactionRolePanel, ReactionsPanel, SelectPanel

__all__ = ("REQUIRED_PERMISSIONS", "PanelSelect", "ReactionRoles", "missing_permissions", "wanted_roles")

logger = logging.getLogger(__name__)

REQUIRED_PERMISSIONS = ("view_channel", "send_messages", "read_message_history", "add_reactions")
"""Permissions the bot needs in a panel's channel to post the panel and its reactions."""
AUDIT_REASON = "Reaction roles"
FOLLOWUP_KWARGS = frozenset({"content", "embed", "embeds", "allowed_mentions", "view", "ephemeral", "silent"})
"""The send arguments a followup takes. Visibility still comes from the localization key."""


def missing_permissions(channel: discord.TextChannel) -> list[str]:
	"""List the `REQUIRED_PERMISSIONS` the bot lacks in a panel channel."""
	permissions = channel.permissions_for(channel.guild.me)
	return [name for name in REQUIRED_PERMISSIONS if not getattr(permissions, name)]


def emoji_key(emoji: discord.PartialEmoji | discord.Emoji | str) -> str:
	"""A reaction's emoji as panels store it: a custom emoji's ID, or the unicode emoji."""
	if isinstance(emoji, str):
		return emoji
	return str(emoji.id) if emoji.id else str(emoji.name)


def wanted_roles(panel: ReactionRolePanel, held: set[int], picked: set[int], unpicked: set[int]) -> set[int]:
	"""Work out which of a panel's roles a member should hold after picking or dropping some.

	Args:
		panel: The panel.
		held: The member's role IDs now.
		picked: Panel roles the member chose.
		unpicked: Panel roles the member let go of.

	Returns:
		The panel roles the member should hold. On an exclusive panel, a pick replaces every other panel role.
	"""
	current = held & {option.role_id for option in panel.options}
	if panel.exclusive and picked:
		return set(picked)
	return (current | picked) - unpicked


def _send_kwargs(payload: Any) -> dict[str, Any]:
	if isinstance(payload, dict):
		return {k: v for k, v in payload.items() if k in VALID_SEND_KWARGS}
	return {"content": str(payload)}


def _stop_view(kwargs: dict[str, Any]) -> None:
	# The dynamic select handles the menu, so the sent view would only leak memory.
	if isinstance(view := kwargs.get("view"), discord.ui.LayoutView):
		view.stop()


def _mentions(role_ids: Iterable[int]) -> str:
	return " ".join(f"<@&{role_id}>" for role_id in sorted(role_ids))


class CannotAssign(Exception):
	"""Roles a panel change needs that are gone or above the bot's top role.

	Args:
		role_ids: The roles.
	"""

	def __init__(self, role_ids: list[int]) -> None:
		super().__init__(role_ids)
		self.role_ids = role_ids


class PanelSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"reaction_roles:(?P<name>[a-z0-9_-]{1,32})"):
	"""Routes a pick in a select panel to the cog. The menu itself is built by `ReactionRoles`.

	Args:
		name: The panel's name.
	"""

	def __init__(self, name: str) -> None:
		super().__init__(discord.ui.Select(custom_id=f"reaction_roles:{name}"))
		self.name = name

	@classmethod
	async def from_custom_id(
		cls, interaction: discord.Interaction, item: discord.ui.Item[Any], match: re.Match[str], /
	) -> PanelSelect:
		return cls(match["name"])

	async def callback(self, interaction: discord.Interaction) -> None:
		cog = interaction.client.get_cog("ReactionRoles")  # ty: ignore[missing-attribute]
		if isinstance(cog, ReactionRoles):
			values = (interaction.data or {}).get("values", [])
			await cog.handle_select(interaction, self.name, [str(value) for value in values])


class ReactionRoles(commands.Cog, name="ReactionRoles"):
	def __init__(self, bot: Bot) -> None:
		self.bot = bot
		self.setting: GuildSetting[list[ReactionRolePanel]] = bot.settings.add_remote(
			REACTION_ROLES_SETTING,
			bot.api.reaction_roles.panels,
			None,
			load_all=bot.api.reaction_roles.all,
			on_change=self._on_change,
		)
		self._guild_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
		self._member_locks: defaultdict[tuple[int, int], asyncio.Lock] = defaultdict(asyncio.Lock)
		# shortcut: what each panel's message last showed, per guild, so unchanged panels aren't re-edited and deleted
		# panels' messages can be found. Lost on restart: a panel deleted while no instance owns its guild keeps its
		# message. Upgrade to soft deletes in the API if that matters.
		self._rendered: dict[int, dict[str, ReactionRolePanel]] = {}
		self._background: set[asyncio.Task[Any]] = set()

	async def cog_load(self) -> None:
		self.bot.add_dynamic_items(PanelSelect)
		# The setting may have been preloaded before this cog loaded, so catch up.
		for guild_id in self.setting.cache:
			self._schedule_reconcile(guild_id)

	async def cog_unload(self) -> None:
		self.bot.remove_dynamic_items(PanelSelect)
		for task in self._background:
			task.cancel()

	def _on_change(self, guild_id: int, value: list[ReactionRolePanel] | None) -> None:
		self._schedule_reconcile(guild_id)

	def _schedule_reconcile(self, guild_id: int) -> None:
		if not is_guild_on_shard(self.bot, guild_id):
			return

		async def runner() -> None:
			with api_actor(None):
				try:
					await self.reconcile(guild_id)
				except Exception:
					logger.exception(f"Reconciling reaction role panels in {guild_id} failed")

		task = asyncio.create_task(runner())
		self._background.add(task)
		task.add_done_callback(self._background.discard)

	def panels(self, guild_id: int) -> list[ReactionRolePanel]:
		"""A guild's panels, from the preloaded setting."""
		return self.setting.cache.get(guild_id, [])

	async def reload(self, guild_id: int) -> list[ReactionRolePanel]:
		"""Reload a guild's panels after this instance changed them through the API."""
		panels = await self.bot.api.reaction_roles.panels(guild_id)
		self.setting.remember(guild_id, panels)
		return panels

	# Panel messages

	async def reconcile(self, guild_id: int) -> None:
		"""Make every panel message of a guild match its panel. Safe to run any number of times.

		Posts missing messages, edits changed ones, moves them with their panel, and deletes those of panels that are
		off or gone. A panel the bot can't post is turned off.
		"""
		await self.bot.wait_until_ready()
		guild = self.bot.get_guild(guild_id)
		if guild is None:
			return
		async with self._guild_locks[guild_id]:
			panels = await self.setting.get(guild_id)
			rendered = self._rendered.setdefault(guild_id, {})
			names = {panel.name for panel in panels}
			kept = {panel.message_id for panel in panels}
			for name in [name for name in rendered if name not in names]:
				gone = rendered.pop(name)
				if gone.message_id not in kept:  # a renamed panel keeps its message
					await self._delete_message(guild, gone)
			for panel in panels:
				await self._reconcile_panel(guild, panel, rendered)

	async def _reconcile_panel(
		self, guild: discord.Guild, panel: ReactionRolePanel, rendered: dict[str, ReactionRolePanel]
	) -> None:
		if panel.message_id is not None and (not panel.enabled or panel.message_channel_id != panel.channel_id):
			await self._delete_message(guild, panel)
			panel = await self._record(guild.id, panel, None)
		if not panel.enabled or (panel.message_id is not None and rendered.get(panel.name) == panel):
			rendered[panel.name] = panel
			return
		kwargs = await self._layout(guild, panel)
		try:
			if panel.message_id is not None and await self._edit(guild, panel, kwargs):
				rendered[panel.name] = panel
				return
			rendered[panel.name] = await self._post(guild, panel, kwargs)
		finally:
			_stop_view(kwargs)

	async def _edit(self, guild: discord.Guild, panel: ReactionRolePanel, kwargs: dict[str, Any]) -> bool:
		"""Edit a panel's message in place. ``False`` if it was deleted by hand and has to be posted again."""
		channel = guild.get_channel(panel.message_channel_id or 0)
		if not isinstance(channel, discord.TextChannel) or panel.message_id is None:
			return False
		try:
			message = await channel.fetch_message(panel.message_id)
			await message.edit(view=kwargs.get("view"), allowed_mentions=kwargs.get("allowed_mentions"))
		except discord.NotFound:
			return False
		except discord.HTTPException:
			logger.warning(f"Couldn't edit reaction role panel {panel.name} in {guild.id}", exc_info=True)
			return True  # unknown; better than posting a duplicate
		# Only the missing ones: re-adding all of them for every panel after a restart would hit the rate limits.
		present = {emoji_key(reaction.emoji) for reaction in message.reactions if reaction.me}
		await self._add_reactions(guild, message, panel, skip=present)
		return True

	async def _post(self, guild: discord.Guild, panel: ReactionRolePanel, kwargs: dict[str, Any]) -> ReactionRolePanel:
		channel = guild.get_channel(panel.channel_id)
		if not isinstance(channel, discord.TextChannel) or missing_permissions(channel):
			logger.warning(f"Turning off reaction role panel {panel.name} in {guild.id}: can't post in its channel")
			return await self._turn_off(guild.id, panel)
		try:
			message = await channel.send(**kwargs)
		except discord.HTTPException:
			logger.warning(f"Turning off reaction role panel {panel.name} in {guild.id}", exc_info=True)
			return await self._turn_off(guild.id, panel)
		await self._add_reactions(guild, message, panel)
		try:
			return await self._record(guild.id, panel, message)
		except (ApiError, ApiUnavailable):
			# Unrecorded, the next run would post it again and leave this one behind.
			logger.warning(f"Couldn't record reaction role panel {panel.name} in {guild.id}", exc_info=True)
			try:
				await message.delete()
			except discord.HTTPException:
				pass
			return panel

	async def _add_reactions(
		self, guild: discord.Guild, message: discord.Message, panel: ReactionRolePanel, skip: set[str] | None = None
	) -> None:
		if not isinstance(panel, ReactionsPanel):
			return
		for option in panel.options:
			if skip and option.emoji in skip:
				continue
			try:
				await message.add_reaction(self._emoji(guild, option.emoji))
			except discord.HTTPException:
				logger.warning(f"Couldn't add {option.emoji} to panel {panel.name} in {guild.id}", exc_info=True)

	@staticmethod
	def _emoji(guild: discord.Guild, key: str) -> discord.Emoji | discord.PartialEmoji | str:
		if not key.isdigit():
			return key
		return guild.get_emoji(int(key)) or discord.PartialEmoji(name="_", id=int(key))

	async def _delete_message(self, guild: discord.Guild, panel: ReactionRolePanel) -> None:
		channel = guild.get_channel(panel.message_channel_id or 0)
		if isinstance(channel, discord.TextChannel) and panel.message_id is not None:
			try:
				await channel.get_partial_message(panel.message_id).delete()
			except discord.HTTPException:
				pass  # already gone, or no longer ours to delete

	async def _record(
		self, guild_id: int, panel: ReactionRolePanel, message: discord.Message | None
	) -> ReactionRolePanel:
		ids = (message.channel.id, message.id) if message else (None, None)
		stored = await self.bot.api.reaction_roles.set_message(guild_id, panel.name, ids)
		self._remember(guild_id, stored)
		return stored

	async def _turn_off(self, guild_id: int, panel: ReactionRolePanel) -> ReactionRolePanel:
		# Re-read it, so an edit saved since this reconcile started isn't overwritten.
		fresh = next((p for p in await self.bot.api.reaction_roles.panels(guild_id) if p.name == panel.name), None)
		if fresh is None:
			return panel
		stored = await self.bot.api.reaction_roles.replace(
			guild_id, panel.name, fresh.model_copy(update={"enabled": False})
		)
		self._remember(guild_id, stored)
		return stored

	def _remember(self, guild_id: int, stored: ReactionRolePanel) -> None:
		panels = [stored if panel.name == stored.name else panel for panel in self.panels(guild_id)]
		self.setting.remember(guild_id, panels)

	async def _layout(self, guild: discord.Guild, panel: ReactionRolePanel) -> dict[str, Any]:
		"""Render a panel's message from its localized layout, with the select menu added for a select panel."""
		get = self.bot.custom_response.get_message
		if isinstance(panel, ReactionsPanel):
			rows = [
				await get(
					"reaction_roles.panel.option",
					guild,
					emoji=str(self._emoji(guild, option.emoji)),
					role_id=option.role_id,
				)
				for option in panel.options
			]
			payload = await get(
				"reaction_roles.panel.reactions",
				guild,
				title=panel.title,
				description=panel.description,
				options="\n".join(str(row) for row in rows),
			)
			return _send_kwargs(payload)

		payload = _send_kwargs(
			await get("reaction_roles.panel.select", guild, title=panel.title, description=panel.description)
		)
		menu = await self._menu(guild, panel)
		payload["view"] = CustomResponse.merge_views(payload.get("view"), discord.ui.View().add_item(menu))
		return payload

	async def _menu(self, guild: discord.Guild, panel: SelectPanel) -> discord.ui.Select:
		options = []
		for option in panel.options:
			role = guild.get_role(option.role_id)
			label = option.label or (role.name if role else str(option.role_id))
			options.append(
				discord.SelectOption(
					label=label[:100],
					value=str(option.role_id),
					description=option.description,
					emoji=self._emoji(guild, option.emoji) if option.emoji else None,
				)
			)
		placeholder = await self.bot.custom_response.get_message("reaction_roles.panel.placeholder", guild)
		return discord.ui.Select(
			custom_id=f"reaction_roles:{panel.name}",
			placeholder=str(placeholder)[:150],
			min_values=0,
			max_values=1 if panel.exclusive else len(options),
			options=options,
		)

	# Granting roles

	async def _apply(
		self, member: discord.Member, panel: ReactionRolePanel, picked: set[int], unpicked: set[int]
	) -> tuple[list[int], list[int]]:
		"""Give a member the panel roles they picked and take the rest as the panel says.

		Returns:
			The IDs of the roles added and removed.

		Raises:
			CannotAssign: A role to change is gone or above the bot's top role. Nothing changed.
		"""
		guild = member.guild
		held = {role.id for role in member.roles}
		wanted = wanted_roles(panel, held, picked, unpicked)
		add_ids = sorted(wanted - held)
		remove_ids = sorted((held & {option.role_id for option in panel.options}) - wanted)
		roles = {role_id: guild.get_role(role_id) for role_id in add_ids + remove_ids}
		blocked = [role_id for role_id, role in roles.items() if role is None or not role.is_assignable()]
		if blocked:
			raise CannotAssign(blocked)
		if add_ids:
			await member.add_roles(*(discord.Object(role_id) for role_id in add_ids), reason=AUDIT_REASON)
		if remove_ids:
			await member.remove_roles(*(discord.Object(role_id) for role_id in remove_ids), reason=AUDIT_REASON)
		return add_ids, remove_ids

	@staticmethod
	async def _fresh(member: discord.Member) -> discord.Member:
		"""The member as Discord has it now. The cache lags behind role changes the bot just made, so a quick second
		pick computed from it would miss roles to replace."""
		try:
			return await member.guild.fetch_member(member.id)
		except discord.HTTPException:
			return member

	def _panel_by_message(self, guild_id: int, message_id: int) -> ReactionsPanel | None:
		for panel in self.panels(guild_id):
			if isinstance(panel, ReactionsPanel) and panel.message_id == message_id:
				return panel
		return None

	@commands.Cog.listener()
	async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
		await self._react(payload, added=True)

	@commands.Cog.listener()
	async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
		await self._react(payload, added=False)

	async def _react(self, payload: discord.RawReactionActionEvent, *, added: bool) -> None:
		if payload.guild_id is None or (self.bot.user and payload.user_id == self.bot.user.id):
			return
		panel = self._panel_by_message(payload.guild_id, payload.message_id)
		if panel is None:
			return
		emoji = emoji_key(payload.emoji)
		option = next((option for option in panel.options if option.emoji == emoji), None)
		guild = self.bot.get_guild(payload.guild_id)
		if option is None or guild is None:
			return
		member = payload.member or guild.get_member(payload.user_id)
		if member is None:
			try:
				member = await guild.fetch_member(payload.user_id)
			except discord.HTTPException:
				return
		if member.bot:
			return

		async with self._member_locks[(guild.id, member.id)]:
			if panel.exclusive and added:
				member = await self._fresh(member)
			picked, unpicked = ({option.role_id}, set()) if added else (set(), {option.role_id})
			try:
				_, removed = await self._apply(member, panel, picked, unpicked)
			except CannotAssign as exc:
				logger.info(f"Panel {panel.name} in {guild.id} can't hand out {exc.role_ids}")
				return
			except discord.HTTPException:
				logger.warning(f"Couldn't change reaction roles of {member.id} in {guild.id}", exc_info=True)
				return
		if panel.exclusive and added:
			await self._remove_other_reactions(guild, panel, member, removed)

	async def _remove_other_reactions(
		self, guild: discord.Guild, panel: ReactionsPanel, member: discord.Member, removed: list[int]
	) -> None:
		"""Take back the member's reactions for the roles an exclusive pick replaced. Needs Manage Messages."""
		channel = guild.get_channel(panel.message_channel_id or 0)
		if not isinstance(channel, discord.TextChannel) or panel.message_id is None:
			return
		message = channel.get_partial_message(panel.message_id)
		for option in panel.options:
			if option.role_id in removed:
				try:
					await message.remove_reaction(self._emoji(guild, option.emoji), discord.Object(member.id))
				except discord.HTTPException:
					return  # no Manage Messages: the roles still swapped

	async def handle_select(self, interaction: discord.Interaction, name: str, values: list[str]) -> None:
		"""Make a member's roles from a select panel exactly what they picked, and tell them what changed.

		Args:
			interaction: The pick.
			name: The panel's name.
			values: The picked options' values (role IDs).
		"""
		await interaction.response.defer()  # role changes can take longer than Discord waits for the first answer
		guild, member = interaction.guild, interaction.user
		panel = next((p for p in self.panels(interaction.guild_id or 0) if p.name == name), None)
		if guild is None or not isinstance(member, discord.Member) or not isinstance(panel, SelectPanel):
			await self._respond(interaction, "reaction_roles.errors.gone")
			return
		panel_roles = {option.role_id for option in panel.options}
		picked = {int(value) for value in values if value.isdigit()} & panel_roles
		async with self._member_locks[(guild.id, member.id)]:
			# A pick replaces all of the member's panel roles, so it is applied as inclusive: pick, drop the rest.
			as_inclusive = panel.model_copy(update={"exclusive": False})
			try:
				add, remove = await self._apply(await self._fresh(member), as_inclusive, picked, panel_roles - picked)
			except CannotAssign as exc:
				await self._respond(interaction, "reaction_roles.errors.cannot_assign", roles=_mentions(exc.role_ids))
				return
			except discord.HTTPException:
				logger.warning(f"Couldn't change reaction roles of {member.id} in {guild.id}", exc_info=True)
				await self._respond(interaction, "reaction_roles.errors.failed")
				return
		if add and remove:
			await self._respond(
				interaction, "reaction_roles.select.changed", added=_mentions(add), removed=_mentions(remove)
			)
		elif add:
			await self._respond(interaction, "reaction_roles.select.added", roles=_mentions(add))
		elif remove:
			await self._respond(interaction, "reaction_roles.select.removed", roles=_mentions(remove))
		else:
			await self._respond(interaction, "reaction_roles.select.unchanged")

	async def _respond(self, interaction: discord.Interaction, key: str, **kwargs: Any) -> None:
		payload = _send_kwargs(await self.bot.custom_response.get_message(key, interaction, **kwargs))
		await interaction.followup.send(**{k: v for k, v in payload.items() if k in FOLLOWUP_KWARGS})


async def setup(bot: Bot) -> None:
	await bot.add_cog(ReactionRoles(bot))
