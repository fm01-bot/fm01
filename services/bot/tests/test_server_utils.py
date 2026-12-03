"""Tests for PR 5: server stats channels, personal reminders, and Hungarian Community-only name days."""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, MagicMock

import discord
from cogs.reminders import Reminders, ReminderScheduler
from cogs.server_stats import ServerStats, is_nameday_eligible, lookup_namedays
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from tests.fake_api import FakeServerUtils

from api import NamedayConfig, ServerStatsConfig, StatsChannel

GUILD_ID = 700


def _make_bot() -> MagicMock:
	bot = MagicMock()
	bot.settings = GuildSettings(LocalEventBus())
	bot.api.server_utils = FakeServerUtils()
	bot.locale_cache = {}
	bot.shard_count = 1
	bot.shard_ids = [0]
	bot.shards = {0: MagicMock()}
	bot.custom_response.get_message = AsyncMock(return_value={"content": "reminder!"})
	bot.custom_response.get_list = AsyncMock(return_value=[{"content": "list"}])
	return bot


async def test_stats_refresh_edits_only_when_name_changes():
	bot = _make_bot()
	cog = ServerStats(bot)
	ch = MagicMock(spec=discord.VoiceChannel)
	ch.id = 10
	ch.name = "Members: 0"
	ch.edit = AsyncMock()

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.member_count = 42
	guild.members = []
	guild.roles = []
	guild.channels = [ch]
	guild.premium_subscription_count = 0
	guild.get_channel = MagicMock(return_value=ch)

	cfg = ServerStatsConfig(channels=[StatsChannel(channel_id=10, metric="members", template="Members: {count}")])
	assert await cog.refresh_guild_stats(guild, cfg) == 1
	ch.edit.assert_awaited_once_with(name="Members: 42")

	ch.name = "Members: 42"
	ch.edit.reset_mock()
	assert await cog.refresh_guild_stats(guild, cfg) == 0
	ch.edit.assert_not_awaited()


async def test_reminder_create_list_delete_and_delivery():
	bot = _make_bot()
	scheduler = MagicMock(spec=ReminderScheduler)
	cog = Reminders(bot, scheduler)

	ctx = MagicMock()
	ctx.author = MagicMock(spec=discord.Member, id=55)
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.channel = MagicMock(spec=discord.TextChannel, id=200)
	ctx.message = MagicMock(jump_url="https://discord.com/channels/700/200/1")
	ctx.send = AsyncMock()

	await cog.remind.callback(cog, ctx, "10m", message="buy milk")
	scheduler.schedule_at.assert_called_once()
	assert len(bot.api.server_utils.reminders) == 1

	# Deliver reminder in origin channel
	channel = MagicMock(spec=discord.TextChannel)
	channel.send = AsyncMock()
	guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	guild.get_channel_or_thread = MagicMock(return_value=channel)
	bot.get_guild = MagicMock(return_value=guild)
	bot.get_user = MagicMock(return_value=MagicMock(spec=discord.User, id=55, send=AsyncMock()))

	real_sched = ReminderScheduler(bot)
	rid = next(iter(bot.api.server_utils.reminders))
	await real_sched.process_expired(rid, GUILD_ID)
	channel.send.assert_awaited_once()
	assert rid not in bot.api.server_utils.reminders

	# Delete nonexistent
	await cog.delete.callback(cog, ctx, 999)
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "reminders.errors.not_found"


async def test_namedays_requires_hungarian_community_and_bot_membership():
	bot = _make_bot()
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.features = ["COMMUNITY"]
	guild.preferred_locale = discord.Locale.hungarian

	# Not in guild -> ineligible
	bot.get_guild = MagicMock(return_value=None)
	assert is_nameday_eligible(bot, guild) is False

	# In guild, HU, COMMUNITY -> eligible
	bot.get_guild = MagicMock(return_value=guild)
	assert is_nameday_eligible(bot, guild) is True

	# Non-community -> ineligible
	guild.features = []
	assert is_nameday_eligible(bot, guild) is False

	# English preferred_locale without HU override -> ineligible
	guild.features = ["COMMUNITY"]
	guild.preferred_locale = discord.Locale.american_english
	assert is_nameday_eligible(bot, guild) is False

	# HU locale override on COMMUNITY guild -> eligible
	bot.locale_cache[GUILD_ID] = "hu"
	assert is_nameday_eligible(bot, guild) is True

	# Calendar lookup & daily dispatch
	assert lookup_namedays(8, 20) is not None
	ch = MagicMock(spec=discord.TextChannel)
	ch.send = AsyncMock()
	guild.get_channel_or_thread = MagicMock(return_value=ch)
	await bot.api.server_utils.set_namedays(GUILD_ID, NamedayConfig(enabled=True, channel_id=55))
	cog = ServerStats(bot)

	sent = await cog.dispatch_namedays(datetime.date(2026, 8, 20))
	assert sent == 1
	ch.send.assert_awaited_once()
	# Same day does not double-post
	assert await cog.dispatch_namedays(datetime.date(2026, 8, 20)) == 0
