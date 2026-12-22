"""API tests for server defense (antialt, whitelist, verification) and role-based auto-nicknames."""

from __future__ import annotations

import pytest
from app.dashboard.access import KICK_MEMBERS, MANAGE_GUILD, MANAGE_NICKNAMES, MANAGE_ROLES

pytestmark = pytest.mark.db

GUILD = 300
USER, BOT, OWNER = 1, 999, 42
ROLE_OK, ROLE_HIGH = 601, 605


def _role(role_id: int, position: int) -> dict:
	return {"id": str(role_id), "name": f"role-{role_id}", "position": position, "managed": False}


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
			"permissions": str(MANAGE_GUILD | MANAGE_ROLES | KICK_MEMBERS | MANAGE_NICKNAMES),
		}
	]
	fake.bot_guilds = {GUILD}
	fake.bot_id = BOT
	fake.owners = {GUILD: OWNER}
	fake.roles = {GUILD: [_role(GUILD, 0), _role(ROLE_OK, 1), _role(602, 3), _role(604, 5), _role(ROLE_HIGH, 6)]}
	fake.members = {(GUILD, USER): [602], (GUILD, BOT): [604], (GUILD, OWNER): []}
	return fake


async def _sign_in(api) -> dict[str, str]:
	resp = await api.client.post(
		"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dashboard.example/callback"}
	)
	assert resp.status_code == 200
	return {"Authorization": f"Bearer {resp.json()['token']}"}


async def test_defense_and_autonick_internal_round_trip(api, events):
	default = (await api.client.get(f"/internal/guilds/{GUILD}/settings/defense", headers=api.internal)).json()
	assert default["antialt"]["enabled"] is False
	assert default["whitelist"]["enabled"] is False
	assert default["verification"]["mode"] == "code"

	body = {
		"antialt": {"enabled": True, "min_account_age_days": 14},
		"whitelist": {"enabled": True, "user_ids": ["10", "20"]},
		"verification": {
			"enabled": True,
			"channel_id": "50",
			"message_id": None,
			"role_id": str(ROLE_OK),
			"mode": "image",
			"max_attempts": 5,
		},
	}
	saved = await api.client.put(f"/internal/guilds/{GUILD}/settings/defense", json=body, headers=api.internal)
	assert saved.status_code == 200
	msg = await api.client.put(
		f"/internal/guilds/{GUILD}/settings/defense/verification-message",
		json={"channel_id": "50", "message_id": "999"},
		headers=api.internal,
	)
	assert msg.status_code == 200
	assert msg.json()["verification"]["message_channel_id"] == "50"
	assert msg.json()["verification"]["message_id"] == "999"

	all_def = (await api.client.get("/internal/settings/defense", headers=api.internal)).json()
	assert len(all_def) == 1
	assert all_def[0]["guild_id"] == str(GUILD)
	assert all_def[0]["verification"]["message_channel_id"] == "50"

	an = await api.client.put(
		f"/internal/guilds/{GUILD}/settings/autonick",
		json={"rules": [{"role_id": str(ROLE_OK), "template": "[VIP] {name}"}]},
		headers=api.internal,
	)
	assert an.status_code == 200
	assert an.json() == {"rules": [{"role_id": str(ROLE_OK), "template": "[VIP] {name}"}]}
	assert [e["key"] for e in await events.drain()] == ["defense", "defense", "autonick"]


async def test_dashboard_defense_validates_role_hierarchy_and_bot_autoroles(api, discord):
	auth = await _sign_in(api)
	bad = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/defense",
		json={"verification": {"enabled": True, "role_id": str(ROLE_HIGH), "mode": "code", "max_attempts": 3}},
		headers=auth,
	)
	assert bad.status_code == 422

	ok = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/defense",
		json={
			"antialt": {"enabled": True, "min_account_age_days": 5},
			"verification": {"enabled": True, "role_id": str(ROLE_OK)},
		},
		headers=auth,
	)
	assert ok.status_code == 200

	bot_add = await api.client.put(f"/internal/guilds/{GUILD}/settings/autorole/bots/{ROLE_OK}", headers=api.internal)
	assert bot_add.status_code == 200
	assert bot_add.json() == {"role_ids": [], "bot_role_ids": [str(ROLE_OK)]}

	bad_nick = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/autonick",
		json={"rules": [{"role_id": "99999", "template": "[Bad] {name}"}]},
		headers=auth,
	)
	assert bad_nick.status_code == 422

	ok_nick = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/autonick",
		json={"rules": [{"role_id": str(ROLE_OK), "template": "[VIP] {name}"}]},
		headers=auth,
	)
	assert ok_nick.status_code == 200


async def test_dashboard_verification_edit_needs_no_kick_members_while_antialt_stays_on(api, discord):
	discord.guilds["access"][0]["permissions"] = str(MANAGE_GUILD | MANAGE_ROLES)
	antialt = {"enabled": True, "min_account_age_days": 5}
	await api.client.put(f"/internal/guilds/{GUILD}/settings/defense", json={"antialt": antialt}, headers=api.internal)
	auth = await _sign_in(api)

	resp = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/defense",
		json={"antialt": antialt, "verification": {"enabled": True, "role_id": str(ROLE_OK)}},
		headers=auth,
	)

	assert resp.status_code == 200
