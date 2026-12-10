"""Dashboard API tests for leveling, alerts, shop, and moderation."""

from __future__ import annotations

import datetime

import pytest
from app.dashboard.access import MANAGE_GUILD, MANAGE_ROLES

pytestmark = pytest.mark.db

GUILD, OTHER_GUILD, NO_BOT_GUILD = 200, 300, 400
CHANNEL, OTHER_CHANNEL = 2001, 3001
USER, BOT, OWNER = 1, 999, 42
RED, BLUE, USER_TOP, BOT_TOP, ABOVE_BOT, MANAGED = 501, 502, 503, 505, 506, 507
NOW = datetime.datetime(2026, 6, 1, 12, 0, tzinfo=datetime.UTC)


def _role(role_id: int, position: int, *, managed: bool = False) -> dict:
	return {"id": str(role_id), "name": f"role-{role_id}", "position": position, "managed": managed}


@pytest.fixture
def discord(api):
	fake = api.discord
	fake.codes["code"] = "access"
	fake.users["access"] = {"id": str(USER), "username": "alice", "global_name": None, "avatar": None}
	fake.guilds["access"] = [
		{
			"id": str(GUILD),
			"name": "Managed",
			"icon": None,
			"owner": False,
			"permissions": str(MANAGE_GUILD | MANAGE_ROLES),
		},
		{
			"id": str(OTHER_GUILD),
			"name": "Other",
			"icon": None,
			"owner": False,
			"permissions": str(MANAGE_GUILD | MANAGE_ROLES),
		},
		{
			"id": str(NO_BOT_GUILD),
			"name": "NoBot",
			"icon": None,
			"owner": False,
			"permissions": str(MANAGE_GUILD | MANAGE_ROLES),
		},
	]
	fake.bot_guilds = {GUILD, OTHER_GUILD}
	fake.bot_id = BOT
	fake.owners = {GUILD: OWNER}
	fake.channels = {
		CHANNEL: {"id": str(CHANNEL), "guild_id": str(GUILD), "type": 0},
		OTHER_CHANNEL: {"id": str(OTHER_CHANNEL), "guild_id": str(OTHER_GUILD), "type": 0},
	}
	fake.roles = {
		GUILD: [
			_role(GUILD, 0),
			_role(RED, 1),
			_role(BLUE, 2),
			_role(USER_TOP, 3),
			_role(BOT_TOP, 5),
			_role(ABOVE_BOT, 6),
			_role(MANAGED, 1, managed=True),
		]
	}
	fake.members = {(GUILD, USER): [USER_TOP], (GUILD, BOT): [BOT_TOP], (GUILD, OWNER): []}
	return fake


async def _sign_in(api) -> dict[str, str]:
	response = await api.client.post(
		"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dashboard.example/callback"}
	)
	assert response.status_code == 200, response.text
	return {"Authorization": f"Bearer {response.json()['token']}"}


async def _create_case(api, case_id: int, guild_id: int = GUILD, **fields) -> dict:
	payload = {
		"case_id": str(case_id),
		"type": 1,
		"user_id": "10",
		"moderator_id": "20",
		"reason": "spam",
		"expires": None,
		"message": None,
		"active": True,
		"created": NOW.isoformat(),
		**fields,
	}
	response = await api.client.post(f"/internal/guilds/{guild_id}/cases", json=payload, headers=api.internal)
	assert response.status_code == 201, response.text
	return response.json()


# Auth guards


async def test_dashboard_endpoints_require_session_and_guild_access(api, discord):
	unauth = await api.client.get(f"/dashboard/guilds/{GUILD}/settings/levels/config")
	assert unauth.status_code == 401

	headers = await _sign_in(api)
	no_bot = await api.client.get(f"/dashboard/guilds/{NO_BOT_GUILD}/cases", headers=headers)
	assert no_bot.status_code == 404

	discord.guilds["access"][0]["permissions"] = "0"
	await api.redis.flushdb()
	forbidden = await api.client.get(f"/dashboard/guilds/{GUILD}/settings/shop/items", headers=headers)
	assert forbidden.status_code == 403


