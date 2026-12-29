"""Tests for PR 4: bot autorole, antialt, whitelist, verification CAPTCHA, and role-based auto-nicknames."""

from __future__ import annotations

import asyncio
import datetime
from unittest.mock import AsyncMock, MagicMock

import discord
from cogs.defense import Defense, VerifySubmitView, render_audio_captcha, render_image_captcha
from cogs.join_leave import JoinLeave
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from tests.fake_api import FakeAutoRole, FakeDefense, FakeGreetings

from api import (
	AntiAltConfig,
	AutoNickConfig,
	AutoNickRule,
	GreetingConfig,
	ServerDefenseConfig,
	VerificationConfig,
	WhitelistConfig,
)

GUILD_ID = 500


def _make_bot() -> MagicMock:
	bot = MagicMock()
	bot.settings = GuildSettings(LocalEventBus())
	bot.api.defense = FakeDefense()
	bot.api.autorole = FakeAutoRole()
	bot.api.greetings = FakeGreetings()
	bot.custom_response.get_message = AsyncMock(return_value={"content": "notice"})
	return bot


def _role(role_id: int, position: int) -> MagicMock:
	role = MagicMock(spec=discord.Role)
	role.id = role_id
	role.name = f"role-{role_id}"
	role.position = position
	role.__ge__ = lambda self, other: self.position >= other.position
	return role


async def test_bot_autorole_grants_only_to_bots():
	bot = _make_bot()
	bot.api.autorole.roles[GUILD_ID] = [1]
	bot.api.autorole.bot_roles[GUILD_ID] = [2]
	human_role, bot_role = _role(1, 1), _role(2, 2)
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_role = MagicMock(side_effect={1: human_role, 2: bot_role}.get)

	joining_bot = MagicMock(spec=discord.Member)
	joining_bot.guild = guild
	joining_bot.id = 99
	joining_bot.bot = True
	joining_bot.pending = False
	joining_bot.add_roles = AsyncMock()

	await JoinLeave(bot).on_member_join(joining_bot)
	joining_bot.add_roles.assert_awaited_once_with(bot_role, reason=None)


async def test_whitelist_kicks_unlisted_and_bypasses_antialt():
	bot = _make_bot()
	cog = Defense(bot)
	await bot.api.defense.set(
		GUILD_ID,
		ServerDefenseConfig(
			antialt=AntiAltConfig(enabled=True, min_account_age_days=30),
			whitelist=WhitelistConfig(enabled=True, user_ids=[10]),
		),
	)

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.owner_id = 1
	guild.me = MagicMock(spec=discord.Member, top_role=_role(99, 50))

	stranger = MagicMock(spec=discord.Member)
	stranger.id = 20
	stranger.bot = False
	stranger.guild = guild
	stranger.created_at = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(days=100)
	stranger.send = AsyncMock()
	stranger.kick = AsyncMock()

	await cog.on_member_join(stranger)
	stranger.kick.assert_awaited_once()

	listed_new_account = MagicMock(spec=discord.Member)
	listed_new_account.id = 10
	listed_new_account.bot = False
	listed_new_account.guild = guild
	listed_new_account.top_role = _role(1, 1)
	listed_new_account.roles = []
	listed_new_account.created_at = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(days=1)
	listed_new_account.kick = AsyncMock()

	await cog.on_member_join(listed_new_account)
	listed_new_account.kick.assert_not_awaited()


async def test_antialt_kicks_young_accounts():
	bot = _make_bot()
	cog = Defense(bot)
	await bot.api.defense.set(
		GUILD_ID,
		ServerDefenseConfig(antialt=AntiAltConfig(enabled=True, min_account_age_days=14)),
	)

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.owner_id = 1
	guild.me = MagicMock(spec=discord.Member, top_role=_role(99, 50))

	young = MagicMock(spec=discord.Member)
	young.id = 30
	young.bot = False
	young.guild = guild
	young.created_at = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(days=2)
	young.send = AsyncMock()
	young.kick = AsyncMock()

	await cog.on_member_join(young)
	young.kick.assert_awaited_once()


