"""Reaction roles: granting roles from reactions and the select menu, and keeping panel messages in step with panels.

The API is faked in memory; messages are rendered from the real localization files.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from cogs.reaction_roles import PanelSelect, ReactionRoles
from core.api import ApiUnavailable
from core.settings import GuildSettings
from helpers.custom_response import CustomResponse

from api import ReactionRolePanel, ReactionsPanel, SelectPanel

GUILD, CHANNEL, OTHER_CHANNEL, MESSAGE, POSTED, MEMBER, BOT = 100, 200, 201, 300, 301, 7, 999
RED, BLUE, GREEN, HIGH = 11, 12, 13, 14
ALL_PERMISSIONS = discord.Permissions.all()


class FakeReactionRoles:
	"""The reaction roles API in memory."""

	def __init__(self) -> None:
		self.by_guild: dict[int, dict[str, ReactionRolePanel]] = {}

	async def panels(self, guild_id: int) -> list[ReactionRolePanel]:
		return sorted(self.by_guild.get(guild_id, {}).values(), key=lambda p: p.name)

	async def all(self) -> dict[int, list[ReactionRolePanel]]:
		return {guild_id: await self.panels(guild_id) for guild_id in self.by_guild}

	async def replace(self, guild_id: int, name: str, panel: ReactionRolePanel) -> ReactionRolePanel:
		old = self.by_guild[guild_id].pop(name)
		stored = panel.model_copy(update={"message_channel_id": old.message_channel_id, "message_id": old.message_id})
		self.by_guild[guild_id][stored.name] = stored
		return stored

	async def set_message(self, guild_id: int, name: str, message: tuple[int | None, int | None]) -> ReactionRolePanel:
		ids = {"message_channel_id": message[0], "message_id": message[1]}
		stored = self.by_guild[guild_id][name].model_copy(update=ids)
		self.by_guild[guild_id][name] = stored
		return stored


def make_role(role_id: int, name: str, *, assignable: bool = True) -> MagicMock:
	role = MagicMock(spec=discord.Role)
	role.id = role_id
	role.name = name
	role.mention = f"<@&{role_id}>"
	role.is_assignable.return_value = assignable
	return role


@pytest.fixture
def roles() -> dict[int, MagicMock]:
	return {
		RED: make_role(RED, "Red"),
		BLUE: make_role(BLUE, "Blue"),
		GREEN: make_role(GREEN, "Green"),
		HIGH: make_role(HIGH, "Admin", assignable=False),
	}


def make_channel(channel_id: int) -> MagicMock:
	channel = MagicMock(spec=discord.TextChannel)
	channel.id = channel_id
	channel.permissions_for.return_value = ALL_PERMISSIONS
	message = MagicMock(spec=discord.Message)
	message.id = POSTED
	message.channel = channel
	message.add_reaction = AsyncMock()
	channel.send = AsyncMock(return_value=message)
	fetched = MagicMock(spec=discord.Message)
	fetched.id = MESSAGE
	fetched.reactions = []
	fetched.edit = AsyncMock()
	fetched.add_reaction = AsyncMock()
	channel.fetch_message = AsyncMock(return_value=fetched)
	partial = MagicMock()
	partial.delete = AsyncMock()
	partial.add_reaction = AsyncMock()
	partial.remove_reaction = AsyncMock()
	channel.get_partial_message.return_value = partial
	return channel


@pytest.fixture
def channels() -> dict[int, MagicMock]:
	return {CHANNEL: make_channel(CHANNEL), OTHER_CHANNEL: make_channel(OTHER_CHANNEL)}


@pytest.fixture
def member(roles) -> MagicMock:
	member = MagicMock(spec=discord.Member)
	member.id = MEMBER
	member.bot = False
	member.roles = []

	async def add_roles(*added, reason=None):
		member.roles = [*member.roles, *added]

	async def remove_roles(*removed, reason=None):
		gone = {role.id for role in removed}
		member.roles = [r for r in member.roles if r.id not in gone]

	member.add_roles = AsyncMock(side_effect=add_roles)
	member.remove_roles = AsyncMock(side_effect=remove_roles)
	return member


@pytest.fixture
def guild(roles, channels, member) -> MagicMock:
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD
	guild.preferred_locale = discord.Locale.american_english
	guild.get_role.side_effect = roles.get
	guild.get_channel.side_effect = channels.get
	guild.get_member.side_effect = lambda user_id: member if user_id == MEMBER else None
	guild.get_emoji.return_value = None
	guild.me.id = BOT
	member.guild = guild
	guild.fetch_member = AsyncMock(side_effect=lambda user_id: member)
	return guild


@pytest.fixture
def api() -> FakeReactionRoles:
	return FakeReactionRoles()


@pytest.fixture
async def cog(guild, api) -> ReactionRoles:
	bot = MagicMock()
	bot.debug = False
	bot.locale_cache = None
	bot.shard_count = 1
	bot.shard_ids = None
	bot.shards = {}
	bot.user.id = BOT
	bot.wait_until_ready = AsyncMock()
	bot.get_guild.side_effect = lambda guild_id: guild if guild_id == GUILD else None
	bot.settings = GuildSettings(bot.event_bus)
	bot.api.reaction_roles = api
	bot.custom_response = CustomResponse(bot)
	return ReactionRoles(bot)


async def add_panel(cog: ReactionRoles, panel: ReactionRolePanel) -> None:
	"""Store a panel as if it was configured, and load it into the cog's setting."""
	api = cast(FakeReactionRoles, cog.bot.api.reaction_roles)
	api.by_guild.setdefault(GUILD, {})[panel.name] = panel
	cog.setting.remember(GUILD, await api.panels(GUILD))


