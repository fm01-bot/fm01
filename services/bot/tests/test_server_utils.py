"""Tests for PR 5: server stats channels, DM personal reminders in Utility, and Hungarian Community name days."""

from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, MagicMock

import discord
from cogs.namedays import Namedays, is_nameday_eligible, lookup_namedays
from cogs.server_stats import ServerStats, compute_metric
from cogs.utility import ReminderScheduler, Utility
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from tests.fake_api import FakeServerUtils

from api import NamedayConfig, ServerStatsConfig, StatsChannel

GUILD_ID = 700


def _make_bot() -> MagicMock:
	bot = MagicMock()
	bot.user = MagicMock()
	bot.user.name = "fm01"
	bot.settings = GuildSettings(LocalEventBus())
	bot.api.server_utils = FakeServerUtils()
	bot.locale_cache = {}
	bot.shard_count = 1
	bot.shard_ids = [0]
	bot.shards = {0: MagicMock()}
	bot.custom_response.get_message = AsyncMock(return_value={"content": "reminder!"})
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


async def test_counting_humans_loads_the_members_that_are_not_cached():
	human = MagicMock(spec=discord.Member, bot=False)
	channel = MagicMock(spec=discord.VoiceChannel, edit=AsyncMock())
	guild = MagicMock(spec=discord.Guild, id=GUILD_ID, chunked=False, members=[human])
	guild.get_channel.return_value = channel
	guild.chunk = AsyncMock(side_effect=lambda cache: guild.members.append(human))
	cfg = ServerStatsConfig(channels=[StatsChannel(channel_id=10, metric="humans", template="{count}")])

	await ServerStats(_make_bot()).refresh_guild_stats(guild, cfg)

	channel.edit.assert_awaited_once_with(name="2")


def test_compute_metric_supported_metrics():
	human = MagicMock(spec=discord.Member, bot=False)
	bot_member = MagicMock(spec=discord.Member, bot=True)
	guild = MagicMock(spec=discord.Guild)
	guild.member_count = 12
	guild.members = [human, human, bot_member]
	guild.roles = [MagicMock(), MagicMock(), MagicMock(), MagicMock()]
	guild.channels = [MagicMock(), MagicMock(), MagicMock()]
	guild.premium_subscription_count = 5

	assert compute_metric(guild, "members") == 12
	assert compute_metric(guild, "humans") == 2
	assert compute_metric(guild, "bots") == 1
	assert compute_metric(guild, "roles") == 4
	assert compute_metric(guild, "channels") == 3
	assert compute_metric(guild, "boosts") == 5


async def test_reminder_create_and_dm_only_delivery():
	bot = _make_bot()
	cog = Utility(bot)
	scheduler = MagicMock(spec=ReminderScheduler)
	cog.reminders = scheduler

	ctx = MagicMock()
	ctx.author = MagicMock(spec=discord.Member, id=55)
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.channel = MagicMock(spec=discord.TextChannel, id=200)
	ctx.message = MagicMock(jump_url="https://discord.com/channels/700/200/1")
	ctx.send = AsyncMock()

	await cog.remind.callback(cog, ctx, "10m", message="buy milk")
	scheduler.schedule_at.assert_called_once()
	assert len(bot.api.server_utils.reminders) == 1
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.kwargs["reminder"] == "buy milk"
	assert "content" not in ctx.send.await_args.kwargs

	# Deliver reminder ONLY via DM (never in guild channel)
	channel = MagicMock(spec=discord.TextChannel)
	channel.send = AsyncMock()
	guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	guild.get_channel_or_thread = MagicMock(return_value=channel)
	bot.get_guild = MagicMock(return_value=guild)
	user = MagicMock(spec=discord.User, id=55, send=AsyncMock())
	bot.get_user = MagicMock(return_value=user)

	real_sched = ReminderScheduler(bot)
	rid = next(iter(bot.api.server_utils.reminders))
	await real_sched.process_expired(rid, 0)
	user.send.assert_awaited_once()
	channel.send.assert_not_awaited()
	assert rid not in bot.api.server_utils.reminders


async def test_namedays_requires_hungarian_community_and_sends_via_webhook():
	bot = _make_bot()
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.features = ["COMMUNITY"]
	guild.preferred_locale = discord.Locale.hungarian
	guild.me = MagicMock(avatar=None)
	bot.get_guild = MagicMock(return_value=guild)

	assert is_nameday_eligible(bot, None) is False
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

	# Calendar lookup & daily dispatch via webhook
	assert lookup_namedays(8, 20) is not None
	webhook = MagicMock(spec=discord.Webhook)
	webhook.name = "fm01 - Névnapok"
	webhook.send = AsyncMock()
	ch = MagicMock(spec=discord.TextChannel)
	ch.id = 55
	ch.webhooks = AsyncMock(return_value=[])
	ch.create_webhook = AsyncMock(return_value=webhook)
	guild.get_channel_or_thread = MagicMock(return_value=ch)
	await bot.api.server_utils.set_namedays(GUILD_ID, NamedayConfig(enabled=True, channel_id=55))
	cog = Namedays(bot)

	sent = await cog.dispatch_namedays(datetime.date(2026, 8, 20))
	assert sent == 1
	ch.create_webhook.assert_awaited_once_with(name="fm01 - Névnapok", avatar=None)
	webhook.send.assert_awaited_once()
	# Same day does not double-post
	assert await cog.dispatch_namedays(datetime.date(2026, 8, 20)) == 0
