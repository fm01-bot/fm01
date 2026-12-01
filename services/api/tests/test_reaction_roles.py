"""Reaction roles: panel configuration, the bot's panel messages, and the role checks dashboard writes go through."""

from __future__ import annotations

import asyncio

import pytest
from app.dashboard.access import MANAGE_GUILD, MANAGE_ROLES

pytestmark = pytest.mark.db

GUILD, OTHER_GUILD = 200, 300
TEXT, VOICE = 2001, 2002
USER, BOT, OWNER = 1, 999, 42
EMOJI = 123456789012345678
# Positions: @everyone 0 < RED 1 < BLUE 2 < USER_TOP 3 < BOT_TOP 5 < ABOVE_BOT 6. MANAGED sits at 1.
RED, BLUE, USER_TOP, BOT_TOP, ABOVE_BOT, MANAGED = 501, 502, 503, 505, 506, 507
PANELS = f"/internal/guilds/{GUILD}/settings/reaction-roles"
DASHBOARD = f"/dashboard/guilds/{GUILD}/settings/reaction-roles"


def reactions(name: str = "colours", **overrides) -> dict:
	return {
		"name": name,
		"kind": "reactions",
		"channel_id": str(TEXT),
		"options": [{"role_id": str(RED), "emoji": "🔴"}, {"role_id": str(BLUE), "emoji": "🔵"}],
		**overrides,
	}


def select(name: str = "pings", **overrides) -> dict:
	return {
		"name": name,
		"kind": "select",
		"channel_id": str(TEXT),
		"options": [{"role_id": str(RED)}, {"role_id": str(BLUE), "label": "Blue", "description": "Be blue"}],
		**overrides,
	}


def role(role_id: int, position: int, *, managed: bool = False) -> dict:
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
	]
	fake.bot_guilds = {GUILD, OTHER_GUILD}
	fake.channels = {
		TEXT: {"id": str(TEXT), "guild_id": str(GUILD), "type": 0},
		VOICE: {"id": str(VOICE), "guild_id": str(GUILD), "type": 2},
	}
	fake.emojis = {GUILD: {EMOJI}}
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
	fake.members = {(GUILD, USER): [USER_TOP, RED], (GUILD, BOT): [BOT_TOP], (GUILD, OWNER): []}
	return fake


async def sign_in(api) -> dict[str, str]:
	response = await api.client.post(
		"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dashboard.example/callback"}
	)
	assert response.status_code == 200, response.text
	return {"Authorization": f"Bearer {response.json()['token']}"}


async def create(api, body: dict) -> dict:
	response = await api.client.post(PANELS, json=body, headers=api.internal)
	assert response.status_code == 201, response.text
	return response.json()


# Internal API


async def test_a_panel_gets_defaults_and_is_announced_with_the_origin(api, events):
	response = await api.client.post(PANELS, json=reactions(), headers={**api.internal, "X-Fm01-Origin": "bot-a"})

	assert response.status_code == 201
	assert response.json() == {
		**reactions(),
		"exclusive": False,
		"enabled": True,
		"title": None,
		"description": None,
		"message_channel_id": None,
		"message_id": None,
	}
	assert await events.drain() == [
		{"type": "INVALIDATE_SETTING", "key": "reaction_roles", "guild_id": str(GUILD), "origin": "bot-a"}
	]


async def test_select_options_keep_their_label_and_description(api):
	panel = await create(api, select(exclusive=True))

	assert panel["exclusive"] is True
	assert panel["options"] == [
		{"role_id": str(RED), "label": None, "description": None, "emoji": None},
		{"role_id": str(BLUE), "label": "Blue", "description": "Be blue", "emoji": None},
	]


async def test_all_groups_panels_by_guild(api):
	await create(api, reactions("b"))
	await create(api, select("a"))
	await api.client.post(
		f"/internal/guilds/{OTHER_GUILD}/settings/reaction-roles", json=reactions("x"), headers=api.internal
	)

	guilds = (await api.client.get("/internal/settings/reaction-roles", headers=api.internal)).json()

	assert {g["guild_id"]: [p["name"] for p in g["panels"]] for g in guilds} == {
		str(GUILD): ["a", "b"],
		str(OTHER_GUILD): ["x"],
	}