# Leveling


async def test_level_config_roundtrip_channel_validation_and_rollback(api, discord, events):
	headers = await _sign_in(api)
	url = f"/dashboard/guilds/{GUILD}/settings/levels/config"

	defaults = await api.client.get(url, headers=headers)
	assert defaults.status_code == 200
	assert defaults.json()["min_xp"] == 15
	assert defaults.json()["max_xp"] == 25

	# Exceeding default max_xp on an unconfigured guild rolls back the insert.
	too_high = await api.client.patch(url, json={"min_xp": 30}, headers=headers)
	assert too_high.status_code == 422
	assert too_high.json()["code"] == "invalid_request"
	assert await api.db.fetchval("SELECT count(*) FROM level_config WHERE guild_id = $1", GUILD) == 0
	assert await events.drain() == []

	# Unknown or cross-guild channel is rejected before writing.
	bad_channel = await api.client.patch(url, json={"message_channel_id": str(OTHER_CHANNEL)}, headers=headers)
	assert bad_channel.status_code == 422
	assert bad_channel.json()["code"] == "invalid_channel"
	assert await events.drain() == []

	updated = await api.client.patch(
		url,
		json={
			"min_xp": 20,
			"max_xp": 20,
			"message_mode": "channel",
			"message_channel_id": str(CHANNEL),
			"levelup_message": "Level {level}!",
		},
		headers=headers,
	)
	assert updated.status_code == 200, updated.text
	assert updated.json()["min_xp"] == 20
	assert updated.json()["max_xp"] == 20
	assert updated.json()["message_channel_id"] == str(CHANNEL)
	assert await events.drain() == [
		{"type": "INVALIDATE_SETTING", "key": "level.config", "guild_id": str(GUILD), "origin": None}
	]

	# Lowering max_xp below existing min_xp rolls back and preserves the prior row.
	crossed = await api.client.patch(url, json={"max_xp": 10}, headers=headers)
	assert crossed.status_code == 422
	assert crossed.json()["code"] == "invalid_request"
	assert (await api.client.get(url, headers=headers)).json()["max_xp"] == 20
	assert await events.drain() == []

	# Clearing message_channel_id with null does not invoke channel validation.
	cleared = await api.client.patch(url, json={"message_channel_id": None}, headers=headers)
	assert cleared.status_code == 200
	assert cleared.json()["message_channel_id"] is None

	# Internal API shares the same min_xp <= max_xp guard and transaction rollback.
	internal_crossed = await api.client.patch(
		f"/internal/guilds/{GUILD}/settings/leveling", json={"min_xp": 25}, headers=api.internal
	)
	assert internal_crossed.status_code == 422
	assert internal_crossed.json()["code"] == "invalid_request"
	assert (await api.client.get(url, headers=headers)).json()["min_xp"] == 20