async def test_autonick_picks_highest_matching_role_and_truncates():
	bot = _make_bot()
	cog = Defense(bot)
	low, high = _role(10, 2), _role(20, 8)
	await bot.api.defense.set_autonick(
		GUILD_ID,
		AutoNickConfig(
			rules=[AutoNickRule(role_id=10, template="[Low] {name}"), AutoNickRule(role_id=20, template="[VIP] {name}")]
		),
	)

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.owner_id = 1
	guild.me = MagicMock(spec=discord.Member, top_role=_role(99, 50))

	before = MagicMock(spec=discord.Member)
	before.roles = [low]
	after = MagicMock(spec=discord.Member)
	after.id = 7
	after.bot = False
	after.guild = guild
	after.name = "A" * 40
	after.display_name = "Alice"
	after.global_name = "Alice"
	after.nick = None
	after.roles = [low, high]
	after.top_role = high
	after.edit = AsyncMock()

	await cog.on_member_update(before, after)
	after.edit.assert_awaited_once()
	assert after.edit.await_args is not None
	applied = after.edit.await_args.kwargs["nick"]
	assert applied.startswith("[VIP] ")
	assert len(applied) == 32


async def test_verification_flow_and_captcha_renderers():
	img = render_image_captcha("AB34CD")
	assert img.getvalue()[:8] == b"\x89PNG\r\n\x1a\n"
	# Audio renderer returns BytesIO if espeak-ng is installed, or None cleanly if not.
	audio = render_audio_captcha("AB34CD")
	assert audio is None or audio.getvalue()[:4] == b"RIFF"

	bot = _make_bot()
	cog = Defense(bot)
	verified_role = _role(77, 3)
	await bot.api.defense.set(
		GUILD_ID,
		ServerDefenseConfig(verification=VerificationConfig(enabled=True, role_id=77, mode="code", max_attempts=2)),
	)

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_role = MagicMock(return_value=verified_role)
	member = MagicMock(spec=discord.Member)
	member.id = 88
	member.roles = []
	member.add_roles = AsyncMock()

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.user = member
	interaction.response = MagicMock()
	interaction.response.is_done = MagicMock(return_value=False)
	interaction.response.send_message = AsyncMock()

	await cog.start_verification(interaction)
	assert interaction.response.send_message.await_args is not None
	sent_view = interaction.response.send_message.await_args.kwargs["view"]
	assert isinstance(sent_view, VerifySubmitView)
	assert sent_view.has_components_v2()
	assert "content" not in interaction.response.send_message.await_args.kwargs
	expected_code = cog._challenges[(GUILD_ID, 88)][0]

	# Wrong answer decrements attempts
	await cog.handle_verification_answer(interaction, "WRONG")
	assert cog._challenges[(GUILD_ID, 88)][1] == 1
	member.add_roles.assert_not_awaited()

	# Correct answer grants role and clears challenge
	await cog.handle_verification_answer(interaction, expected_code.lower())
	member.add_roles.assert_awaited_once_with(verified_role, reason="notice")
	assert (GUILD_ID, 88) not in cog._challenges


async def test_member_kicked_by_defense_gets_no_welcome_or_autoroles():
	bot = _make_bot()
	defense = Defense(bot)
	bot.get_cog = MagicMock(side_effect={"Defense": defense}.get)
	await bot.api.defense.set(GUILD_ID, ServerDefenseConfig(whitelist=WhitelistConfig(enabled=True, user_ids=[10])))
	bot.api.autorole.roles[GUILD_ID] = [1]
	bot.api.greetings.configs[("join", GUILD_ID)] = GreetingConfig(enabled=True, channel_id=7, message="Welcome!")

	welcome_channel = MagicMock(spec=discord.TextChannel)
	welcome_channel.send = AsyncMock()
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_role = MagicMock(return_value=_role(1, 1))
	guild.get_channel = MagicMock(return_value=welcome_channel)

	stranger = MagicMock(spec=discord.Member)
	stranger.id = 20
	stranger.bot = False
	stranger.pending = False
	stranger.guild = guild
	stranger.created_at = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(days=100)
	stranger.add_roles = AsyncMock()
	stranger.send = AsyncMock()
	stranger.kick = AsyncMock()

	await JoinLeave(bot).on_member_join(stranger)

	stranger.add_roles.assert_not_awaited()
	welcome_channel.send.assert_not_awaited()


