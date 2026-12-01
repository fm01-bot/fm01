from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from cogs.config import Config
from cogs.join_leave import JoinLeave
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from helpers.cli_parser import CLIParseError, CLIParser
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
	cog.format_message = MagicMock(return_value="hi")

	await cog.on_member_join(member)

	channel.send.assert_awaited_once_with("hi")


# ?!config autorole


def make_ctx(bot: MagicMock, guild: MagicMock, author_top: int = 10) -> MagicMock:
	ctx = MagicMock()
	ctx.bot = bot
	ctx.guild = guild
	ctx.author = MagicMock(spec=discord.Member)
	ctx.author.id = 2
	ctx.author.top_role = make_role(1000, author_top)
	ctx.send = AsyncMock()
	return ctx


async def run(ctx: MagicMock, line: str) -> str:
	node, opts = Config(ctx.bot).parser.parse(CLIParser.split_args(line))
	assert node.callback is not None
	await node.callback(ctx, **opts)
	return ctx.send.call_args.kwargs["content"]


@pytest.mark.asyncio
async def test_config_autorole_add_appends_a_role():
	red, blue = make_role(1, 1), make_role(2, 2)
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1]
	ctx = make_ctx(bot, make_guild(red, blue))

	out = await run(ctx, "autorole add 2")

	assert bot.api.autorole.roles[GUILD] == [1, 2]
	assert "role-2" in out


@pytest.mark.asyncio
async def test_config_autorole_add_takes_at_most_ten():
	roles = [make_role(i, i) for i in range(1, 12)]
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = list(range(1, 11))
	ctx = make_ctx(bot, make_guild(*roles), author_top=50)

	with pytest.raises(CLIParseError, match="10"):
		await run(ctx, "autorole add 11")
	assert bot.api.autorole.roles[GUILD] == list(range(1, 11))


@pytest.mark.asyncio
async def test_config_autorole_add_refuses_a_role_twice():
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1]
	ctx = make_ctx(bot, make_guild(make_role(1, 1)))

	with pytest.raises(CLIParseError, match="already"):
		await run(ctx, "autorole add 1")


@pytest.mark.asyncio
async def test_config_autorole_add_refuses_roles_the_bot_cant_hand_out():
	bot = make_bot()
	ctx = make_ctx(bot, make_guild(make_role(1, 1, assignable=False)))

	with pytest.raises(CLIParseError, match="can't"):
		await run(ctx, "autorole add 1")
	assert GUILD not in bot.api.autorole.roles


@pytest.mark.asyncio
async def test_config_autorole_add_refuses_roles_at_or_above_the_authors_top_role():
	bot = make_bot()
	ctx = make_ctx(bot, make_guild(make_role(1, 5)), author_top=5)

	with pytest.raises(CLIParseError, match="below your"):
		await run(ctx, "autorole add 1")


@pytest.mark.asyncio
async def test_config_autorole_add_lets_the_owner_hand_out_roles_above_their_own():
	bot = make_bot()
	guild = make_guild(make_role(1, 5))
	ctx = make_ctx(bot, guild, author_top=0)
	guild.owner_id = ctx.author.id

	await run(ctx, "autorole add 1")

	assert bot.api.autorole.roles[GUILD] == [1]


@pytest.mark.asyncio
async def test_config_autorole_add_refuses_unknown_roles():
	bot = make_bot()
	ctx = make_ctx(bot, make_guild())

	with pytest.raises(CLIParseError, match="not found"):
		await run(ctx, "autorole add nope")


@pytest.mark.asyncio
async def test_config_autorole_remove_drops_a_role_even_if_it_was_deleted():
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1, 99]
	ctx = make_ctx(bot, make_guild(make_role(1, 1)))

	await run(ctx, "autorole remove 99")

	assert bot.api.autorole.roles[GUILD] == [1]


@pytest.mark.asyncio
async def test_config_autorole_list_names_the_roles():
	bot = make_bot()
	bot.api.autorole.roles[GUILD] = [1, 99]
	ctx = make_ctx(bot, make_guild(make_role(1, 1)))

	out = await run(ctx, "autorole list")

	assert "@role-1" in out
	assert "99 (deleted)" in out


@pytest.mark.asyncio
async def test_config_autorole_writes_update_the_cache_the_join_listener_reads():
	bot = make_bot()
	red = make_role(1, 1)
	guild = make_guild(red)
	await JoinLeave(bot).autorole.get(GUILD)  # caches "none"

	await run(make_ctx(bot, guild), "autorole add 1")
	member = make_member(guild)
	await JoinLeave(bot).on_member_join(member)

	member.add_roles.assert_awaited_once_with(red, reason="Autorole")


def test_autoroles_are_capped_at_ten_and_unique():
	with pytest.raises(ValueError):
		AutoRoles(role_ids=list(range(11)))
	with pytest.raises(ValueError):
		AutoRoles(role_ids=[1, 1])
