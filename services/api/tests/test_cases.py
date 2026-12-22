"""Moderation cases: the bot's Internal API operations."""

from __future__ import annotations

import datetime

import pytest

pytestmark = pytest.mark.db

GUILD, OTHER_GUILD = 100, 200
USER, MOD = 10, 20
NOW = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)


def case(case_id: int, **fields) -> dict:
	return {
		"case_id": str(case_id),
		"type": 1,
		"user_id": str(USER),
		"moderator_id": str(MOD),
		"reason": "spam",
		"expires": None,
		"message": None,
		"active": True,
		"created": NOW.isoformat(),
		**fields,
	}


async def create(api, case_id: int, guild: int = GUILD, **fields) -> dict:
	response = await api.client.post(
		f"/internal/guilds/{guild}/cases", json=case(case_id, **fields), headers=api.internal
	)
	assert response.status_code == 201, response.text
	return response.json()


async def test_a_case_is_stored_and_found_only_in_its_guild(api):
	stored = await create(api, 1)

	found = await api.client.get(f"/internal/guilds/{GUILD}/cases/1", headers=api.internal)
	elsewhere = await api.client.get(f"/internal/guilds/{OTHER_GUILD}/cases/1", headers=api.internal)
	anywhere = await api.client.get("/internal/cases/1", headers=api.internal)

	assert stored["guild_id"] == str(GUILD)
	assert found.json() == stored
	assert elsewhere.status_code == 404
	assert anywhere.json() == stored


async def test_user_cases_are_filtered_and_oldest_first(api):
	past = (datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(hours=1)).isoformat()
	future = (datetime.datetime.now(tz=datetime.UTC) + datetime.timedelta(hours=1)).isoformat()
	await create(api, 1, created=(NOW - datetime.timedelta(days=2)).isoformat(), type=2, expires=past)
	await create(api, 2, created=(NOW - datetime.timedelta(days=1)).isoformat(), type=2, expires=future)
	await create(api, 3, active=False)
	await create(api, 4, user_id="99")

	async def ids(**params) -> list[str]:
		response = await api.client.get(
			f"/internal/guilds/{GUILD}/cases", params={"user_id": USER, **params}, headers=api.internal
		)
		return [c["case_id"] for c in response.json()]

	assert await ids() == ["1", "2", "3"]
	assert await ids(which="open") == ["1", "2"]
	assert await ids(which="active") == ["2"]
	assert await ids(which="expired") == ["1", "3"]
	assert await ids(which="open", type=2) == ["1", "2"]
	assert await ids(type=1) == ["3"]


async def test_closing_follows_retention(api):
	await create(api, 1)
	await create(api, 2)

	kept = await api.client.post(f"/internal/guilds/{GUILD}/cases/1/close", headers=api.internal)
	await api.client.put(
		f"/internal/guilds/{GUILD}/settings/case-retention", json={"retention": "delete"}, headers=api.internal
	)
	deleted = await api.client.post(f"/internal/guilds/{GUILD}/cases/2/close", headers=api.internal)

	assert kept.json() == {"outcome": "deactivated"}
	assert deleted.json() == {"outcome": "deleted"}
	assert (await api.client.get(f"/internal/guilds/{GUILD}/cases/1", headers=api.internal)).json()["active"] is False
	assert (await api.client.get(f"/internal/guilds/{GUILD}/cases/2", headers=api.internal)).status_code == 404


async def test_editing_writes_every_field(api):
	await create(api, 1, message="hello")
	expires = (NOW + datetime.timedelta(days=1)).isoformat().replace("+00:00", "Z")

	edited = await api.client.put(
		f"/internal/guilds/{GUILD}/cases/1", json={"reason": "new", "expires": expires}, headers=api.internal
	)
	missing = await api.client.put(f"/internal/guilds/{GUILD}/cases/9", json={}, headers=api.internal)

	assert edited.json()["reason"] == "new"
	assert edited.json()["message"] is None
	assert datetime.datetime.fromisoformat(edited.json()["expires"]) == NOW + datetime.timedelta(days=1)
	assert missing.status_code == 404


async def test_deleting_ignores_retention_and_missing_cases(api):
	await create(api, 1)

	first = await api.client.delete(f"/internal/guilds/{GUILD}/cases/1", headers=api.internal)
	again = await api.client.delete(f"/internal/guilds/{GUILD}/cases/1", headers=api.internal)

	assert (first.status_code, again.status_code) == (204, 204)
	assert (await api.client.get("/internal/cases/1", headers=api.internal)).status_code == 404