async def test_a_guild_can_have_at_most_ten_panels_even_when_created_at_once(api):
	responses = await asyncio.gather(
		*(api.client.post(PANELS, json=reactions(f"p{i}"), headers=api.internal) for i in range(12))
	)

	assert sorted(r.status_code for r in responses) == [201] * 10 + [409] * 2
	assert {r.json()["code"] for r in responses if r.status_code == 409} == {"reaction_role_limit"}


async def test_names_are_unique_per_guild(api):
	await create(api, reactions())

	response = await api.client.post(PANELS, json=select("colours"), headers=api.internal)

	assert response.status_code == 409
	assert response.json()["code"] == "reaction_role_name_taken"


def _reaction_options(count: int) -> list[dict]:
	return [{"role_id": str(1000 + i), "emoji": chr(0x1F600 + i)} for i in range(count)]


@pytest.mark.parametrize(
	"body",
	[
		reactions(options=_reaction_options(21)),
		select(options=[{"role_id": str(1000 + i)} for i in range(26)]),
		reactions(options=[]),
		reactions(options=[{"role_id": str(RED)}]),
		reactions(options=[{"role_id": str(RED), "emoji": "🔴"}, {"role_id": str(RED), "emoji": "🔵"}]),
		reactions(options=[{"role_id": str(RED), "emoji": "🔴"}, {"role_id": str(BLUE), "emoji": "🔴"}]),
		select(options=[{"role_id": str(RED)}, {"role_id": str(RED)}]),
		select(options=[{"role_id": str(RED), "label": "x" * 101}]),
		reactions(kind="buttons"),
		reactions(name="Has Caps"),
		reactions(title="x" * 257),
		reactions(description="x" * 3001),
	],
	ids=[
		"21 reactions",
		"26 select options",
		"no options",
		"reaction without emoji",
		"duplicate role",
		"duplicate emoji",
		"duplicate select role",
		"label too long",
		"unknown kind",
		"bad name",
		"title too long",
		"description too long",
	],
)
async def test_invalid_panels_are_rejected(api, body):
	response = await api.client.post(PANELS, json=body, headers=api.internal)

	assert response.status_code == 422
	assert response.json()["code"] == "invalid_request"


async def test_the_limits_themselves_are_allowed(api):
	await create(api, reactions(options=_reaction_options(20)))
	await create(api, select(options=[{"role_id": str(1000 + i)} for i in range(25)]))


async def test_writes_ignore_the_message_fields(api):
	panel = await create(api, reactions(message_channel_id=str(TEXT), message_id="7"))

	assert panel["message_id"] is None


async def test_replacing_a_panel_keeps_its_message_and_can_rename_it(api):
	await create(api, reactions())
	await api.client.put(
		f"{PANELS}/colours/message", json={"message_channel_id": str(TEXT), "message_id": "7"}, headers=api.internal
	)

	response = await api.client.put(
		f"{PANELS}/colours", json=reactions("colors", exclusive=True, title="Pick one"), headers=api.internal
	)

	assert response.status_code == 200, response.text
	assert response.json()["name"] == "colors"
	assert response.json()["exclusive"] is True
	assert response.json()["title"] == "Pick one"
	assert response.json()["message_id"] == "7"
	names = [p["name"] for p in (await api.client.get(PANELS, headers=api.internal)).json()]
	assert names == ["colors"]


async def test_a_panel_kind_cannot_change(api):
	await create(api, reactions())

	response = await api.client.put(f"{PANELS}/colours", json=select("colours"), headers=api.internal)

	assert response.status_code == 422
	assert response.json()["code"] == "invalid_request"


async def test_renaming_onto_another_panel_is_taken(api):
	await create(api, reactions())
	await create(api, reactions("other"))

	response = await api.client.put(f"{PANELS}/other", json=reactions("colours"), headers=api.internal)

	assert response.status_code == 409
	assert response.json()["code"] == "reaction_role_name_taken"


async def test_unknown_panels_are_not_found(api):
	replaced = await api.client.put(f"{PANELS}/nope", json=reactions("nope"), headers=api.internal)
	deleted = await api.client.delete(f"{PANELS}/nope", headers=api.internal)
	message = await api.client.put(f"{PANELS}/nope/message", json={}, headers=api.internal)

	assert [r.status_code for r in (replaced, deleted, message)] == [404, 404, 404]