async def test_level_rewards_enforce_manage_roles_and_hierarchy(api, discord, events):
	headers = await _sign_in(api)
	url = f"/dashboard/guilds/{GUILD}/settings/levels/rewards"

	for bad_role in (GUILD, MANAGED, USER_TOP, BOT_TOP, ABOVE_BOT, 12345):
		resp = await api.client.post(url, json={"level": 5, "role_id": str(bad_role)}, headers=headers)
		assert resp.status_code == 422
		assert resp.json()["code"] == "invalid_role"

	assert (await api.client.post(url, json={"level": 5, "role_id": str(RED)}, headers=headers)).status_code == 204
	assert (await api.client.post(url, json={"level": 5, "role_id": str(BLUE)}, headers=headers)).status_code == 204
	assert (await api.client.post(url, json={"level": 2, "role_id": str(RED)}, headers=headers)).status_code == 204

	listed = await api.client.get(url, headers=headers)
	assert listed.status_code == 200
	assert listed.json() == [
		{"level": 2, "role_id": str(RED)},
		{"level": 5, "role_id": str(RED)},
		{"level": 5, "role_id": str(BLUE)},
	]

	assert (await api.client.delete(f"{url}/5", params={"role_id": str(RED)}, headers=headers)).status_code == 204
	assert (await api.client.get(url, headers=headers)).json() == [
		{"level": 2, "role_id": str(RED)},
		{"level": 5, "role_id": str(BLUE)},
	]

	assert (await api.client.delete(f"{url}/5", headers=headers)).status_code == 204
	assert (await api.client.get(url, headers=headers)).json() == [{"level": 2, "role_id": str(RED)}]
	evts = await events.drain()
	assert len(evts) == 5
	assert all(
		e == {"type": "INVALIDATE_SETTING", "key": "level.rewards", "guild_id": str(GUILD), "origin": None}
		for e in evts
	)

	# Without MANAGE_ROLES, reading still works while writes are forbidden.
	discord.guilds["access"][0]["permissions"] = str(MANAGE_GUILD)
	await api.redis.flushdb()
	assert (await api.client.get(url, headers=headers)).status_code == 200
	assert (await api.client.post(url, json={"level": 1, "role_id": str(RED)}, headers=headers)).status_code == 403
	assert (await api.client.delete(f"{url}/2", headers=headers)).status_code == 403

	# Guild owner can add roles above USER_TOP (still below BOT_TOP).
	discord.users["access"]["id"] = str(OWNER)
	discord.guilds["access"][0]["owner"] = True
	owner_headers = await _sign_in(api)
	assert (
		await api.client.post(url, json={"level": 10, "role_id": str(USER_TOP)}, headers=owner_headers)
	).status_code == 204
	assert (
		await api.client.post(url, json={"level": 11, "role_id": str(BOT_TOP)}, headers=owner_headers)
	).status_code == 422


async def test_level_overrides_and_leaderboard(api, discord, events):
	headers = await _sign_in(api)
	overrides_url = f"/dashboard/guilds/{GUILD}/settings/levels/overrides"

	assert (await api.client.get(overrides_url, headers=headers)).json() == {"channels": [], "roles": []}

	bad_ch = await api.client.patch(f"{overrides_url}/channel/{OTHER_CHANNEL}", json={"ignored": True}, headers=headers)
	assert bad_ch.status_code == 422
	assert bad_ch.json()["code"] == "invalid_channel"

	bad_role = await api.client.patch(f"{overrides_url}/role/99999", json={"multiplier": 2.0}, headers=headers)
	assert bad_role.status_code == 422
	assert bad_role.json()["code"] == "invalid_role"

	ch_resp = await api.client.patch(f"{overrides_url}/channel/{CHANNEL}", json={"ignored": True}, headers=headers)
	# Role overrides only require guild membership, not role hierarchy.
	role_resp = await api.client.patch(f"{overrides_url}/role/{ABOVE_BOT}", json={"multiplier": 1.5}, headers=headers)
	assert ch_resp.status_code == 200
	assert ch_resp.json() == {"id": str(CHANNEL), "multiplier": 1.0, "ignored": True}
	assert role_resp.status_code == 200
	assert role_resp.json() == {"id": str(ABOVE_BOT), "multiplier": 1.5, "ignored": False}
	assert (await api.client.get(overrides_url, headers=headers)).json() == {
		"channels": [{"id": str(CHANNEL), "multiplier": 1.0, "ignored": True}],
		"roles": [{"id": str(ABOVE_BOT), "multiplier": 1.5, "ignored": False}],
	}
	assert await events.drain() == [
		{"type": "INVALIDATE_SETTING", "key": "level.overrides", "guild_id": str(GUILD), "origin": None},
		{"type": "INVALIDATE_SETTING", "key": "level.overrides", "guild_id": str(GUILD), "origin": None},
	]

	# Seed XP via internal API (including another guild) and read paginated dashboard leaderboard.
	for user_id, amount in ((1, 50), (2, 300), (3, 150)):
		await api.client.post(
			f"/internal/guilds/{GUILD}/levels/{user_id}/xp", json={"amount": amount}, headers=api.internal
		)
	await api.client.post(f"/internal/guilds/{OTHER_GUILD}/levels/9/xp", json={"amount": 900}, headers=api.internal)

	lb = await api.client.get(
		f"/dashboard/guilds/{GUILD}/levels/leaderboard", params={"offset": 1, "limit": 1}, headers=headers
	)
	assert lb.status_code == 200
	assert lb.json() == {"total": 3, "entries": [{"user_id": "3", "xp": 150, "level": 1, "rank": 2}]}


