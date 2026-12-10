"""Tests for Phase 1 dashboard schemas, resource helpers, guild setup criteria, and /dashboard/guilds is_setup."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import timedelta

import httpx
import pytest
from api import (
	LOG_MODULES,
	AutoModActionsPatch,
	AutoModBypassesPatch,
	AutoModConfigPatch,
	CasePatch,
	DashboardAlertCreate,
	DashboardGreetingUpdate,
	ErrorCode,
	InviteRuleUpdate,
	LinesRuleUpdate,
	LinkRuleUpdate,
	LogConfigUpdate,
	LogEventChannelUpdate,
	LogModulesUpdate,
	MentionRuleUpdate,
	PhraseRuleUpdate,
	ShopItemCreate,
	SpamRuleUpdate,
)
from app.dashboard.access import ADMINISTRATOR as ACCESS_ADMIN
from app.dashboard.access import MANAGE_GUILD as ACCESS_MANAGE_GUILD
from app.dashboard.discord import DiscordClient
from app.dashboard.resources import (
	guild_setup_status,
	list_guild_channels,
	list_guild_emojis,
	list_guild_roles,
	require_guild_channel,
	require_guild_roles,
)
from app.dashboard.setup import (
	ADMINISTRATOR,
	BAN_MEMBERS,
	DEAFEN_MEMBERS,
	EVERYONE_FORBIDDEN_MOD_PERMS,
	KICK_MEMBERS,
	MANAGE_CHANNELS,
	MANAGE_EVENTS,
	MANAGE_GUILD,
	MANAGE_GUILD_EXPRESSIONS,
	MANAGE_MESSAGES,
	MANAGE_NICKNAMES,
	MANAGE_ROLES,
	MANAGE_THREADS,
	MANAGE_WEBHOOKS,
	MENTION_EVERYONE,
	MODERATE_MEMBERS,
	MOVE_MEMBERS,
	MUTE_MEMBERS,
	PIN_MESSAGES,
	READ_MESSAGE_HISTORY,
	USE_EXTERNAL_APPS,
	evaluate_guild_setup,
)
from app.defense.store import DefenseStore
from app.errors import ApiError
from pydantic import ValidationError
from tests.conftest import FakeDiscord

GUILD_ID = 100
ADMIN_ROLE_ID = 101
BOT_ADMIN_ROLE_ID = 102
VIEW_AUDIT_LOG = 1 << 7
CREATE_GUILD_EXPRESSIONS = 1 << 43
CREATE_EVENTS = 1 << 44
BYPASS_SLOWMODE = 1 << 52


def _roles(
	everyone_perms: int = READ_MESSAGE_HISTORY,
	*,
	admin_roles: int = 1,
	managed_admin_roles: int = 0,
	include_everyone: bool = True,
) -> list[dict]:
	roles: list[dict] = []
	if include_everyone:
		roles.append(
			{
				"id": str(GUILD_ID),
				"name": "@everyone",
				"color": 0,
				"position": 0,
				"permissions": str(everyone_perms),
				"managed": False,
				"mentionable": False,
			}
		)
	for i in range(admin_roles):
		roles.append(
			{
				"id": str(ADMIN_ROLE_ID + i),
				"name": f"Admin {i}",
				"color": 0,
				"position": 5 + i,
				"permissions": str(ADMINISTRATOR),
				"managed": False,
				"mentionable": False,
			}
		)
	for i in range(managed_admin_roles):
		roles.append(
			{
				"id": str(BOT_ADMIN_ROLE_ID + 10 + i),
				"name": f"Bot {i}",
				"color": 0,
				"position": 10 + i,
				"permissions": str(ADMINISTRATOR),
				"managed": True,
				"mentionable": False,
			}
		)
	return roles


def test_evaluate_guild_setup_passes_when_all_six_criteria_pass():
	status = evaluate_guild_setup(GUILD_ID, 1, _roles(), verification_ready=True)

	assert status.is_setup is True
	assert status.everyone_no_mod_perms is True
	assert status.mfa_required is True
	assert status.single_admin_role is True
	assert status.everyone_read_history is True
	assert status.verification_enabled is True
	assert status.everyone_no_external_apps is True


@pytest.mark.parametrize(
	"forbidden_bit",
	[
		KICK_MEMBERS,
		BAN_MEMBERS,
		ADMINISTRATOR,
		MANAGE_CHANNELS,
		MANAGE_GUILD,
		MANAGE_MESSAGES,
		MENTION_EVERYONE,
		MUTE_MEMBERS,
		DEAFEN_MEMBERS,
		MOVE_MEMBERS,
		MANAGE_NICKNAMES,
		MANAGE_ROLES,
		MANAGE_WEBHOOKS,
		MANAGE_GUILD_EXPRESSIONS,
		MANAGE_EVENTS,
		MANAGE_THREADS,
		MODERATE_MEMBERS,
		PIN_MESSAGES,
	],
)
def test_everyone_mod_perm_bits_each_fail_setup(forbidden_bit: int):
	roles = _roles(READ_MESSAGE_HISTORY | forbidden_bit)
	status = evaluate_guild_setup(GUILD_ID, 1, roles, verification_ready=True)

	assert status.everyone_no_mod_perms is False
	assert status.is_setup is False
	assert status.mfa_required is True
	assert status.everyone_read_history is True
	assert status.verification_enabled is True
	assert status.everyone_no_external_apps is True


@pytest.mark.parametrize(
	"allowed_bit",
	[VIEW_AUDIT_LOG, CREATE_GUILD_EXPRESSIONS, CREATE_EVENTS, BYPASS_SLOWMODE],
)
def test_non_mod_bits_do_not_fail_everyone_mod_check(allowed_bit: int):
	assert (EVERYONE_FORBIDDEN_MOD_PERMS & allowed_bit) == 0
	status = evaluate_guild_setup(GUILD_ID, 1, _roles(READ_MESSAGE_HISTORY | allowed_bit), verification_ready=True)

	assert status.everyone_no_mod_perms is True
	assert status.is_setup is True


def test_mfa_level_must_be_one():
	for bad_mfa in (None, 0, 2):
		status = evaluate_guild_setup(GUILD_ID, bad_mfa, _roles(), verification_ready=True)
		assert status.mfa_required is False
		assert status.is_setup is False
		assert status.everyone_no_mod_perms is True
		assert status.single_admin_role is True
		assert status.everyone_read_history is True
		assert status.verification_enabled is True
		assert status.everyone_no_external_apps is True


def test_single_admin_role_counts_only_unmanaged_admin_roles():
	no_admin = evaluate_guild_setup(GUILD_ID, 1, _roles(admin_roles=0), verification_ready=True)
	assert no_admin.single_admin_role is False
	assert no_admin.is_setup is False

	two_admins = evaluate_guild_setup(GUILD_ID, 1, _roles(admin_roles=2), verification_ready=True)
	assert two_admins.single_admin_role is False
	assert two_admins.is_setup is False

	one_plus_managed = evaluate_guild_setup(
		GUILD_ID, 1, _roles(admin_roles=1, managed_admin_roles=2), verification_ready=True
	)
	assert one_plus_managed.single_admin_role is True
	assert one_plus_managed.is_setup is True


def test_everyone_read_history_must_be_set():
	status = evaluate_guild_setup(GUILD_ID, 1, _roles(everyone_perms=0), verification_ready=True)

	assert status.everyone_read_history is False
	assert status.is_setup is False
	assert status.everyone_no_mod_perms is True
	assert status.mfa_required is True
	assert status.single_admin_role is True
	assert status.verification_enabled is True
	assert status.everyone_no_external_apps is True


def test_everyone_external_apps_must_be_unset():
	status = evaluate_guild_setup(
		GUILD_ID, 1, _roles(everyone_perms=READ_MESSAGE_HISTORY | USE_EXTERNAL_APPS), verification_ready=True
	)

	assert status.everyone_no_external_apps is False
	assert status.is_setup is False
	assert status.everyone_no_mod_perms is True
	assert status.mfa_required is True
	assert status.single_admin_role is True
	assert status.everyone_read_history is True
	assert status.verification_enabled is True


def test_verification_ready_must_be_true():
	status = evaluate_guild_setup(GUILD_ID, 1, _roles(), verification_ready=False)

	assert status.verification_enabled is False
	assert status.is_setup is False
	assert status.everyone_no_mod_perms is True
	assert status.mfa_required is True
	assert status.single_admin_role is True
	assert status.everyone_read_history is True
	assert status.everyone_no_external_apps is True


def test_missing_roles_fails_role_dependent_criteria():
	for roles in (None, _roles(include_everyone=False)):
		status = evaluate_guild_setup(GUILD_ID, 1, roles, verification_ready=True)
		assert status.everyone_no_mod_perms is False
		assert status.everyone_read_history is False
		assert status.everyone_no_external_apps is False
		assert status.is_setup is False


def test_wire_schema_validators():
	ok_log = LogConfigUpdate(webhook_url="https://discord.com/api/webhooks/123456/abc_DEF-1.2")
	assert ok_log.webhook_url == "https://discord.com/api/webhooks/123456/abc_DEF-1.2"
	assert LogConfigUpdate(webhook_url=None).webhook_url is None
	for bad_url in (
		"",
		"http://discord.com/api/webhooks/123/abc",
		"https://example.com/api/webhooks/123/abc",
		"https://discord.com/api/webhooks/notdigits/abc",
		"https://discord.com/api/webhooks/123/abc\n",
	):
		with pytest.raises(ValidationError):
			LogConfigUpdate(webhook_url=bad_url)

	assert LogModulesUpdate(enable=["*"], disable=["on_message_delete"]).enable == ["*"]
	assert "on_message_delete" in LOG_MODULES
	with pytest.raises(ValidationError):
		LogModulesUpdate(enable=["not_a_real_event"])
	with pytest.raises(ValidationError):
		LogModulesUpdate(disable=["not_a_real_event"])

	assert LogEventChannelUpdate(channel_id="123").channel_id == 123
	assert AutoModConfigPatch(enabled=True).enabled is True
	assert PhraseRuleUpdate(enabled=True, phrases=["bad"]).phrases == ["bad"]
	assert LinkRuleUpdate(allowlist=["example.com"]).allowlist == ["example.com"]
	assert InviteRuleUpdate(allowlist=["discord.gg/ok"]).allowlist == ["discord.gg/ok"]
	assert SpamRuleUpdate(max_messages=5, window_seconds=6.0).max_messages == 5
	assert MentionRuleUpdate(limit=5).limit == 5
	assert LinesRuleUpdate(limit=15).limit == 15
	with pytest.raises(ValidationError):
		PhraseRuleUpdate.model_validate({"unknown": 1})
	with pytest.raises(ValidationError):
		SpamRuleUpdate(max_messages=1)
	with pytest.raises(ValidationError):
		SpamRuleUpdate(window_seconds=0)

	assert AutoModBypassesPatch(scope="global", channels=["10"]).channels == [10]
	assert AutoModActionsPatch(scope="default", case="mute", mute_duration="5m").case == "mute"
	assert (
		DashboardAlertCreate(platform="youtube", channel_account="@fm01", target_channel_id="50").platform == "youtube"
	)
	with pytest.raises(ValidationError):
		DashboardAlertCreate.model_validate(
			{"platform": "instagram", "channel_account": "@fm01", "target_channel_id": "50"}
		)
	assert ShopItemCreate(name="VIP", description="VIP role", price=100, role_id="20").price == 100
	assert CasePatch(reason="edited", message=None).reason == "edited"
	assert DashboardGreetingUpdate(enabled=True, channel_id="30", message="hi").channel_id == 30


@asynccontextmanager
async def _discord_client(fake: FakeDiscord):
	async with httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)) as http:
		yield DiscordClient(http, "https://discord.com/api/v10", "cid", "csec", "bot-token")


@pytest.mark.db
async def test_resource_helpers_cache_fallback_and_validation(api):
	fake = api.discord
	fake.bot_guilds = {GUILD_ID}
	fake.guild_mfa_levels = {GUILD_ID: 1}
	fake.roles = {GUILD_ID: _roles()}
	fake.channels = {
		10: {"id": "10", "guild_id": str(GUILD_ID), "name": "general", "type": 0, "position": 1, "parent_id": "20"},
		20: {"id": "20", "guild_id": str(GUILD_ID), "name": "Info", "type": 4, "position": 0, "parent_id": None},
		30: {"id": "30", "guild_id": str(GUILD_ID), "name": "stage", "type": 13, "position": 2, "parent_id": None},
		40: {"id": "40", "guild_id": str(GUILD_ID), "name": "thread", "type": 11, "position": 3, "parent_id": "10"},
	}
	fake.emojis = {GUILD_ID: {5001}}
	async with _discord_client(fake) as client:
		# Validation helpers
		ch = await require_guild_channel(client, GUILD_ID, 10, allowed_types=(0,))
		assert ch["name"] == "general"
		with pytest.raises(ApiError) as exc_info:
			await require_guild_channel(client, GUILD_ID, 20, allowed_types=(0,))
		assert exc_info.value.code is ErrorCode.INVALID_CHANNEL
		with pytest.raises(ApiError) as exc_info:
			await require_guild_channel(client, GUILD_ID, 999)
		assert exc_info.value.code is ErrorCode.INVALID_CHANNEL

		await require_guild_roles(client, GUILD_ID, [])
		assert fake.calls.count(f"GET /guilds/{GUILD_ID}") == 0
		await require_guild_roles(client, GUILD_ID, [ADMIN_ROLE_ID])
		with pytest.raises(ApiError) as exc_info:
			await require_guild_roles(client, GUILD_ID, [999999])
		assert exc_info.value.code is ErrorCode.INVALID_ROLE
		with pytest.raises(ApiError) as exc_info:
			await require_guild_roles(client, 777, [ADMIN_ROLE_ID])
		assert exc_info.value.code is ErrorCode.NOT_FOUND

		# Channels: Discord REST fallback maps integer types
		channels = await list_guild_channels(api.redis, client, GUILD_ID)
		assert [(c.id, c.type, c.parent_id) for c in channels] == [
			(10, "text", 20),
			(20, "category", None),
			(30, "stage_voice", None),
			(40, "11", 10),
		]

		# Channels: Redis StateSync takes precedence without calling Discord
		calls_before = len(fake.calls)
		await api.redis.set(
			f"fm01:guild:{GUILD_ID}:channels",
			json.dumps([{"id": 11, "name": "redis-ch", "type": "voice", "position": 4, "parent_id": None}]),
		)
		cached_channels = await list_guild_channels(api.redis, client, GUILD_ID)
		assert [(c.id, c.name, c.type) for c in cached_channels] == [(11, "redis-ch", "voice")]
		assert len(fake.calls) == calls_before

		# Roles: Discord REST fallback stringifies permissions, Redis takes precedence
		roles_rest = await list_guild_roles(api.redis, client, GUILD_ID)
		assert roles_rest[0].permissions == str(READ_MESSAGE_HISTORY)
		await api.redis.set(
			f"fm01:guild:{GUILD_ID}:roles",
			json.dumps(
				[
					{
						"id": GUILD_ID,
						"name": "@everyone",
						"color": 0,
						"position": 0,
						"permissions": 65536,
						"managed": False,
					}
				]
			),
		)
		calls_before = len(fake.calls)
		roles_redis = await list_guild_roles(api.redis, client, GUILD_ID)
		assert len(roles_redis) == 1
		assert roles_redis[0].permissions == "65536"
		assert len(fake.calls) == calls_before

		# Emojis: fetched from Discord once, then cached in Redis
		emojis_first = await list_guild_emojis(api.redis, client, GUILD_ID, timedelta(minutes=5))
		assert [(e.id, e.name, e.animated, e.available) for e in emojis_first] == [(5001, "emoji_5001", False, True)]
		assert fake.calls.count(f"GET /guilds/{GUILD_ID}/emojis") == 1
		emojis_second = await list_guild_emojis(api.redis, client, GUILD_ID, timedelta(minutes=5))
		assert emojis_second == emojis_first
		assert fake.calls.count(f"GET /guilds/{GUILD_ID}/emojis") == 1

		# Bot not in guild raises NOT_FOUND on REST fallbacks
		for call in (
			list_guild_channels(api.redis, client, 777),
			list_guild_roles(api.redis, client, 777),
			list_guild_emojis(api.redis, client, 777, timedelta(minutes=5)),
		):
			with pytest.raises(ApiError) as exc_info:
				await call
			assert exc_info.value.code is ErrorCode.NOT_FOUND


@pytest.mark.db
async def test_guild_setup_status_uses_statesync_and_falls_back_to_discord(api):
	fake = api.discord
	fake.bot_guilds = {GUILD_ID}
	fake.guild_mfa_levels = {GUILD_ID: 1}
	fake.roles = {GUILD_ID: _roles()}
	state = api.client._transport.app.state.fm01  # type: ignore[attr-defined]
	defense: DefenseStore = state.defense

	assert await defense.verified_guild_ids([]) == set()

	async with _discord_client(fake) as client:
		# Verification missing role fails even when enabled=True
		await api.db.execute(
			"INSERT INTO server_defense (guild_id, verification_enabled, verification_channel_id, verification_role_id) "
			"VALUES ($1, true, $2, NULL)",
			GUILD_ID,
			500,
		)
		status_missing_role = await guild_setup_status(api.redis, client, defense, GUILD_ID)
		assert status_missing_role.verification_enabled is False
		assert status_missing_role.is_setup is False
		assert fake.calls.count(f"GET /guilds/{GUILD_ID}") == 1

		# Verification missing channel fails even when enabled=True
		await api.db.execute(
			"UPDATE server_defense SET verification_channel_id = NULL, verification_role_id = $2 WHERE guild_id = $1",
			GUILD_ID,
			600,
		)
		status_missing_channel = await guild_setup_status(api.redis, client, defense, GUILD_ID)
		assert status_missing_channel.verification_enabled is False
		assert status_missing_channel.is_setup is False

		# Verification disabled fails even when both channel and role are configured
		await api.db.execute(
			"UPDATE server_defense SET verification_enabled = false, verification_channel_id = $2 WHERE guild_id = $1",
			GUILD_ID,
			500,
		)
		assert await defense.verified_guild_ids([GUILD_ID]) == set()

		# Verification complete + partial StateSync (missing mfa_level) still falls back to Discord
		await api.db.execute(
			"UPDATE server_defense SET verification_enabled = true WHERE guild_id = $1",
			GUILD_ID,
		)
		await api.redis.set(f"fm01:guild:{GUILD_ID}", json.dumps({"id": GUILD_ID}))
		await api.redis.set(f"fm01:guild:{GUILD_ID}:roles", json.dumps(_roles()))
		calls_before = len(fake.calls)
		status_partial_redis = await guild_setup_status(api.redis, client, defense, GUILD_ID)
		assert status_partial_redis.is_setup is True
		assert len(fake.calls) == calls_before + 1

		# Verification complete + full StateSync in Redis -> zero Discord calls
		await api.redis.set(f"fm01:guild:{GUILD_ID}", json.dumps({"id": GUILD_ID, "mfa_level": 1}))
		calls_before = len(fake.calls)
		status_ready = await guild_setup_status(api.redis, client, defense, GUILD_ID)
		assert status_ready.is_setup is True
		assert len(fake.calls) == calls_before


@pytest.mark.db
async def test_dashboard_guilds_computes_is_setup_from_redis_and_postgres_without_discord_calls(api):
	setup_guild = 1001  # odd ID to verify old % 2 == 0 shortcut is gone
	incomplete_guild = 1002  # even ID, missing verification
	no_bot_guild = 1004  # even ID, bot not in guild

	fake = api.discord
	fake.codes["code"] = "access"
	fake.users["access"] = {"id": "42", "username": "alice", "global_name": None, "avatar": None}
	fake.guilds["access"] = [
		{"id": str(setup_guild), "name": "Setup Guild", "icon": None, "owner": True, "permissions": "0"},
		{
			"id": str(incomplete_guild),
			"name": "Incomplete",
			"icon": None,
			"owner": False,
			"permissions": str(ACCESS_MANAGE_GUILD | ACCESS_ADMIN),
		},
		{"id": str(no_bot_guild), "name": "No Bot", "icon": None, "owner": True, "permissions": "0"},
	]
	await api.redis.sadd("fm01:bot:guilds", str(setup_guild), str(incomplete_guild))

	# Setup guild: StateSync with mfa_level=1, valid roles, and complete verification in Postgres
	await api.redis.set(f"fm01:guild:{setup_guild}", json.dumps({"id": setup_guild, "mfa_level": 1}))
	await api.redis.set(
		f"fm01:guild:{setup_guild}:roles",
		json.dumps(
			[
				{"id": setup_guild, "name": "@everyone", "permissions": READ_MESSAGE_HISTORY, "managed": False},
				{"id": 1101, "name": "Admin", "permissions": ADMINISTRATOR, "managed": False},
			]
		),
	)
	await api.db.execute(
		"INSERT INTO server_defense (guild_id, verification_enabled, verification_channel_id, verification_role_id) "
		"VALUES ($1, true, 501, 601)",
		setup_guild,
	)

	# Incomplete guild: StateSync passes 5 criteria, but verification_channel_id is NULL
	await api.redis.set(f"fm01:guild:{incomplete_guild}", json.dumps({"id": incomplete_guild, "mfa_level": 1}))
	await api.redis.set(
		f"fm01:guild:{incomplete_guild}:roles",
		json.dumps(
			[
				{"id": incomplete_guild, "name": "@everyone", "permissions": READ_MESSAGE_HISTORY, "managed": False},
				{"id": 1201, "name": "Admin", "permissions": ADMINISTRATOR, "managed": False},
			]
		),
	)
	await api.db.execute(
		"INSERT INTO server_defense (guild_id, verification_enabled, verification_channel_id, verification_role_id) "
		"VALUES ($1, true, NULL, 602)",
		incomplete_guild,
	)

	auth_resp = await api.client.post(
		"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dashboard.example/callback"}
	)
	assert auth_resp.status_code == 200
	headers = {"Authorization": f"Bearer {auth_resp.json()['token']}"}
	fake.calls.clear()

	guilds_resp = await api.client.get("/dashboard/guilds", headers=headers)
	assert guilds_resp.status_code == 200
	by_id = {g["id"]: g for g in guilds_resp.json()}

	assert by_id[str(setup_guild)]["is_in_server"] is True
	assert by_id[str(setup_guild)]["is_setup"] is True
	assert by_id[str(incomplete_guild)]["is_in_server"] is True
	assert by_id[str(incomplete_guild)]["is_setup"] is False
	assert by_id[str(no_bot_guild)]["is_in_server"] is False
	assert by_id[str(no_bot_guild)]["is_setup"] is False

	# Only /users/@me/guilds was called; zero GET /guilds/{id} calls
	assert fake.calls == ["GET /users/@me/guilds"]