def reactions_panel(**overrides) -> ReactionsPanel:
	fields = {
		"name": "colours",
		"kind": "reactions",
		"channel_id": CHANNEL,
		"options": [{"role_id": RED, "emoji": "🔴"}, {"role_id": BLUE, "emoji": "🔵"}],
		"message_channel_id": CHANNEL,
		"message_id": MESSAGE,
		**overrides,
	}
	return ReactionsPanel.model_validate(fields)


def select_panel(**overrides) -> SelectPanel:
	fields = {
		"name": "pings",
		"kind": "select",
		"channel_id": CHANNEL,
		"title": "Pick your pings",
		"options": [{"role_id": RED}, {"role_id": BLUE, "label": "Blue team", "description": "Go blue"}],
		"message_channel_id": CHANNEL,
		"message_id": MESSAGE,
		**overrides,
	}
	return SelectPanel.model_validate(fields)


def reaction(emoji: str, *, message_id: int = MESSAGE, user_id: int = MEMBER, member=None):
	return SimpleNamespace(
		guild_id=GUILD,
		channel_id=CHANNEL,
		message_id=message_id,
		user_id=user_id,
		member=member,
		emoji=discord.PartialEmoji(name=emoji),
	)


def make_interaction(guild, member) -> MagicMock:
	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.guild_id = GUILD
	interaction.user = member
	interaction.locale = discord.Locale.american_english
	interaction.response = MagicMock()
	interaction.response.send_message = AsyncMock()
	interaction.response.defer = AsyncMock()
	interaction.followup.send = AsyncMock()
	return interaction


def reply(interaction) -> str:
	"""What the bot answered a select interaction with: after acknowledging the pick, as a followup."""
	interaction.response.defer.assert_awaited_once_with()
	return interaction.followup.send.call_args.kwargs["content"]


def held(member) -> set[int]:
	return {role.id for role in member.roles}


# Reactions


async def test_a_reaction_on_a_panel_grants_its_role_and_removing_it_takes_it_away(cog, member):
	await add_panel(cog, reactions_panel())

	await cog.on_raw_reaction_add(reaction("🔴", member=member))
	assert held(member) == {RED}

	await cog.on_raw_reaction_add(reaction("🔵", member=member))
	assert held(member) == {RED, BLUE}

	await cog.on_raw_reaction_remove(reaction("🔴"))
	assert held(member) == {BLUE}