# Alerts


async def test_alerts_crud_validation_and_isolation(api, discord):
	headers = await _sign_in(api)
	url = f"/dashboard/guilds/{GUILD}/settings/alerts/items"
	other_url = f"/dashboard/guilds/{OTHER_GUILD}/settings/alerts/items"

	assert (await api.client.get(url, headers=headers)).json() == []

	bad_channel = await api.client.post(
		url,
		json={"platform": "youtube", "channel_account": "@fm01", "target_channel_id": str(OTHER_CHANNEL)},
		headers=headers,
	)
	assert bad_channel.status_code == 422
	assert bad_channel.json()["code"] == "invalid_channel"

	bad_platform = await api.client.post(
		url,
		json={"platform": "instagram", "channel_account": "@fm01", "target_channel_id": str(CHANNEL)},
		headers=headers,
	)
	assert bad_platform.status_code == 422
	assert bad_platform.json()["code"] == "invalid_request"

	created = await api.client.post(
		url,
		json={"platform": "twitch", "channel_account": "streamer", "target_channel_id": str(CHANNEL)},
		headers=headers,
	)
	assert created.status_code == 201, created.text
	alert = created.json()
	assert alert["platform"] == "twitch"
	assert alert["enabled"] is True
	assert alert["target_channel_id"] == str(CHANNEL)

	assert (await api.client.get(url, headers=headers)).json() == [alert]

	toggled = await api.client.patch(f"{url}/{alert['id']}", json={"enabled": False}, headers=headers)
	assert toggled.status_code == 200
	assert toggled.json()["enabled"] is False

	# Another guild cannot toggle or delete this guild's alert.
	assert (
		await api.client.patch(f"{other_url}/{alert['id']}", json={"enabled": True}, headers=headers)
	).status_code == 404
	assert (await api.client.delete(f"{other_url}/{alert['id']}", headers=headers)).status_code == 404

	assert (await api.client.delete(f"{url}/{alert['id']}", headers=headers)).status_code == 204
	assert (await api.client.patch(f"{url}/{alert['id']}", json={"enabled": True}, headers=headers)).status_code == 404
	assert (await api.client.delete(f"{url}/{alert['id']}", headers=headers)).status_code == 404
	assert (await api.client.get(url, headers=headers)).json() == []

	# Enforces the per-guild alert limit.
	for i in range(5):
		r = await api.client.post(
			url,
			json={"platform": "youtube", "channel_account": f"ch-{i}", "target_channel_id": str(CHANNEL)},
			headers=headers,
		)
		assert r.status_code == 201
	sixth = await api.client.post(
		url,
		json={"platform": "youtube", "channel_account": "ch-5", "target_channel_id": str(CHANNEL)},
		headers=headers,
	)
	assert sixth.status_code == 409
	assert sixth.json()["code"] == "alert_limit"


# Shop


