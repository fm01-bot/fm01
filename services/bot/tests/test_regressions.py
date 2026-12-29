"""Tests for bugs that were fixed once and must not come back, across cogs."""

from __future__ import annotations

import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import yaml
from cogs.afk import AFK
from cogs.automod import AutoMod, AutoModConfig
from cogs.log import Logging
from cogs.log.settings import LogConfig
from cogs.mod import Ban, Cases, CaseStore, Moderation, Mute
from cogs.say import Say
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from helpers.level_card import create_level_card
from tests.fake_api import FakeCases

from api import AfkMember

GUILD_ID = 1 << 22


async def test_automod_raw_message_edit_inspects_payload_message_without_refetching():
	bot = MagicMock()
	cog = AutoMod(bot)
	cfg = AutoModConfig(guild_id=GUILD_ID, is_on=True)
	cog.get_config = AsyncMock(return_value=cfg)
	cog.inspect_message = AsyncMock()

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_member = MagicMock(return_value=None)
	channel = MagicMock(spec=discord.TextChannel)
	edited_msg = MagicMock(spec=discord.Message)
	channel.fetch_message = AsyncMock(side_effect=AssertionError("edits must not cost a REST call"))
	guild.get_channel_or_thread = MagicMock(return_value=channel)
	bot.get_guild = MagicMock(return_value=guild)

	payload = SimpleNamespace(
		guild_id=GUILD_ID,
		channel_id=10,
		message_id=20,
		cached_message=None,
		message=edited_msg,
		data={"content": "discord.gg/spam", "author": {"id": "55", "bot": False}},
	)

	await cog.on_raw_message_edit(cast(Any, payload))

	cog.inspect_message.assert_awaited_once_with(edited_msg, skip_spam=True)


async def test_log_raw_listeners_fire_without_message_cache():
	api = SimpleNamespace(log=SimpleNamespace(get=AsyncMock(return_value=None)))
	bot = SimpleNamespace(
		api=api,
		settings=GuildSettings(LocalEventBus()),
		message_logging_guilds=set(),
		custom_response=MagicMock(),
		session=None,
		user=None,
		get_guild=MagicMock(),
		get_user=MagicMock(return_value=None),
	)
	cog = Logging(cast(Any, bot))
	cog._send = AsyncMock()

	channel = MagicMock(spec=discord.TextChannel)
	channel.id = 10
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_channel_or_thread = MagicMock(return_value=channel)
	guild.get_member = MagicMock(return_value=None)
	bot.get_guild.return_value = guild
	cog.config.setting.remember(GUILD_ID, LogConfig(GUILD_ID, is_on=True, channel_id=10))

	await cog.on_raw_bulk_message_delete(
		cast(Any, SimpleNamespace(guild_id=GUILD_ID, channel_id=10, message_ids={1, 2, 3}))
	)
	assert cog._send.await_args is not None
	assert cog._send.await_args.args[1] == "on_bulk_message_delete"
	assert cog._send.await_args.kwargs["count"] == 3

	await cog.on_raw_reaction_add(
		cast(
			Any,
			SimpleNamespace(
				guild_id=GUILD_ID,
				channel_id=10,
				message_id=20,
				user_id=99,
				member=None,
				emoji=discord.PartialEmoji(name="⭐"),
			),
		)
	)
	assert cog._send.await_args.args[1] == "on_reaction_add"

	await cog.on_raw_reaction_clear(cast(Any, SimpleNamespace(guild_id=GUILD_ID, channel_id=10, message_id=20)))
	assert cog._send.await_args.args[1] == "on_reaction_clear"

	await cog.on_raw_poll_vote_add(
		cast(Any, SimpleNamespace(guild_id=GUILD_ID, channel_id=10, user_id=99, message_id=20, answer_id=1))
	)
	assert cog._send.await_args.args[1] == "on_poll_vote_add"


async def test_ban_after_deletion_notifies_unbanned_user_outside_guild():
	bot = MagicMock()
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_member = MagicMock(return_value=None)
	user = MagicMock(spec=discord.User)
	user.id = 42
	user.send = AsyncMock()
	mod = MagicMock(spec=discord.Member)
	mod.id = 1

	ban = Ban(100, bot, guild, user, mod)
	ban._notify = AsyncMock()

	await ban.after_deletion()

	ban._notify.assert_awaited_once_with("mod.unban.notify", ban=ban)


