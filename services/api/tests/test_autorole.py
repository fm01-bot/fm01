"""Autorole: the roles the bot grants every member who joins, and the role checks dashboard writes go through."""

from __future__ import annotations

import pytest
from app.dashboard.access import MANAGE_GUILD, MANAGE_ROLES

pytestmark = pytest.mark.db

GUILD = 200
USER, BOT, OWNER = 1, 999, 42
# Positions: @everyone 0 < RED 1 < BLUE 2 < USER_TOP 3 < BOT_TOP 5 < ABOVE_BOT 6. MANAGED sits at 1.
RED, BLUE, USER_TOP, BOT_TOP, ABOVE_BOT, MANAGED = 501, 502, 503, 505, 506, 507
INTERNAL = f"/internal/guilds/{GUILD}/settings/autorole"
DASHBOARD = f"/dashboard/guilds/{GUILD}/settings/autorole"


def role(role_id: int, position: int, *, managed: bool = False) -> dict:
	return {"id": str(role_id), "name": f"role-{role_id}", "position": position, "managed": managed}


def roles(*role_ids: int, bots: tuple[int, ...] = ()) -> dict:
	return {"role_ids": [str(r) for r in role_ids], "bot_role_ids": [str(r) for r in bots]}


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
		}
	]
	fake.bot_guilds = {GUILD}
	fake.bot_id = BOT
	fake.owners = {GUILD: OWNER}
	fake.roles = {
		GUILD: [
			role(GUILD, 0),
			role(RED, 1),
			role(BLUE, 2),
			role(USER_TOP, 3),
			role(BOT_TOP, 5),
			role(ABOVE_BOT, 6),
			role(MANAGED, 1, managed=True),
		]
	}
	fake.members = {(GUILD, USER): [USER_TOP], (GUILD, BOT): [BOT_TOP], (GUILD, OWNER): []}
	return fake


# Internal API


async def test_a_guild_without_autoroles_has_none(api):
	response = await api.client.get(INTERNAL, headers=api.internal)

	assert response.status_code == 200
	assert response.json() == {"role_ids": [], "bot_role_ids": []}


# Dashboard API


async def test_the_dashboard_reads_and_writes_them_and_announces_without_an_origin(api, discord, events):
	headers = await api.sign_in()

	saved = roles(BLUE, RED, bots=(RED,))

	response = await api.client.put(DASHBOARD, json=saved, headers=headers)

	assert response.status_code == 200, response.text
	assert (await api.client.get(DASHBOARD, headers=headers)).json() == saved
	assert (await api.client.get(INTERNAL, headers=api.internal)).json() == saved
	assert await events.drain() == [
		{"type": "INVALIDATE_SETTING", "key": "autorole", "guild_id": str(GUILD), "origin": None}
	]


@pytest.mark.parametrize(
	"role_id",
	[
		pytest.param(GUILD, id="everyone"),
		pytest.param(MANAGED, id="managed"),
		pytest.param(USER_TOP, id="callers-top-role"),
		pytest.param(ABOVE_BOT, id="above-the-bot"),
		pytest.param(12345, id="not-in-guild"),
	],
)
async def test_the_dashboard_refuses_roles_the_caller_or_the_bot_cant_hand_out(api, discord, role_id):
	headers = await api.sign_in()

	response = await api.client.put(DASHBOARD, json=roles(RED, role_id), headers=headers)

	assert response.status_code == 422
	assert response.json()["code"] == "invalid_role"
	assert (await api.client.get(DASHBOARD, headers=headers)).json() == roles()


async def test_the_dashboard_replaces_the_list_and_an_empty_one_clears_it(api, discord):
	headers = await api.sign_in()
	await api.client.put(DASHBOARD, json=roles(RED, BLUE), headers=headers)

	assert (await api.client.put(DASHBOARD, json=roles(BLUE), headers=headers)).json() == roles(BLUE)
	assert (await api.client.put(DASHBOARD, json=roles(), headers=headers)).json() == roles()
	assert (await api.client.get(DASHBOARD, headers=headers)).json() == roles()


@pytest.mark.parametrize(
	"body", [pytest.param(roles(*range(1, 12)), id="eleven"), pytest.param(roles(RED, RED), id="twice")]
)
async def test_the_dashboard_takes_at_most_ten_distinct_roles(api, discord, body):
	headers = await api.sign_in()

	response = await api.client.put(DASHBOARD, json=body, headers=headers)

	assert response.status_code == 422
	assert response.json()["code"] == "invalid_request"


async def test_the_owner_may_hand_out_any_role_below_the_bot(api, discord):
	discord.users["access"]["id"] = str(OWNER)
	headers = await api.sign_in()

	response = await api.client.put(DASHBOARD, json=roles(USER_TOP), headers=headers)

	assert response.status_code == 200, response.text


async def test_the_dashboard_needs_manage_roles(api, discord):
	discord.guilds["access"][0]["permissions"] = str(MANAGE_GUILD)
	headers = await api.sign_in()

	assert (await api.client.get(DASHBOARD, headers=headers)).status_code == 200
	response = await api.client.put(DASHBOARD, json=roles(RED), headers=headers)

	assert response.status_code == 403