async def test_verification_reconcile_posts_moves_and_deletes_panel():
	bot = _make_bot()
	bot.wait_until_ready = AsyncMock()
	bot.shard_count = 1
	bot.shard_ids = [0]
	bot.shards = {0: MagicMock()}
	cog = Defense(bot)

	ch1 = MagicMock(spec=discord.TextChannel)
	ch1.id = 101
	ch1.permissions_for = MagicMock(return_value=discord.Permissions(view_channel=True, send_messages=True))
	ch1.send = AsyncMock(return_value=MagicMock(id=5001))
	old_msg = MagicMock(delete=AsyncMock())
	ch1.get_partial_message = MagicMock(return_value=old_msg)

	ch2 = MagicMock(spec=discord.TextChannel)
	ch2.id = 202
	ch2.permissions_for = MagicMock(return_value=discord.Permissions(view_channel=True, send_messages=True))
	ch2.send = AsyncMock(return_value=MagicMock(id=5002))
	ch2_msg = MagicMock(delete=AsyncMock())
	ch2.get_partial_message = MagicMock(return_value=ch2_msg)

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.me = MagicMock(spec=discord.Member)
	guild.get_channel = MagicMock(side_effect={101: ch1, 202: ch2}.get)
	bot.get_guild = MagicMock(return_value=guild)

	# Dashboard enables verification with no posted message yet -> reconcile posts in ch1.
	await bot.api.defense.set(
		GUILD_ID,
		ServerDefenseConfig(verification=VerificationConfig(enabled=True, channel_id=101, role_id=77)),
	)
	assert await cog.reconcile_verification(GUILD_ID) is True
	ch1.send.assert_awaited_once()
	stored = await bot.api.defense.get(GUILD_ID)
	assert stored.verification.message_channel_id == 101
	assert stored.verification.message_id == 5001

	# Dashboard moves verification to ch2 -> deletes old message from ch1 and posts in ch2.
	await bot.api.defense.set(
		GUILD_ID,
		stored.model_copy(update={"verification": stored.verification.model_copy(update={"channel_id": 202})}),
	)
	cog.defense.forget(GUILD_ID)
	assert await cog.reconcile_verification(GUILD_ID) is True
	old_msg.delete.assert_awaited_once()
	ch2.send.assert_awaited_once()
	stored = await bot.api.defense.get(GUILD_ID)
	assert stored.verification.message_channel_id == 202
	assert stored.verification.message_id == 5002

	# Dashboard disables verification -> deletes panel from ch2 and clears message_id.
	await bot.api.defense.set(
		GUILD_ID,
		stored.model_copy(update={"verification": stored.verification.model_copy(update={"enabled": False})}),
	)
	cog.defense.forget(GUILD_ID)
	assert await cog.reconcile_verification(GUILD_ID) is True
	ch2_msg.delete.assert_awaited_once()
	stored = await bot.api.defense.get(GUILD_ID)
	assert stored.verification.message_id is None
	assert stored.verification.message_channel_id is None


async def test_a_verification_panel_deleted_by_hand_is_posted_again(monkeypatch):
	monkeypatch.setattr("cogs.defense.is_guild_on_shard", lambda bot, guild_id: True)
	bot = _make_bot()
	bot.wait_until_ready = AsyncMock()
	channel = MagicMock(spec=discord.TextChannel, id=101)
	channel.permissions_for.return_value = discord.Permissions(view_channel=True, send_messages=True)
	channel.send = AsyncMock(return_value=MagicMock(id=5002))
	bot.get_guild.return_value = MagicMock(spec=discord.Guild, id=GUILD_ID, me=MagicMock())
	bot.get_guild.return_value.get_channel.return_value = channel
	cog = Defense(bot)
	bot.get_cog.return_value = cog
	posted = VerificationConfig(enabled=True, channel_id=101, role_id=77, message_channel_id=101, message_id=5001)
	await cog.defense.set(GUILD_ID, ServerDefenseConfig(verification=posted))

	await cog.on_raw_message_delete(MagicMock(guild_id=GUILD_ID, message_id=5001))
	await asyncio.gather(*cog._background)

	channel.send.assert_awaited_once()
	assert (await bot.api.defense.get(GUILD_ID)).verification.message_id == 5002