async def test_an_exclusive_reaction_panel_swaps_the_role_and_the_reaction(cog, member, roles, channels):
	await add_panel(cog, reactions_panel(exclusive=True))
	member.roles = [roles[RED], roles[GREEN]]

	await cog.on_raw_reaction_add(reaction("🔵", member=member))

	assert held(member) == {BLUE, GREEN}
	partial = channels[CHANNEL].get_partial_message.return_value
	[(emoji, user)] = [call.args for call in partial.remove_reaction.await_args_list]
	assert (emoji, user.id) == ("🔴", MEMBER)


async def test_reactions_elsewhere_by_bots_or_with_other_emojis_are_ignored(cog, member):
	await add_panel(cog, reactions_panel())
	bot_member = MagicMock(spec=discord.Member)
	bot_member.bot = True

	await cog.on_raw_reaction_add(reaction("🔴", message_id=999, member=member))
	await cog.on_raw_reaction_add(reaction("🟢", member=member))
	await cog.on_raw_reaction_add(reaction("🔴", member=bot_member, user_id=BOT))

	member.add_roles.assert_not_awaited()
	bot_member.add_roles.assert_not_awaited()


async def test_a_role_the_bot_cannot_assign_is_left_alone(cog, member):
	await add_panel(cog, reactions_panel(options=[{"role_id": HIGH, "emoji": "🔴"}]))

	await cog.on_raw_reaction_add(reaction("🔴", member=member))

	member.add_roles.assert_not_awaited()


# Select menu


@pytest.mark.parametrize(
	("before", "picked", "after", "answer"),
	[
		(set(), [RED], {RED}, "Added <@&11>."),
		({RED, BLUE}, [RED], {RED}, "Removed <@&12>."),
		({RED}, [BLUE], {BLUE}, "Added <@&12> and removed <@&11>."),
		({RED}, [RED], {RED}, "Your roles didn't change."),
		({RED, BLUE}, [], set(), "Removed <@&11> <@&12>."),
	],
	ids=["added", "removed", "changed", "unchanged", "cleared"],
)
async def test_the_select_menu_sets_the_panel_roles_and_says_what_changed(
	cog, guild, member, roles, before, picked, after, answer
):
	await add_panel(cog, select_panel())
	member.roles = [roles[GREEN], *(roles[r] for r in sorted(before))]
	interaction = make_interaction(guild, member)

	await cog.handle_select(interaction, "pings", [str(r) for r in picked])

	assert held(member) == after | {GREEN}
	assert reply(interaction) == answer


async def test_the_select_menu_refuses_a_role_the_bot_cannot_assign(cog, guild, member):
	await add_panel(cog, select_panel(options=[{"role_id": RED}, {"role_id": HIGH}]))
	interaction = make_interaction(guild, member)

	await cog.handle_select(interaction, "pings", [str(RED), str(HIGH)])

	member.add_roles.assert_not_awaited()
	assert "<@&14>" in reply(interaction)


async def test_the_select_menu_reads_the_member_fresh_so_fast_picks_do_not_stack(cog, guild, member, roles):
	"""The member in a click is a snapshot; the bot's cache lags behind the roles it just changed."""
	await add_panel(cog, select_panel(exclusive=True))
	stale = MagicMock(spec=discord.Member)
	stale.id = MEMBER
	stale.roles = []
	stale.guild = member.guild
	member.roles = [roles[RED]]
	interaction = make_interaction(guild, stale)

	await cog.handle_select(interaction, "pings", [str(BLUE)])

	assert held(member) == {BLUE}


async def test_an_exclusive_reaction_reads_the_member_fresh(cog, member, roles):
	await add_panel(cog, reactions_panel(exclusive=True))
	stale = MagicMock(spec=discord.Member)
	stale.id = MEMBER
	stale.bot = False
	stale.roles = []
	stale.guild = member.guild
	member.roles = [roles[RED]]

	await cog.on_raw_reaction_add(reaction("🔵", member=stale))

	assert held(member) == {BLUE}


