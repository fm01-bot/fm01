"""Dashboard API: guild metadata, setup breakdown, economy, giveaways, snapshots, and suggestions."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from app.dashboard.access import ADMINISTRATOR, MANAGE_GUILD
from app.dashboard.setup import READ_MESSAGE_HISTORY
from app.main import create_app

pytestmark = pytest.mark.db

USER_ID = 1234567890123456789
MEMBER_USER = 9876543210987654321
GUILD = 100
OTHER_GUILD = 200
NON_MANAGER_GUILD = 300
NO_BOT_GUILD = 400
BLACKLISTED_GUILD = 500
REDIRECT = "https://dashboard.example/callback"


@pytest.fixture
def discord(api):
	fake = api.discord
	fake.codes["code"] = "access"
	fake.users["access"] = {"id": str(USER_ID), "username": "alice", "global_name": "Alice", "avatar": None}
	fake.guilds["access"] = [
		{"id": str(GUILD), "name": "Managed", "icon": None, "owner": False, "permissions": str(MANAGE_GUILD)},
		{"id": str(OTHER_GUILD), "name": "Other Managed", "icon": None, "owner": True, "permissions": "0"},
		{"id": str(NON_MANAGER_GUILD), "name": "Member Only", "icon": None, "owner": False, "permissions": "1024"},
		{"id": str(NO_BOT_GUILD), "name": "No Bot", "icon": None, "owner": False, "permissions": str(ADMINISTRATOR)},
		{
			"id": str(BLACKLISTED_GUILD),
			"name": "Blacklisted",
			"icon": None,
			"owner": False,
			"permissions": str(MANAGE_GUILD),
		},
	]
	fake.bot_guilds = {GUILD, OTHER_GUILD, NON_MANAGER_GUILD, BLACKLISTED_GUILD}
	return fake


async def sign_in(api) -> dict[str, str]:
	response = await api.client.post("/dashboard/auth/exchange", json={"code": "code", "redirect_uri": REDIRECT})
	assert response.status_code == 200, response.text
	return {"Authorization": f"Bearer {response.json()['token']}"}


def test_openapi_operation_ids_are_unique():
	schema = create_app().openapi()
	seen: dict[str, tuple[str, str]] = {}
	duplicates: list[tuple[str, tuple[str, str], tuple[str, str]]] = []
	for path, methods in schema["paths"].items():
		for method, spec in methods.items():
			if isinstance(spec, dict) and "operationId" in spec:
				op_id = spec["operationId"]
				if op_id in seen:
					duplicates.append((op_id, seen[op_id], (method, path)))
				else:
					seen[op_id] = (method, path)
	assert duplicates == []


@pytest.mark.parametrize(
	("method", "suffix", "payload"),
	[
		("GET", "/setup", None),
		("GET", "/channels", None),
		("GET", "/roles", None),
		("GET", "/emojis", None),
		("GET", "/economy/leaderboard", None),
		("GET", f"/economy/accounts/{MEMBER_USER}", None),
		("POST", "/economy/add-money", {"user_id": str(MEMBER_USER), "amount": 10}),
		("POST", "/economy/remove-money", {"user_id": str(MEMBER_USER), "amount": 10}),
		("GET", "/giveaways", None),
		("GET", "/giveaways/1", None),
		("GET", "/snapshots", None),
		("GET", "/snapshots/missing", None),
		("DELETE", "/snapshots/missing", None),
		("GET", "/suggestions", None),
		("GET", "/suggestions/1", None),
	],
)
async def test_dashboard_ops_routes_enforce_session_and_guild_access(api, discord, method, suffix, payload):
	bl = await api.client.put(
		f"/internal/blacklist/guild/{BLACKLISTED_GUILD}",
		json={"created_by": str(USER_ID), "reason": "abuse"},
		headers=api.internal,
	)
	assert bl.status_code == 200, bl.text
	auth = await sign_in(api)

	anon = await api.client.request(method, f"/dashboard/guilds/{GUILD}{suffix}", json=payload)
	non_manager = await api.client.request(
		method, f"/dashboard/guilds/{NON_MANAGER_GUILD}{suffix}", json=payload, headers=auth
	)
	no_bot = await api.client.request(method, f"/dashboard/guilds/{NO_BOT_GUILD}{suffix}", json=payload, headers=auth)
	blacklisted = await api.client.request(
		method, f"/dashboard/guilds/{BLACKLISTED_GUILD}{suffix}", json=payload, headers=auth
	)

	assert anon.status_code == 401
	assert (non_manager.status_code, non_manager.json()["code"]) == (403, "forbidden")
	assert (no_bot.status_code, no_bot.json()["code"]) == (404, "not_found")
	assert (blacklisted.status_code, blacklisted.json()["code"]) == (403, "blacklisted")


async def test_guild_setup_breakdown_uses_statesync_and_falls_back_to_discord(api, discord):
	auth = await sign_in(api)
	discord.guild_mfa_levels[GUILD] = 0
	discord.roles[GUILD] = [
		{
			"id": str(GUILD),
			"name": "@everyone",
			"color": 0,
			"position": 0,
			"permissions": str(READ_MESSAGE_HISTORY),
			"managed": False,
			"mentionable": False,
		},
		{
			"id": "101",
			"name": "Admin",
			"color": 0,
			"position": 1,
			"permissions": str(ADMINISTRATOR),
			"managed": False,
			"mentionable": False,
		},
	]
	discord.calls.clear()

	fallback = await api.client.get(f"/dashboard/guilds/{GUILD}/setup", headers=auth)
	assert fallback.status_code == 200
	assert fallback.json() == {
		"is_setup": False,
		"everyone_no_mod_perms": True,
		"mfa_required": False,
		"single_admin_role": True,
		"everyone_read_history": True,
		"verification_enabled": False,
		"everyone_no_external_apps": True,
	}

	await api.db.execute(
		"INSERT INTO server_defense (guild_id, verification_enabled, verification_channel_id, verification_role_id) "
		"VALUES ($1, true, 501, 601)",
		GUILD,
	)
	await api.redis.set(f"fm01:guild:{GUILD}", json.dumps({"id": GUILD, "mfa_level": 1}))
	await api.redis.set(f"fm01:guild:{GUILD}:roles", json.dumps(discord.roles[GUILD]))
	calls_before = len(discord.calls)

	cached = await api.client.get(f"/dashboard/guilds/{GUILD}/setup", headers=auth)
	assert cached.status_code == 200
	assert cached.json() == {
		"is_setup": True,
		"everyone_no_mod_perms": True,
		"mfa_required": True,
		"single_admin_role": True,
		"everyone_read_history": True,
		"verification_enabled": True,
		"everyone_no_external_apps": True,
	}
	assert len(discord.calls) == calls_before


async def test_guild_channels_roles_and_emojis_endpoints(api, discord):
	auth = await sign_in(api)
	discord.channels = {
		10: {"id": "10", "guild_id": str(GUILD), "name": "general", "type": 0, "position": 1, "parent_id": "20"},
		20: {"id": "20", "guild_id": str(GUILD), "name": "Category", "type": 4, "position": 0, "parent_id": None},
		99: {"id": "99", "guild_id": str(OTHER_GUILD), "name": "other", "type": 0, "position": 0, "parent_id": None},
	}
	discord.roles[GUILD] = [
		{
			"id": str(GUILD),
			"name": "@everyone",
			"color": 0,
			"position": 0,
			"permissions": str(READ_MESSAGE_HISTORY),
			"managed": False,
			"mentionable": False,
		},
		{
			"id": "101",
			"name": "Mod",
			"color": 255,
			"position": 3,
			"permissions": str(MANAGE_GUILD),
			"managed": False,
			"mentionable": True,
		},
	]
	discord.emoji_objects[GUILD] = [
		{"id": "5001", "name": "wave", "animated": False, "available": True},
		{"id": "5002", "name": "spin", "animated": True, "available": False},
	]

	channels = await api.client.get(f"/dashboard/guilds/{GUILD}/channels", headers=auth)
	roles = await api.client.get(f"/dashboard/guilds/{GUILD}/roles", headers=auth)
	emojis = await api.client.get(f"/dashboard/guilds/{GUILD}/emojis", headers=auth)

	assert channels.status_code == 200
	assert channels.json() == [
		{"id": "10", "name": "general", "type": "text", "position": 1, "parent_id": "20"},
		{"id": "20", "name": "Category", "type": "category", "position": 0, "parent_id": None},
	]
	assert roles.status_code == 200
	assert roles.json() == [
		{
			"id": str(GUILD),
			"name": "@everyone",
			"color": 0,
			"position": 0,
			"permissions": str(READ_MESSAGE_HISTORY),
			"managed": False,
			"mentionable": False,
		},
		{
			"id": "101",
			"name": "Mod",
			"color": 255,
			"position": 3,
			"permissions": str(MANAGE_GUILD),
			"managed": False,
			"mentionable": True,
		},
	]
	assert emojis.status_code == 200
	assert emojis.json() == [
		{"id": "5001", "name": "wave", "animated": False, "available": True},
		{"id": "5002", "name": "spin", "animated": True, "available": False},
	]

	# StateSync / emoji cache avoids repeating Discord REST calls
	await api.redis.set(
		f"fm01:guild:{GUILD}:channels",
		json.dumps([{"id": 11, "name": "voice-only", "type": "voice", "position": 2, "parent_id": None}]),
	)
	await api.redis.set(
		f"fm01:guild:{GUILD}:roles",
		json.dumps([{"id": GUILD, "name": "@everyone", "permissions": 0}]),
	)
	discord.calls.clear()

	cached_channels = await api.client.get(f"/dashboard/guilds/{GUILD}/channels", headers=auth)
	cached_roles = await api.client.get(f"/dashboard/guilds/{GUILD}/roles", headers=auth)
	cached_emojis = await api.client.get(f"/dashboard/guilds/{GUILD}/emojis", headers=auth)
	assert cached_channels.json() == [
		{"id": "11", "name": "voice-only", "type": "voice", "position": 2, "parent_id": None}
	]
	assert cached_roles.json() == [
		{
			"id": str(GUILD),
			"name": "@everyone",
			"color": 0,
			"position": 0,
			"permissions": "0",
			"managed": False,
			"mentionable": False,
		}
	]
	assert cached_emojis.json() == emojis.json()
	assert discord.calls == []


async def test_dashboard_economy_balance_mutations_and_leaderboard(api, discord):
	auth = await sign_in(api)
	base = f"/dashboard/guilds/{GUILD}/economy"

	initial = await api.client.get(f"{base}/accounts/{MEMBER_USER}", headers=auth)
	assert initial.status_code == 200
	assert initial.json() == {"cash": 0, "bank": 0}

	debt = await api.client.post(
		f"{base}/remove-money", json={"user_id": str(MEMBER_USER), "amount": 150, "wallet": "bank"}, headers=auth
	)
	assert debt.status_code == 200
	assert debt.json() == {"cash": 0, "bank": -150}

	repaid = await api.client.post(f"{base}/add-money", json={"user_id": str(MEMBER_USER), "amount": 400}, headers=auth)
	assert repaid.status_code == 200
	assert repaid.json() == {"cash": 250, "bank": 0}

	short = await api.client.post(
		f"{base}/remove-money", json={"user_id": str(MEMBER_USER), "amount": 300, "wallet": "cash"}, headers=auth
	)
	assert (short.status_code, short.json()["code"]) == (409, "insufficient_funds")

	# Populate a second member and another guild to verify leaderboard order, limit, and guild isolation
	await api.client.post(
		f"{base}/add-money", json={"user_id": str(USER_ID), "amount": 1000, "wallet": "bank"}, headers=auth
	)
	await api.client.post(
		f"/dashboard/guilds/{OTHER_GUILD}/economy/add-money",
		json={"user_id": "555", "amount": 99999},
		headers=auth,
	)

	board = await api.client.get(f"{base}/leaderboard", params={"limit": 1}, headers=auth)
	assert board.status_code == 200
	assert board.json() == [{"user_id": str(USER_ID), "cash": 0, "bank": 1000}]

	full_board = await api.client.get(f"{base}/leaderboard", headers=auth)
	assert full_board.json() == [
		{"user_id": str(USER_ID), "cash": 0, "bank": 1000},
		{"user_id": str(MEMBER_USER), "cash": 250, "bank": 0},
	]
	assert (await api.client.get(f"{base}/accounts/{USER_ID}", headers=auth)).json() == {"cash": 0, "bank": 1000}

	invalid_limit = await api.client.get(f"{base}/leaderboard", params={"limit": 101}, headers=auth)
	invalid_amount = await api.client.post(
		f"{base}/add-money", json={"user_id": str(MEMBER_USER), "amount": 0}, headers=auth
	)
	assert (invalid_limit.status_code, invalid_limit.json()["code"]) == (422, "invalid_request")
	assert (invalid_amount.status_code, invalid_amount.json()["code"]) == (422, "invalid_request")


async def test_dashboard_giveaways_list_filter_pagination_and_detail(api, discord):
	auth = await sign_in(api)
	ends = (datetime.now(tz=UTC) + timedelta(hours=1)).isoformat()

	async def start(guild_id: int, prize: str) -> dict:
		resp = await api.client.post(
			f"/internal/guilds/{guild_id}/giveaways",
			json={"channel_id": "10", "host_id": str(USER_ID), "prize": prize, "winner_count": 1, "ends_at": ends},
			headers=api.internal,
		)
		assert resp.status_code == 201, resp.text
		return resp.json()

	g1 = await start(GUILD, "Nitro 1")
	g2 = await start(GUILD, "Nitro 2")
	g3 = await start(GUILD, "Nitro 3")
	other = await start(OTHER_GUILD, "Other Prize")

	await api.client.post(f"/internal/giveaways/{g1['id']}/end", headers=api.internal)
	await api.client.post(f"/internal/giveaways/{g2['id']}/cancel", headers=api.internal)

	listed = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways", headers=auth)
	assert listed.status_code == 200
	assert [g["id"] for g in listed.json()] == [g3["id"], g2["id"], g1["id"]]

	paginated = await api.client.get(
		f"/dashboard/guilds/{GUILD}/giveaways", params={"offset": 1, "limit": 1}, headers=auth
	)
	assert [g["id"] for g in paginated.json()] == [g2["id"]]

	ended_only = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways", params={"status": "ended"}, headers=auth)
	assert [(g["id"], g["status"]) for g in ended_only.json()] == [(g1["id"], "ended")]

	detail = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways/{g2['id']}", headers=auth)
	assert detail.status_code == 200
	assert detail.json()["prize"] == "Nitro 2"
	assert detail.json()["status"] == "cancelled"

	wrong_guild = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways/{other['id']}", headers=auth)
	missing = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways/999999", headers=auth)
	assert (wrong_guild.status_code, wrong_guild.json()["code"]) == (404, "not_found")
	assert (missing.status_code, missing.json()["code"]) == (404, "not_found")

	bad_status = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways", params={"status": "paused"}, headers=auth)
	bad_limit = await api.client.get(f"/dashboard/guilds/{GUILD}/giveaways", params={"limit": 0}, headers=auth)
	assert (bad_status.status_code, bad_status.json()["code"]) == (422, "invalid_request")
	assert (bad_limit.status_code, bad_limit.json()["code"]) == (422, "invalid_request")


async def test_dashboard_snapshots_list_detail_and_delete(api, discord):
	auth = await sign_in(api)
	now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
	await api.db.execute(
		"INSERT INTO snapshots (guild_id, name, payload, author_id, date, code) VALUES "
		"($1, 'Old', $4, $3, $5, 'snap-old'), "
		"($1, 'Tie B', $4, $3, $6, 'code-b'), "
		"($1, 'Tie A', $4, $3, $6, 'code-a'), "
		"($2, 'Other', $4, $3, $6, 'other-code')",
		GUILD,
		OTHER_GUILD,
		USER_ID,
		{"roles": {}, "channels": {}},
		now - timedelta(hours=2),
		now,
	)

	listed = await api.client.get(f"/dashboard/guilds/{GUILD}/snapshots", headers=auth)
	assert listed.status_code == 200
	assert [s["code"] for s in listed.json()] == ["code-a", "code-b", "snap-old"]

	detail = await api.client.get(f"/dashboard/guilds/{GUILD}/snapshots/SNAP-OLD", headers=auth)
	assert detail.status_code == 200
	assert detail.json()["name"] == "Old"

	cross_guild_get = await api.client.get(f"/dashboard/guilds/{GUILD}/snapshots/other-code", headers=auth)
	assert (cross_guild_get.status_code, cross_guild_get.json()["code"]) == (404, "not_found")

	cross_guild_delete = await api.client.delete(f"/dashboard/guilds/{GUILD}/snapshots/other-code", headers=auth)
	assert (cross_guild_delete.status_code, cross_guild_delete.json()["code"]) == (404, "not_found")

	deleted = await api.client.delete(f"/dashboard/guilds/{GUILD}/snapshots/SNAP-OLD", headers=auth)
	assert deleted.status_code == 204
	assert deleted.content == b""

	after_delete = await api.client.get(f"/dashboard/guilds/{GUILD}/snapshots/snap-old", headers=auth)
	delete_again = await api.client.delete(f"/dashboard/guilds/{GUILD}/snapshots/snap-old", headers=auth)
	assert (after_delete.status_code, after_delete.json()["code"]) == (404, "not_found")
	assert (delete_again.status_code, delete_again.json()["code"]) == (404, "not_found")

	# Other guild's snapshot remains intact
	other_detail = await api.client.get(f"/dashboard/guilds/{OTHER_GUILD}/snapshots/other-code", headers=auth)
	assert other_detail.status_code == 200


async def test_dashboard_suggestions_settings_list_and_detail(api, discord, events):
	auth = await sign_in(api)
	discord.channels = {
		10: {"id": "10", "guild_id": str(GUILD), "name": "suggestions", "type": 0, "position": 0, "parent_id": None},
		20: {"id": "20", "guild_id": str(OTHER_GUILD), "name": "other", "type": 0, "position": 0, "parent_id": None},
	}

	# Existing settings routes remain intact at /dashboard/guilds/{guild_id}/settings/suggestions
	put_cfg = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/suggestions",
		json={"channel_id": "10", "threads": True},
		headers=auth,
	)
	assert put_cfg.status_code == 200
	assert put_cfg.json() == {"channel_id": "10", "threads": True}
	assert (await api.client.get(f"/dashboard/guilds/{GUILD}/settings/suggestions", headers=auth)).json() == {
		"channel_id": "10",
		"threads": True,
	}
	assert await events.drain() == [
		{"type": "INVALIDATE_SETTING", "key": "suggestions", "guild_id": str(GUILD), "origin": None}
	]

	await api.client.put(
		f"/internal/guilds/{OTHER_GUILD}/settings/suggestions", json={"channel_id": "20"}, headers=api.internal
	)
	for content in ("First", "Second", "Third"):
		resp = await api.client.post(
			f"/internal/guilds/{GUILD}/suggestions",
			json={"author_id": str(USER_ID), "content": content},
			headers=api.internal,
		)
		assert resp.status_code == 200
	await api.client.post(
		f"/internal/guilds/{OTHER_GUILD}/suggestions",
		json={"author_id": str(USER_ID), "content": "Elsewhere"},
		headers=api.internal,
	)

	await api.client.post(
		f"/internal/guilds/{GUILD}/suggestions/1/votes",
		json={"user_id": "11", "vote": "up"},
		headers=api.internal,
	)
	await api.client.post(
		f"/internal/guilds/{GUILD}/suggestions/1/votes",
		json={"user_id": "12", "vote": "down"},
		headers=api.internal,
	)
	await api.client.post(
		f"/internal/guilds/{GUILD}/suggestions/1/decision",
		json={"moderator_id": str(USER_ID), "status": "approved", "reason": "Great"},
		headers=api.internal,
	)
	await api.client.post(
		f"/internal/guilds/{GUILD}/suggestions/2/decision",
		json={"moderator_id": str(USER_ID), "status": "denied"},
		headers=api.internal,
	)

	all_suggestions = await api.client.get(f"/dashboard/guilds/{GUILD}/suggestions", headers=auth)
	assert all_suggestions.status_code == 200
	assert [s["number"] for s in all_suggestions.json()] == [3, 2, 1]

	open_only = await api.client.get(f"/dashboard/guilds/{GUILD}/suggestions", params={"status": "open"}, headers=auth)
	approved_only = await api.client.get(
		f"/dashboard/guilds/{GUILD}/suggestions", params={"status": "approved"}, headers=auth
	)
	denied_only = await api.client.get(
		f"/dashboard/guilds/{GUILD}/suggestions", params={"status": "denied"}, headers=auth
	)
	paginated = await api.client.get(
		f"/dashboard/guilds/{GUILD}/suggestions", params={"offset": 1, "limit": 1}, headers=auth
	)

	assert [s["number"] for s in open_only.json()] == [3]
	assert [s["number"] for s in approved_only.json()] == [1]
	assert [s["number"] for s in denied_only.json()] == [2]
	assert [s["number"] for s in paginated.json()] == [2]

	detail = await api.client.get(f"/dashboard/guilds/{GUILD}/suggestions/1", headers=auth)
	assert detail.status_code == 200
	assert detail.json() == {
		"number": 1,
		"author_id": str(USER_ID),
		"content": "First",
		"channel_id": None,
		"message_id": None,
		"up": 1,
		"down": 1,
		"decision": {"status": "approved", "moderator_id": str(USER_ID), "reason": "Great"},
	}

	missing = await api.client.get(f"/dashboard/guilds/{GUILD}/suggestions/99", headers=auth)
	bad_status = await api.client.get(
		f"/dashboard/guilds/{GUILD}/suggestions", params={"status": "closed"}, headers=auth
	)
	out_of_range = await api.client.get(f"/dashboard/guilds/{GUILD}/suggestions/{2**31}", headers=auth)
	assert (missing.status_code, missing.json()["code"]) == (404, "not_found")
	assert (bad_status.status_code, bad_status.json()["code"]) == (422, "invalid_request")
	assert (out_of_range.status_code, out_of_range.json()["code"]) == (422, "invalid_request")