async def test_the_bot_records_and_clears_its_message(api, events):
	await create(api, reactions())
	await events.drain()

	posted = await api.client.put(
		f"{PANELS}/colours/message",
		json={"message_channel_id": str(TEXT), "message_id": "7"},
		headers={**api.internal, "X-Fm01-Origin": "bot-a"},
	)
	cleared = await api.client.put(f"{PANELS}/colours/message", json={}, headers=api.internal)

	assert (posted.json()["message_channel_id"], posted.json()["message_id"]) == (str(TEXT), "7")
	assert (cleared.json()["message_channel_id"], cleared.json()["message_id"]) == (None, None)
	assert [e["origin"] for e in await events.drain()] == ["bot-a", None]


async def test_deleting_a_panel_is_announced(api, events):
	await create(api, reactions())
	await events.drain()

	response = await api.client.delete(f"{PANELS}/colours", headers=api.internal)

	assert response.status_code == 204
	assert (await api.client.get(PANELS, headers=api.internal)).json() == []
	assert len(await events.drain()) == 1


# Dashboard API


async def test_manager_creates_lists_replaces_and_deletes_a_panel(api, discord, events):
	auth = await sign_in(api)

	created = await api.client.post(DASHBOARD, json=select(), headers=auth)
	listed = await api.client.get(DASHBOARD, headers=auth)
	replaced = await api.client.put(f"{DASHBOARD}/pings", json=select(title="Pings"), headers=auth)
	deleted = await api.client.delete(f"{DASHBOARD}/pings", headers=auth)

	assert created.status_code == 201, created.text
	assert [p["name"] for p in listed.json()] == ["pings"]
	assert replaced.json()["title"] == "Pings"
	assert deleted.status_code == 204
	assert [e["origin"] for e in await events.drain()] == [None, None, None]


async def test_manager_needs_manage_roles(api, discord):
	discord.guilds["access"][0]["permissions"] = str(MANAGE_GUILD)
	auth = await sign_in(api)

	listed = await api.client.get(DASHBOARD, headers=auth)
	created = await api.client.post(DASHBOARD, json=reactions(), headers=auth)

	assert listed.status_code == 200
	assert created.status_code == 403
	assert created.json()["code"] == "forbidden"


@pytest.mark.parametrize(
	"role_id",
	[GUILD, MANAGED, USER_TOP, BOT_TOP, ABOVE_BOT, 404],
	ids=["@everyone", "managed", "the user's top role", "the bot's top role", "above the bot", "unknown"],
)
async def test_manager_cannot_hand_out_roles_they_or_the_bot_cannot_manage(api, discord, events, role_id):
	auth = await sign_in(api)
	body = select(options=[{"role_id": str(RED)}, {"role_id": str(role_id)}])

	response = await api.client.post(DASHBOARD, json=body, headers=auth)

	assert response.status_code == 422
	assert response.json()["code"] == "invalid_role"
	assert await events.drain() == []


async def test_the_owner_may_hand_out_roles_above_their_own_but_still_below_the_bot(api, discord):
	discord.users["access"]["id"] = str(OWNER)
	discord.guilds["access"][0]["owner"] = True
	auth = await sign_in(api)

	allowed = await api.client.post(DASHBOARD, json=select(options=[{"role_id": str(USER_TOP)}]), headers=auth)
	refused = await api.client.post(DASHBOARD, json=select("other", options=[{"role_id": str(BOT_TOP)}]), headers=auth)

	assert allowed.status_code == 201, allowed.text
	assert refused.json()["code"] == "invalid_role"


@pytest.mark.parametrize(
	("overrides", "code"),
	[
		({"channel_id": str(VOICE)}, "invalid_channel"),
		({"channel_id": "404"}, "invalid_channel"),
		({"options": [{"role_id": str(RED), "emoji": "987654321098765432"}]}, "invalid_emoji"),
	],
)
async def test_manager_cannot_use_a_channel_or_emoji_the_guild_does_not_have(api, discord, overrides, code):
	auth = await sign_in(api)

	response = await api.client.post(DASHBOARD, json=reactions(**overrides), headers=auth)

	assert response.status_code == 422
	assert response.json()["code"] == code


async def test_manager_may_use_a_guild_emoji(api, discord):
	auth = await sign_in(api)

	response = await api.client.post(
		DASHBOARD, json=reactions(options=[{"role_id": str(RED), "emoji": str(EMOJI)}]), headers=auth
	)

	assert response.status_code == 201, response.text