async def test_a_failed_role_change_is_answered(cog, guild, member):
	await add_panel(cog, select_panel())
	member.add_roles.side_effect = discord.Forbidden(MagicMock(status=403), "nope")
	interaction = make_interaction(guild, member)

	await cog.handle_select(interaction, "pings", [str(RED)])

	assert reply(interaction) == "I couldn't change your roles. Try again later."


async def test_a_select_on_a_panel_that_is_gone_says_so(cog, guild, member):
	interaction = make_interaction(guild, member)

	await cog.handle_select(interaction, "pings", [str(RED)])

	member.add_roles.assert_not_awaited()
	assert reply(interaction) == "This role panel no longer exists."


async def test_select_values_outside_the_panel_are_ignored(cog, guild, member):
	await add_panel(cog, select_panel())
	interaction = make_interaction(guild, member)

	await cog.handle_select(interaction, "pings", [str(GREEN), "not-a-role"])

	member.add_roles.assert_not_awaited()


async def test_the_dynamic_select_routes_to_the_cog(cog, guild, member):
	await add_panel(cog, select_panel())
	interaction = make_interaction(guild, member)
	interaction.client = cog.bot
	interaction.data = {"values": [str(RED)]}
	cog.bot.get_cog.return_value = cog
	match = PanelSelect.__discord_ui_compiled_template__.fullmatch("reaction_roles:pings")
	assert match is not None
	item = await PanelSelect.from_custom_id(interaction, MagicMock(), match)

	await item.callback(interaction)

	assert held(member) == {RED}


# Panel messages


def posted(channel) -> discord.ui.LayoutView:
	return channel.send.call_args.kwargs["view"]


def texts(view: discord.ui.LayoutView) -> str:
	return "\n".join(item.content for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay))


def menus(view: discord.ui.LayoutView) -> list[discord.ui.Select]:
	return [item for item in view.walk_children() if isinstance(item, discord.ui.Select)]


async def test_a_new_reaction_panel_is_posted_with_its_reactions_and_recorded(cog, api, channels):
	await add_panel(cog, reactions_panel(title="Colours", message_channel_id=None, message_id=None))

	await cog.reconcile(GUILD)

	view = posted(channels[CHANNEL])
	assert "Colours" in texts(view)
	assert "🔴 <@&11>" in texts(view)
	message = channels[CHANNEL].send.return_value
	assert [c.args[0] for c in message.add_reaction.await_args_list] == ["🔴", "🔵"]
	assert api.by_guild[GUILD]["colours"].message_id == POSTED


async def test_a_new_select_panel_shows_its_options(cog, channels):
	await add_panel(cog, select_panel(exclusive=True, message_channel_id=None, message_id=None))

	await cog.reconcile(GUILD)

	view = posted(channels[CHANNEL])
	assert "Pick your pings" in texts(view)
	[menu] = menus(view)
	assert menu.custom_id == "reaction_roles:pings"
	assert (menu.min_values, menu.max_values) == (0, 1)
	assert [(o.label, o.value, o.description) for o in menu.options] == [
		("Red", str(RED), None),
		("Blue team", str(BLUE), "Go blue"),
	]
	assert menu.placeholder == "Pick every role you want to have"


async def test_an_inclusive_select_lets_members_pick_every_option(cog, channels):
	await add_panel(cog, select_panel(message_channel_id=None, message_id=None))

	await cog.reconcile(GUILD)

	[menu] = menus(posted(channels[CHANNEL]))
	assert menu.max_values == 2


async def test_a_changed_panel_is_edited_in_place_once(cog, channels):
	await add_panel(cog, select_panel())
	await cog.reconcile(GUILD)
	partial = channels[CHANNEL].fetch_message.return_value

	await cog.reconcile(GUILD)
	assert partial.edit.await_count == 1

	await add_panel(cog, select_panel(title="New title"))
	await cog.reconcile(GUILD)

	assert partial.edit.await_count == 2
	assert "New title" in texts(partial.edit.call_args.kwargs["view"])
	channels[CHANNEL].send.assert_not_awaited()