async def test_pending_lists_open_cases_that_expire(api):
	expires = (NOW + datetime.timedelta(hours=1)).isoformat()
	await create(api, 1, expires=expires)
	await create(api, 2, expires=expires, active=False)
	await create(api, 3, guild=OTHER_GUILD)
	await create(api, 4, guild=OTHER_GUILD, expires=expires)

	pending = (await api.client.get("/internal/cases/pending", headers=api.internal)).json()

	assert sorted((p["case_id"], p["guild_id"]) for p in pending) == [("1", str(GUILD)), ("4", str(OTHER_GUILD))]


async def test_temp_roles_upsert_get_pending_and_delete(api):
	first_exp = (NOW + datetime.timedelta(hours=1)).isoformat().replace("+00:00", "Z")
	second_exp = (NOW + datetime.timedelta(hours=3)).isoformat().replace("+00:00", "Z")

	created = await api.client.put(
		f"/internal/guilds/{GUILD}/temp-roles",
		json={"user_id": "10", "role_id": "20", "expires": first_exp},
		headers=api.internal,
	)
	assert created.status_code == 200
	tr_id = created.json()["id"]

	updated = await api.client.put(
		f"/internal/guilds/{GUILD}/temp-roles",
		json={"user_id": "10", "role_id": "20", "expires": second_exp},
		headers=api.internal,
	)
	assert updated.status_code == 200
	assert updated.json()["id"] == tr_id
	assert datetime.datetime.fromisoformat(updated.json()["expires"]) == NOW + datetime.timedelta(hours=3)

	fetched = await api.client.get(f"/internal/temp-roles/{tr_id}", headers=api.internal)
	assert fetched.status_code == 200
	assert fetched.json()["role_id"] == "20"

	pending = (await api.client.get("/internal/temp-roles/pending", headers=api.internal)).json()
	assert [row["id"] for row in pending] == [tr_id]

	deleted = await api.client.delete(f"/internal/guilds/{GUILD}/temp-roles/{tr_id}", headers=api.internal)
	assert deleted.status_code == 204
	assert (await api.client.get(f"/internal/temp-roles/{tr_id}", headers=api.internal)).status_code == 404


async def test_case_escalation_internal_and_dashboard_round_trip(api, events):
	from app.dashboard.access import BAN_MEMBERS, KICK_MEMBERS, MANAGE_GUILD, MODERATE_MEMBERS

	default = (await api.client.get(f"/internal/guilds/{GUILD}/settings/case-escalation", headers=api.internal)).json()
	assert default == {"enabled": False, "rules": []}

	payload = {
		"enabled": True,
		"rules": [
			{
				"threshold": 3,
				"trigger_types": [1],
				"window_seconds": 86400,
				"action_type": 2,
				"action_duration_seconds": 3600,
				"action_reason": "3 warns in 24h",
			},
			{
				"threshold": 5,
				"trigger_types": [],
				"window_seconds": None,
				"action_type": 4,
				"action_duration_seconds": None,
				"action_reason": None,
			},
		],
	}
	saved = await api.client.put(
		f"/internal/guilds/{GUILD}/settings/case-escalation", json=payload, headers=api.internal
	)
	assert saved.status_code == 200
	assert saved.json() == payload
	assert [e["key"] for e in await events.drain()] == ["mod.escalation"]

	# Dashboard permissions check: mute/ban rules require the corresponding permissions.
	api.discord.codes["code"] = "acc"
	api.discord.users["acc"] = {"id": "1", "username": "alice", "global_name": None, "avatar": None}
	api.discord.guilds["acc"] = [
		{"id": str(GUILD), "name": "G", "icon": None, "owner": False, "permissions": str(MANAGE_GUILD)}
	]
	api.discord.bot_guilds = {GUILD}
	token = (
		await api.client.post(
			"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dash.example/cb"}
		)
	).json()["token"]
	auth = {"Authorization": f"Bearer {token}"}

	denied = await api.client.put(f"/dashboard/guilds/{GUILD}/settings/case-escalation", json=payload, headers=auth)
	assert denied.status_code == 403

	# Grant moderation permissions and refresh the cached guild list.
	await api.redis.delete(f"dashboard:guilds:{(await api.db.fetchval('SELECT id FROM dashboard_sessions'))}")
	api.discord.guilds["acc"][0]["permissions"] = str(MANAGE_GUILD | MODERATE_MEMBERS | KICK_MEMBERS | BAN_MEMBERS)
	ok = await api.client.put(f"/dashboard/guilds/{GUILD}/settings/case-escalation", json=payload, headers=auth)
	assert ok.status_code == 200
	fetched = await api.client.get(f"/dashboard/guilds/{GUILD}/settings/case-escalation", headers=auth)
	assert fetched.status_code == 200
	assert fetched.json() == payload

	# Mute without duration is rejected.
	bad = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/case-escalation",
		json={"enabled": True, "rules": [{"threshold": 2, "action_type": 2}]},
		headers=auth,
	)
	assert bad.status_code == 422
