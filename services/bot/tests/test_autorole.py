from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from cogs.join_leave import JoinLeave
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from tests.fake_api import FakeAutoRole, FakeGreetings

from api import AutoRoles, GreetingConfig

GUILD = 12345


def make_role(role_id: int, position: int, *, assignable: bool = True) -> MagicMock:
	role = MagicMock(spec=discord.Role)
	role.id = role_id
	role.name = f"role-{role_id}"
	role.position = position
	role.is_assignable.return_value = assignable
	return role


def make_bot() -> MagicMock:
	bot = MagicMock()
	bot.settings = GuildSettings(LocalEventBus())
	bot.api.autorole = FakeAutoRole()
	bot.api.greetings = FakeGreetings()
	bot.custom_response.get_message = AsyncMock(return_value="Autorole")
	return bot


def make_guild(*roles: MagicMock) -> MagicMock:
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD
	guild.owner_id = 1
	guild.roles = list(roles)
	by_id = {r.id: r for r in roles}
	guild.get_role.side_effect = by_id.get
	return guild


def make_member(guild: MagicMock, *, bot: bool = False, pending: bool = False) -> MagicMock:
	member = MagicMock(spec=discord.Member)
	member.guild = guild
	member.id = 777
	member.bot = bot
	member.pending = pending
	member.add_roles = AsyncMock()
	return member


# Granting on join


@pytest.mark.asyncio
async def test_a_joining_member_gets_every_autorole_that_still_exists():
	red, blue = make_role(1, 1), make_role(2, 2)
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1, 99, 2]  # 99 was deleted
	member = make_member(make_guild(red, blue))

	await JoinLeave(bot).on_member_join(member)

	member.add_roles.assert_awaited_once_with(red, blue, reason="Autorole")


@pytest.mark.asyncio
async def test_nothing_is_granted_without_autoroles():
	bot = make_bot()
	member = make_member(make_guild(make_role(1, 1)))

	await JoinLeave(bot).on_member_join(member)

	member.add_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_bots_get_no_autoroles():
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1]
	member = make_member(make_guild(make_role(1, 1)), bot=True)

	await JoinLeave(bot).on_member_join(member)

	member.add_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_member_in_membership_screening_gets_the_roles_once_they_pass_it():
	red = make_role(1, 1)
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1]
	guild = make_guild(red)
	before, after = make_member(guild, pending=True), make_member(guild)
	cog = JoinLeave(bot)

	await cog.on_member_join(before)
	before.add_roles.assert_not_awaited()

	await cog.on_member_update(before, after)
	after.add_roles.assert_awaited_once_with(red, reason="Autorole")


@pytest.mark.asyncio
async def test_other_member_updates_grant_nothing():
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1]
	guild = make_guild(make_role(1, 1))
	cog = JoinLeave(bot)

	for before, after in [
		(make_member(guild), make_member(guild)),  # already screened, e.g. a nickname change
		(make_member(guild, pending=True), make_member(guild, pending=True)),  # still screening
		(make_member(guild, bot=True, pending=True), make_member(guild, bot=True)),
	]:
		await cog.on_member_update(before, after)
		after.add_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_refused_grant_doesnt_stop_the_join_message():
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1]
	bot.api.greetings.configs[("join", GUILD)] = GreetingConfig(enabled=True, channel_id=5, message="hi")
	guild = make_guild(make_role(1, 1))
	channel = MagicMock(spec=discord.TextChannel)
	channel.send = AsyncMock()
	guild.get_channel.return_value = channel
	member = make_member(guild)
	member.add_roles.side_effect = discord.Forbidden(MagicMock(status=403), "Missing Permissions")
	cog = JoinLeave(bot)

	await cog.on_member_join(member)

	channel.send.assert_awaited_once_with("hi")


def test_autoroles_are_capped_at_ten_and_unique():
	with pytest.raises(ValueError):
		AutoRoles(role_ids=list(range(11)))
	with pytest.raises(ValueError):
		AutoRoles(role_ids=[1, 1])