async def test_shop_crud_enforces_manage_roles_hierarchy_and_creator(api, discord):
	headers = await _sign_in(api)
	url = f"/dashboard/guilds/{GUILD}/settings/shop/items"

	assert (await api.client.get(url, headers=headers)).json() == []

	for bad_role in (GUILD, MANAGED, USER_TOP, ABOVE_BOT, 12345):
		resp = await api.client.post(
			url,
			json={"name": "Role", "description": "desc", "price": 50, "role_id": str(bad_role)},
			headers=headers,
		)
		assert resp.status_code == 422
		assert resp.json()["code"] == "invalid_role"

	created = await api.client.post(
		url,
		json={"name": "VIP", "description": "Get VIP", "price": 250, "role_id": str(RED)},
		headers=headers,
	)
	assert created.status_code == 201, created.text
	assert created.json() == {
		"name": "VIP",
		"description": "Get VIP",
		"price": 250,
		"role_id": str(RED),
		"creator_id": str(USER),
	}

	duplicate = await api.client.post(
		url,
		json={"name": "vip", "description": "Other", "price": 100, "role_id": str(BLUE)},
		headers=headers,
	)
	assert duplicate.status_code == 409
	assert duplicate.json()["code"] == "shop_item_taken"

	assert (await api.client.get(url, headers=headers)).json() == [created.json()]
	assert (await api.client.delete(f"{url}/vip", headers=headers)).status_code == 204
	assert (await api.client.delete(f"{url}/vip", headers=headers)).status_code == 404

	# Spaces in item names work via path parameter.
	await api.client.post(
		url,
		json={"name": "VIP Pass", "description": "Pass", "price": 100, "role_id": str(BLUE)},
		headers=headers,
	)
	assert (await api.client.delete(f"{url}/VIP%20Pass", headers=headers)).status_code == 204

	# Without MANAGE_ROLES, reading still succeeds while adding or removing is forbidden.
	discord.guilds["access"][0]["permissions"] = str(MANAGE_GUILD)
	await api.redis.flushdb()
	assert (await api.client.get(url, headers=headers)).status_code == 200
	assert (
		await api.client.post(
			url, json={"name": "VIP", "description": "Get VIP", "price": 250, "role_id": str(RED)}, headers=headers
		)
	).status_code == 403
	assert (await api.client.delete(f"{url}/VIP", headers=headers)).status_code == 403


# Moderation