async def test_editing_active_mute_expiry_updates_discord_timeout():
	bot = MagicMock()
	bot.api.cases = FakeCases()
	member = MagicMock(spec=discord.Member)
	member.id = 2
	member.timeout = AsyncMock()
	member.edit = AsyncMock()
	member.send = AsyncMock()
	moderator = MagicMock(spec=discord.Member)
	moderator.id = 1
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_member = MagicMock(side_effect=lambda uid: member if uid == 2 else moderator)
	bot.get_guild = MagicMock(return_value=guild)
	bot.get_user = MagicMock(side_effect=lambda uid: member if uid == 2 else moderator)

	scheduler = MagicMock()
	store = CaseStore(bot, scheduler)
	now = datetime.datetime.now(tz=datetime.UTC)
	with patch("cogs.mod.cases.custom_response.CustomResponse") as resp_cls:
		resp_cls.return_value.get_message = AsyncMock(return_value="edited")
		mute = await store.open(Mute(55, bot, guild, member, moderator, now + datetime.timedelta(minutes=10)))
		assert mute is not None
		member.timeout.reset_mock()

		new_expiry = now + datetime.timedelta(hours=2)
		await store.edit(mute, expires=new_expiry)

	member.timeout.assert_awaited_once()
	assert member.timeout.await_args is not None
	applied_until = member.timeout.await_args.args[0]
	assert applied_until == new_expiry


async def test_warn_uses_already_converted_member_without_reconverting():
	bot = MagicMock()
	store = MagicMock()
	store.open = AsyncMock()
	cog = Moderation(bot, store)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild)
	ctx.guild.id = GUILD_ID
	ctx.guild.owner_id = 999
	ctx.author = MagicMock(spec=discord.Member)
	ctx.author.id = 1
	ctx.author.top_role = 10
	ctx.me = MagicMock(spec=discord.Member)
	ctx.me.id = 2
	ctx.me.top_role = 20
	ctx.message = MagicMock(id=777, reference=None)
	ctx.send = AsyncMock()

	target = MagicMock(spec=discord.Member)
	target.id = 3
	target.name = "ambiguous"
	target.guild = ctx.guild
	target.top_role = 1

	with patch("discord.ext.commands.MemberConverter.convert", side_effect=AssertionError("must not reconvert")):
		await cog.warn.callback(cog, ctx, target, reason="spam")

	store.open.assert_awaited_once()
	ctx.send.assert_awaited_once()


async def test_case_list_accepts_non_member_user():
	bot = MagicMock()
	store = MagicMock()
	store.for_user = AsyncMock(return_value=[])
	cog = Cases(bot, store)
	cog.custom_response = MagicMock()
	cog.custom_response.get_list = AsyncMock(return_value=[{"content": "none"}])

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild)
	ctx.author = MagicMock(spec=discord.Member)
	ctx.author.id = 1
	ctx.author.guild_permissions = discord.Permissions(moderate_members=True)
	ctx.send = AsyncMock()

	banned_user = MagicMock(spec=discord.User)
	banned_user.id = 404

	await cog.list.callback(cog, ctx, user=banned_user)

	store.for_user.assert_awaited_once_with(ctx.guild, banned_user, "all")
	ctx.send.assert_awaited_once_with(content="none")


async def test_channel_say_sends_confirmation_reply():
	bot = MagicMock()
	cog = Say(bot)

	ctx = MagicMock()
	ctx.author = MagicMock(spec=discord.Member)
	ctx.send = AsyncMock()
	channel = MagicMock(spec=discord.TextChannel)
	channel.guild = ctx.author.guild
	channel.permissions_for = MagicMock(return_value=discord.Permissions(manage_messages=True, send_messages=True))
	channel.send = AsyncMock()

	await cog.channel_say.callback(cog, ctx, channel, message="hello world")

	channel.send.assert_awaited_once()
	ctx.send.assert_awaited_once_with("say.channel", channel=channel)


async def test_afk_consumes_multi_word_reason_and_filters_cache_by_shard():
	bot = MagicMock()
	bot.shard_count = 4
	bot.shard_ids = [0]
	bot.shards = {0: MagicMock()}
	owned_guild = 0 << 22
	other_guild = 1 << 22
	bot.api.afk.away = AsyncMock(
		return_value=[
			AfkMember(guild_id=owned_guild, user_id=10, message="eating lunch", previous_nick="Alice"),
			AfkMember(guild_id=other_guild, user_id=20, message="sleeping", previous_nick="Bob"),
		]
	)
	cog = AFK(bot)
	await cog.cog_load()

	assert (owned_guild, 10) in cog.afk_cache
	assert (other_guild, 20) not in cog.afk_cache
	assert cog.afk.clean_params["reason"].kind.name == "KEYWORD_ONLY"


async def test_create_level_card_renders_in_worker_thread():
	user = MagicMock(spec=discord.Member)
	user.display_name = "Tester"
	user.name = "tester"
	user.display_avatar.with_format.return_value.with_size.return_value.read = AsyncMock(return_value=b"")

	with patch("helpers.level_card.asyncio.to_thread", new_callable=AsyncMock) as to_thread:
		to_thread.return_value = MagicMock()
		await create_level_card(user=user, rank=1, level=5, current_xp=50, needed_xp=100)

	to_thread.assert_awaited_once()


def test_example_config_includes_all_recent_modules():
	example_path = Path(__file__).resolve().parent.parent / "config.yml.example"
	data = yaml.safe_load(example_path.read_text(encoding="utf-8"))
	modules = set(data["modules"])
	assert {"bear_trap", "suggestions", "utility"} <= modules