async def test_a_moved_panel_is_reposted_in_its_new_channel(cog, api, channels):
	await add_panel(cog, select_panel(channel_id=OTHER_CHANNEL))

	await cog.reconcile(GUILD)

	channels[CHANNEL].get_partial_message.return_value.delete.assert_awaited_once()
	channels[OTHER_CHANNEL].send.assert_awaited_once()
	stored = api.by_guild[GUILD]["pings"]
	assert (stored.message_channel_id, stored.message_id) == (OTHER_CHANNEL, POSTED)


async def test_a_message_deleted_by_hand_is_reposted(cog, api, channels):
	await add_panel(cog, select_panel())
	channels[CHANNEL].fetch_message.side_effect = discord.NotFound(MagicMock(status=404), "gone")

	await cog.reconcile(GUILD)

	channels[CHANNEL].send.assert_awaited_once()
	assert api.by_guild[GUILD]["pings"].message_id == POSTED


async def test_a_disabled_panel_loses_its_message(cog, api, channels):
	await add_panel(cog, select_panel(enabled=False))

	await cog.reconcile(GUILD)

	channels[CHANNEL].get_partial_message.return_value.delete.assert_awaited_once()
	channels[CHANNEL].send.assert_not_awaited()
	assert api.by_guild[GUILD]["pings"].message_id is None


async def test_a_deleted_panel_loses_its_message(cog, api, channels):
	await add_panel(cog, select_panel())
	await cog.reconcile(GUILD)

	del api.by_guild[GUILD]["pings"]
	cog.setting.remember(GUILD, [])
	await cog.reconcile(GUILD)

	channels[CHANNEL].get_partial_message.return_value.delete.assert_awaited_once()


async def test_a_panel_the_bot_cannot_post_is_turned_off(cog, api, channels):
	await add_panel(cog, select_panel(message_channel_id=None, message_id=None))
	channels[CHANNEL].permissions_for.return_value = discord.Permissions(view_channel=True)

	await cog.reconcile(GUILD)

	channels[CHANNEL].send.assert_not_awaited()
	assert api.by_guild[GUILD]["pings"].enabled is False


async def test_editing_a_reaction_panel_adds_only_its_missing_reactions(cog, channels):
	await add_panel(cog, reactions_panel())
	fetched = channels[CHANNEL].fetch_message.return_value
	fetched.reactions = [SimpleNamespace(emoji="🔴", me=True), SimpleNamespace(emoji="🔵", me=False)]

	await cog.reconcile(GUILD)

	fetched.edit.assert_awaited_once()
	assert [c.args[0] for c in fetched.add_reaction.await_args_list] == ["🔵"]


async def test_a_renamed_panel_keeps_its_message(cog, api, channels):
	await add_panel(cog, select_panel())
	await cog.reconcile(GUILD)

	renamed = api.by_guild[GUILD].pop("pings").model_copy(update={"name": "roles"})
	api.by_guild[GUILD]["roles"] = renamed
	cog.setting.remember(GUILD, [renamed])
	await cog.reconcile(GUILD)

	channels[CHANNEL].get_partial_message.return_value.delete.assert_not_awaited()
	channels[CHANNEL].send.assert_not_awaited()


async def test_a_message_the_api_could_not_record_is_taken_down_again(cog, api, channels):
	await add_panel(cog, select_panel(message_channel_id=None, message_id=None))
	api.set_message = AsyncMock(side_effect=ApiUnavailable("down"))

	await cog.reconcile(GUILD)

	channels[CHANNEL].send.return_value.delete.assert_awaited_once()


async def test_turning_a_panel_off_keeps_a_newer_edit(cog, api, channels):
	await add_panel(cog, select_panel(message_channel_id=None, message_id=None))
	channels[CHANNEL].permissions_for.return_value = discord.Permissions(view_channel=True)
	api.by_guild[GUILD]["pings"] = api.by_guild[GUILD]["pings"].model_copy(update={"title": "Edited meanwhile"})

	await cog.reconcile(GUILD)

	assert api.by_guild[GUILD]["pings"].enabled is False
	assert api.by_guild[GUILD]["pings"].title == "Edited meanwhile"