async def test_moderation_retention_cases_and_temp_roles(api, discord, events):
	headers = await _sign_in(api)
	retention_url = f"/dashboard/guilds/{GUILD}/settings/case-retention/config"

	assert (await api.client.get(retention_url, headers=headers)).json() == {"retention": "keep"}
	saved_ret = await api.client.put(retention_url, json={"retention": "delete"}, headers=headers)
	assert saved_ret.status_code == 200
	assert saved_ret.json() == {"retention": "delete"}
	assert (await api.client.get(retention_url, headers=headers)).json() == {"retention": "delete"}
	assert await events.drain() == [
		{"type": "INVALIDATE_SETTING", "key": "mod.retention", "guild_id": str(GUILD), "origin": None}
	]

	past = (datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(hours=1)).isoformat()
	future = (datetime.datetime.now(tz=datetime.UTC) + datetime.timedelta(hours=1)).isoformat()
	await _create_case(
		api,
		1,
		user_id="10",
		type=2,
		reason="old mute",
		message="m1",
		expires=past,
		created=(NOW - datetime.timedelta(days=2)).isoformat(),
	)
	await _create_case(
		api,
		2,
		user_id="10",
		type=2,
		reason="active mute",
		message="m2",
		expires=future,
		created=(NOW - datetime.timedelta(days=1)).isoformat(),
	)
	await _create_case(api, 3, user_id="11", type=1, active=False, created=NOW.isoformat())
	await _create_case(
		api, 4, guild_id=OTHER_GUILD, user_id="10", created=(NOW + datetime.timedelta(days=1)).isoformat()
	)

	# Ordered newest first and scoped to GUILD.
	all_cases = await api.client.get(f"/dashboard/guilds/{GUILD}/cases", headers=headers)
	assert all_cases.status_code == 200
	assert [c["case_id"] for c in all_cases.json()] == ["3", "2", "1"]

	# Filtering and pagination.
	filtered = await api.client.get(
		f"/dashboard/guilds/{GUILD}/cases",
		params={"user_id": "10", "which": "active", "type": 2},
		headers=headers,
	)
	assert [c["case_id"] for c in filtered.json()] == ["2"]

	paged = await api.client.get(f"/dashboard/guilds/{GUILD}/cases", params={"offset": 1, "limit": 1}, headers=headers)
	assert [c["case_id"] for c in paged.json()] == ["2"]

	expired = await api.client.get(f"/dashboard/guilds/{GUILD}/cases", params={"which": "expired"}, headers=headers)
	assert [c["case_id"] for c in expired.json()] == ["3", "1"]

	# Single case lookup and guild isolation.
	assert (await api.client.get(f"/dashboard/guilds/{GUILD}/cases/2", headers=headers)).status_code == 200
	assert (await api.client.get(f"/dashboard/guilds/{GUILD}/cases/4", headers=headers)).status_code == 404
	assert (await api.client.get(f"/dashboard/guilds/{GUILD}/cases/999", headers=headers)).status_code == 404

	# Partial case patching preserves unset fields, clears explicit nulls, and handles empty body.
	patch_reason = await api.client.patch(
		f"/dashboard/guilds/{GUILD}/cases/2", json={"reason": "edited"}, headers=headers
	)
	assert patch_reason.status_code == 200
	assert patch_reason.json()["reason"] == "edited"
	assert patch_reason.json()["message"] == "m2"

	clear_message = await api.client.patch(
		f"/dashboard/guilds/{GUILD}/cases/2", json={"message": None}, headers=headers
	)
	assert clear_message.status_code == 200
	assert clear_message.json()["reason"] == "edited"
	assert clear_message.json()["message"] is None

	patch_message = await api.client.patch(
		f"/dashboard/guilds/{GUILD}/cases/2", json={"message": "m3"}, headers=headers
	)
	assert patch_message.status_code == 200
	assert patch_message.json()["reason"] == "edited"
	assert patch_message.json()["message"] == "m3"

	clear_reason = await api.client.patch(f"/dashboard/guilds/{GUILD}/cases/2", json={"reason": None}, headers=headers)
	assert clear_reason.status_code == 200
	assert clear_reason.json()["reason"] is None
	assert clear_reason.json()["message"] == "m3"

	noop = await api.client.patch(f"/dashboard/guilds/{GUILD}/cases/2", json={}, headers=headers)
	assert noop.status_code == 200
	assert noop.json() == clear_reason.json()

	assert (
		await api.client.patch(f"/dashboard/guilds/{GUILD}/cases/4", json={"reason": "x"}, headers=headers)
	).status_code == 404
	assert (await api.client.patch(f"/dashboard/guilds/{GUILD}/cases/4", json={}, headers=headers)).status_code == 404

	# Temp roles are ordered by expiry then id and scoped to GUILD.
	later = (NOW + datetime.timedelta(hours=3)).isoformat()
	sooner = (NOW + datetime.timedelta(hours=1)).isoformat()
	await api.client.put(
		f"/internal/guilds/{GUILD}/temp-roles",
		json={"user_id": "10", "role_id": str(BLUE), "expires": later},
		headers=api.internal,
	)
	await api.client.put(
		f"/internal/guilds/{GUILD}/temp-roles",
		json={"user_id": "10", "role_id": str(RED), "expires": sooner},
		headers=api.internal,
	)
	await api.client.put(
		f"/internal/guilds/{OTHER_GUILD}/temp-roles",
		json={"user_id": "10", "role_id": str(RED), "expires": sooner},
		headers=api.internal,
	)

	temp_roles = await api.client.get(f"/dashboard/guilds/{GUILD}/temp-roles", headers=headers)
	assert temp_roles.status_code == 200
	assert [tr["role_id"] for tr in temp_roles.json()] == [str(RED), str(BLUE)]
