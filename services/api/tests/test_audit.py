from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import fakeredis
import httpx
import pytest
from app.audit import actor_scope, get_actor, reset_actor, set_actor
from app.config import Settings
from app.dashboard.access import BAN_MEMBERS, MANAGE_GUILD
from app.db import create_pool, snowflake
from app.main import create_app
from app.state import AppState, assemble
from cryptography.fernet import Fernet
from tests.conftest import INTERNAL_TOKEN, Api

pytestmark = pytest.mark.db

GUILD, OTHER_GUILD = 200, 300
TEXT, OTHER_TEXT = 2001, 2003
ACTOR_A, ACTOR_B = 111111111111111111, 222222222222222222
DASH_USER = 1234567890123456789
TARGET_USER = 9876543210987654321
OWNER_1, OWNER_2 = 11, 22
MESSAGE, AUTHOR, POST = 7000, 50, 8000
REDIRECT = "https://dashboard.example/callback"


@pytest.fixture
def discord(api: Api):
	fake = api.discord
	fake.codes["code"] = "access"
	fake.users["access"] = {"id": str(DASH_USER), "username": "alice", "global_name": "Alice", "avatar": None}
	fake.guilds["access"] = [
		{
			"id": str(GUILD),
			"name": "Managed",
			"icon": None,
			"owner": False,
			"permissions": str(MANAGE_GUILD | BAN_MEMBERS),
		},
	]
	fake.bot_guilds = {GUILD, OTHER_GUILD}
	fake.channels = {
		TEXT: {"id": str(TEXT), "guild_id": str(GUILD), "type": 0},
		OTHER_TEXT: {"id": str(OTHER_TEXT), "guild_id": str(GUILD), "type": 0},
	}
	return fake


async def sign_in(api: Api) -> dict[str, str]:
	response = await api.client.post("/dashboard/auth/exchange", json={"code": "code", "redirect_uri": REDIRECT})
	assert response.status_code == 200, response.text
	return {"Authorization": f"Bearer {response.json()['token']}"}


def internal_headers(api: Api, actor_id: int | None = None) -> dict[str, str]:
	if actor_id is None:
		return api.internal
	return {**api.internal, "X-Fm01-Actor": str(actor_id)}


async def test_internal_puts_stamp_and_update_audit_actor_and_timestamps(api: Api):
	url = f"/internal/guilds/{GUILD}/settings/prefix"

	first = await api.client.put(url, json={"prefix": "!", "mention": True}, headers=internal_headers(api, ACTOR_A))
	assert first.status_code == 200
	row1 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM guilds WHERE guild_id = $1", GUILD
	)
	assert row1 is not None
	assert row1["created_at"] == row1["updated_at"]
	assert snowflake(row1["created_by"]) == ACTOR_A
	assert snowflake(row1["updated_by"]) == ACTOR_A

	await asyncio.sleep(0.01)
	second = await api.client.put(url, json={"prefix": "?", "mention": False}, headers=internal_headers(api, ACTOR_B))
	assert second.status_code == 200
	row2 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM guilds WHERE guild_id = $1", GUILD
	)
	assert row2 is not None
	assert row2["created_at"] == row1["created_at"]
	assert row2["updated_at"] > row1["updated_at"]
	assert snowflake(row2["created_by"]) == ACTOR_A
	assert snowflake(row2["updated_by"]) == ACTOR_B


async def test_automated_write_clears_updated_by_while_preserving_created_by(api: Api):
	base = f"/internal/guilds/{GUILD}/settings/bear-trap"

	res = await api.client.put(base, json={"channel_id": str(TEXT)}, headers=internal_headers(api, ACTOR_A))
	assert res.status_code == 200
	row1 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM bear_trap WHERE guild_id = $1", GUILD
	)
	assert row1 is not None
	assert snowflake(row1["created_by"]) == ACTOR_A
	assert snowflake(row1["updated_by"]) == ACTOR_A

	await asyncio.sleep(0.01)
	msg_res = await api.client.put(
		f"{base}/message",
		json={"message_channel_id": str(TEXT), "message_id": "555"},
		headers=internal_headers(api),
	)
	assert msg_res.status_code == 200
	row2 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM bear_trap WHERE guild_id = $1", GUILD
	)
	assert row2 is not None
	assert row2["created_at"] == row1["created_at"]
	assert row2["updated_at"] > row1["updated_at"]
	assert snowflake(row2["created_by"]) == ACTOR_A
	assert row2["updated_by"] is None

	await asyncio.sleep(0.01)
	res2 = await api.client.put(base, json={"channel_id": str(OTHER_TEXT)}, headers=internal_headers(api, ACTOR_B))
	assert res2.status_code == 200
	await asyncio.sleep(0.01)
	kick_res = await api.client.post(f"{base}/kicks", headers=internal_headers(api))
	assert kick_res.status_code == 200
	row3 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM bear_trap WHERE guild_id = $1", GUILD
	)
	assert row3 is not None
	assert row3["created_at"] == row1["created_at"]
	assert row3["updated_at"] > row2["updated_at"]
	assert snowflake(row3["created_by"]) == ACTOR_A
	assert row3["updated_by"] is None


async def test_dashboard_writes_stamp_session_user_id(api: Api, discord):
	auth = await sign_in(api)

	prefix_res = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/prefix",
		json={"prefix": "$", "mention": False},
		headers={**auth, "X-Fm01-Actor": str(ACTOR_A)},
	)
	assert prefix_res.status_code == 200
	prefix_row = await api.db.fetchrow("SELECT created_by, updated_by FROM guilds WHERE guild_id = $1", GUILD)
	assert prefix_row is not None
	assert snowflake(prefix_row["created_by"]) == DASH_USER
	assert snowflake(prefix_row["updated_by"]) == DASH_USER

	trap_res = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/bear-trap",
		json={"channel_id": str(TEXT)},
		headers=auth,
	)
	assert trap_res.status_code == 200
	trap_row = await api.db.fetchrow("SELECT created_by, updated_by FROM bear_trap WHERE guild_id = $1", GUILD)
	assert trap_row is not None
	assert snowflake(trap_row["created_by"]) == DASH_USER
	assert snowflake(trap_row["updated_by"]) == DASH_USER

	board_res = await api.client.post(
		f"/internal/guilds/{GUILD}/settings/starboards",
		json={"name": "starboard", "channel_id": str(TEXT), "threshold": 1},
		headers=api.internal,
	)
	assert board_res.status_code == 201
	await api.client.post(
		f"/internal/guilds/{GUILD}/starboard/seeds",
		json={
			"message_id": str(MESSAGE),
			"channel_id": str(OTHER_TEXT),
			"author_id": str(AUTHOR),
			"emoji": "⭐",
			"user_ids": ["1"],
		},
		headers=api.internal,
	)
	await api.client.put(
		f"/internal/guilds/{GUILD}/starboard/posts",
		json={"board": "starboard", "message_id": str(MESSAGE), "post_channel_id": str(TEXT), "post_id": str(POST)},
		headers=api.internal,
	)
	await api.client.post(
		f"/internal/guilds/{GUILD}/starboard/posts/deleted",
		json={"message_ids": [str(POST)]},
		headers=api.internal,
	)
	before_entry = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by, blocked FROM starboard_entries WHERE message_id = $1",
		MESSAGE,
	)
	assert before_entry is not None
	assert before_entry["blocked"] is True
	assert before_entry["created_by"] is None
	assert before_entry["updated_by"] is None

	await asyncio.sleep(0.01)
	unblock_res = await api.client.delete(
		f"/dashboard/guilds/{GUILD}/settings/starboards/starboard/blocks/{MESSAGE}",
		headers=auth,
	)
	assert unblock_res.status_code == 204
	after_entry = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by, blocked FROM starboard_entries WHERE message_id = $1",
		MESSAGE,
	)
	assert after_entry is not None
	assert after_entry["blocked"] is False
	assert after_entry["created_at"] == before_entry["created_at"]
	assert after_entry["updated_at"] > before_entry["updated_at"]
	assert after_entry["created_by"] is None
	assert snowflake(after_entry["updated_by"]) == DASH_USER


async def test_get_prefix_on_existing_guild_does_not_bump_updated_at_or_updated_by(api: Api, discord):
	auth = await sign_in(api)
	put_res = await api.client.put(
		f"/internal/guilds/{GUILD}/settings/prefix",
		json={"prefix": "!", "mention": True},
		headers=internal_headers(api, ACTOR_A),
	)
	assert put_res.status_code == 200
	before = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM guilds WHERE guild_id = $1", GUILD
	)
	assert before is not None

	await asyncio.sleep(0.01)
	assert (
		await api.client.get(
			f"/internal/guilds/{GUILD}/settings/prefix",
			headers=internal_headers(api, ACTOR_B),
		)
	).status_code == 200
	assert (
		await api.client.get(
			f"/internal/guilds/{GUILD}/settings/prefix",
			headers=internal_headers(api),
		)
	).status_code == 200
	assert (
		await api.client.get(
			f"/dashboard/guilds/{GUILD}/settings/prefix",
			headers=auth,
		)
	).status_code == 200

	after = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM guilds WHERE guild_id = $1", GUILD
	)
	assert after == before

	missing_res = await api.client.get(
		f"/internal/guilds/{OTHER_GUILD}/settings/prefix",
		headers=internal_headers(api, ACTOR_A),
	)
	assert missing_res.status_code == 200
	created = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM guilds WHERE guild_id = $1", OTHER_GUILD
	)
	assert created is not None
	assert snowflake(created["created_by"]) == ACTOR_A
	assert snowflake(created["updated_by"]) == ACTOR_A

	await asyncio.sleep(0.01)
	assert (
		await api.client.get(f"/internal/guilds/{OTHER_GUILD}/settings/prefix", headers=internal_headers(api))
	).status_code == 200
	assert (
		await api.db.fetchrow(
			"SELECT created_at, updated_at, created_by, updated_by FROM guilds WHERE guild_id = $1", OTHER_GUILD
		)
		== created
	)


async def test_empty_patch_via_upsert_does_not_bump_updated_at_or_updated_by(api: Api, discord):
	auth = await sign_in(api)
	tickets_url = f"/internal/guilds/{GUILD}/settings/tickets"

	first = await api.client.patch(tickets_url, json={"max_tickets": 3}, headers=internal_headers(api, ACTOR_A))
	assert first.status_code == 200
	before_tickets = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM ticket_config WHERE guild_id = $1", GUILD
	)
	assert before_tickets is not None

	await asyncio.sleep(0.01)
	empty_with_actor = await api.client.patch(tickets_url, json={}, headers=internal_headers(api, ACTOR_B))
	assert empty_with_actor.status_code == 200
	empty_without_actor = await api.client.patch(tickets_url, json={}, headers=internal_headers(api))
	assert empty_without_actor.status_code == 200
	assert (
		await api.db.fetchrow(
			"SELECT created_at, updated_at, created_by, updated_by FROM ticket_config WHERE guild_id = $1", GUILD
		)
		== before_tickets
	)

	levels_url = f"/internal/guilds/{OTHER_GUILD}/settings/leveling"
	created_level = await api.client.patch(levels_url, json={}, headers=internal_headers(api, ACTOR_A))
	assert created_level.status_code == 200
	level_row = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM level_config WHERE guild_id = $1", OTHER_GUILD
	)
	assert level_row is not None
	assert snowflake(level_row["created_by"]) == ACTOR_A
	assert snowflake(level_row["updated_by"]) == ACTOR_A

	await asyncio.sleep(0.01)
	assert (await api.client.patch(levels_url, json={}, headers=internal_headers(api, ACTOR_B))).status_code == 200
	assert (
		await api.db.fetchrow(
			"SELECT created_at, updated_at, created_by, updated_by FROM level_config WHERE guild_id = $1", OTHER_GUILD
		)
		== level_row
	)

	greeting_internal = f"/internal/guilds/{GUILD}/settings/greetings/join"
	assert (
		await api.client.patch(greeting_internal, json={"message": "welcome"}, headers=internal_headers(api, ACTOR_A))
	).status_code == 200
	before_greeting = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM join_config WHERE guild_id = $1", GUILD
	)
	assert before_greeting is not None
	await asyncio.sleep(0.01)
	dash_empty = await api.client.patch(f"/dashboard/guilds/{GUILD}/settings/greetings/join", json={}, headers=auth)
	assert dash_empty.status_code == 200
	assert (
		await api.db.fetchrow(
			"SELECT created_at, updated_at, created_by, updated_by FROM join_config WHERE guild_id = $1", GUILD
		)
		== before_greeting
	)


async def test_cases_strict_http_boundary_ignores_body_moderator_without_actor_header(api: Api):
	res = await api.client.post(
		f"/internal/guilds/{GUILD}/cases",
		json={
			"case_id": "9001",
			"type": 1,
			"user_id": "10",
			"moderator_id": "777",
			"reason": "spam",
			"expires": None,
			"message": None,
			"active": True,
			"created": "2026-01-01T00:00:00+00:00",
		},
		headers=api.internal,
	)
	assert res.status_code == 201
	row = await api.db.fetchrow("SELECT moderator_id, created_by, updated_by FROM cases WHERE case_id = $1", 9001)
	assert row is not None
	assert snowflake(row["moderator_id"]) == 777
	assert row["created_by"] is None
	assert row["updated_by"] is None


async def test_blacklist_preserves_body_created_by_while_tracking_actor_in_updated_by(api: Api):
	url = f"/internal/blacklist/user/{TARGET_USER}"

	first = await api.client.put(
		url, json={"created_by": str(OWNER_1), "reason": "spam"}, headers=internal_headers(api, ACTOR_A)
	)
	assert first.status_code == 200
	row1 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM blacklist WHERE kind = 'user' AND target_id = $1",
		TARGET_USER,
	)
	assert row1 is not None
	assert row1["created_at"] == row1["updated_at"]
	assert snowflake(row1["created_by"]) == OWNER_1
	assert snowflake(row1["updated_by"]) == ACTOR_A

	await asyncio.sleep(0.01)
	second = await api.client.put(
		url, json={"created_by": str(OWNER_2), "reason": "abuse"}, headers=internal_headers(api, ACTOR_B)
	)
	assert second.status_code == 200
	row2 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM blacklist WHERE kind = 'user' AND target_id = $1",
		TARGET_USER,
	)
	assert row2 is not None
	assert row2["created_at"] == row1["created_at"]
	assert row2["updated_at"] > row1["updated_at"]
	assert snowflake(row2["created_by"]) == OWNER_2
	assert snowflake(row2["updated_by"]) == ACTOR_B

	await asyncio.sleep(0.01)
	third = await api.client.put(
		url, json={"created_by": str(OWNER_1), "reason": "auto"}, headers=internal_headers(api)
	)
	assert third.status_code == 200
	row3 = await api.db.fetchrow(
		"SELECT created_at, updated_at, created_by, updated_by FROM blacklist WHERE kind = 'user' AND target_id = $1",
		TARGET_USER,
	)
	assert row3 is not None
	assert row3["created_at"] == row1["created_at"]
	assert row3["updated_at"] > row2["updated_at"]
	assert snowflake(row3["created_by"]) == OWNER_1
	assert row3["updated_by"] is None


@pytest.mark.parametrize("bad_actor", ["not-a-snowflake", "-1", "99999999999999999999999", "true"])
async def test_invalid_actor_header_returns_422_after_auth_and_401_without_auth(api: Api, bad_actor: str):
	url = f"/internal/guilds/{GUILD}/settings/prefix"

	authed = await api.client.put(
		url,
		json={"prefix": "!", "mention": True},
		headers={**api.internal, "X-Fm01-Actor": bad_actor},
	)
	assert authed.status_code == 422
	assert authed.json()["code"] == "invalid_request"

	for bad_auth in (
		{"X-Fm01-Actor": bad_actor},
		{"Authorization": "Bearer wrong", "X-Fm01-Actor": bad_actor},
	):
		unauthed = await api.client.put(url, json={"prefix": "!", "mention": True}, headers=bad_auth)
		assert unauthed.status_code == 401
		assert unauthed.json()["code"] == "unauthorized"


async def test_single_connection_pool_never_leaks_actor_across_requests_or_queries(postgres_dsn: str):
	pool = await create_pool(postgres_dsn, min_size=1, max_size=1)
	tables = await pool.fetch(
		"SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
	)
	if tables:
		names = ", ".join(f'"{row["tablename"]}"' for row in tables)
		await pool.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")

	redis = fakeredis.FakeAsyncRedis()
	config = Settings(
		database_url="unused",
		redis_url="unused",
		internal_token=INTERNAL_TOKEN,
		discord_client_id="client-id",
		discord_client_secret="client-secret",
		discord_bot_token="bot-token",
		session_key=Fernet.generate_key().decode(),
		status_sampler=False,
	)
	try:
		with actor_scope(42):
			pid1 = await pool.fetchval("SELECT pg_backend_pid()")
			await pool.execute(
				"INSERT INTO guilds (guild_id, prefix, mention) VALUES ($1, '!', true)",
				GUILD,
			)
		pid2 = await pool.fetchval("SELECT pg_backend_pid()")
		assert pid2 == pid1
		leaked_guc = await pool.fetchval("SELECT current_setting('app.actor_id', true)")
		assert leaked_guc in ("", None)
		await pool.execute("UPDATE guilds SET prefix = '?' WHERE guild_id = $1", GUILD)
		direct_row = await pool.fetchrow("SELECT created_by, updated_by FROM guilds WHERE guild_id = $1", GUILD)
		assert direct_row is not None
		assert snowflake(direct_row["created_by"]) == 42
		assert direct_row["updated_by"] is None

		@asynccontextmanager
		async def state(cfg: Settings) -> AsyncGenerator[AppState]:
			async with httpx.AsyncClient() as http:
				yield assemble(cfg, pool, redis, http)

		app = create_app(config, state)
		async with app.router.lifespan_context(app):
			transport = httpx.ASGITransport(app=app)
			async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
				res1 = await client.put(
					f"/internal/guilds/{OTHER_GUILD}/settings/prefix",
					json={"prefix": "!", "mention": True},
					headers={"Authorization": f"Bearer {INTERNAL_TOKEN}", "X-Fm01-Actor": "42"},
				)
				assert res1.status_code == 200
				assert get_actor() is None

				outer = set_actor(999)
				try:
					res2 = await client.put(
						f"/internal/guilds/{OTHER_GUILD}/settings/prefix",
						json={"prefix": ".", "mention": False},
						headers={"Authorization": f"Bearer {INTERNAL_TOKEN}"},
					)
					assert res2.status_code == 200
					assert get_actor() == 999
				finally:
					reset_actor(outer)

		http_row = await pool.fetchrow("SELECT created_by, updated_by FROM guilds WHERE guild_id = $1", OTHER_GUILD)
		assert http_row is not None
		assert snowflake(http_row["created_by"]) == 42
		assert http_row["updated_by"] is None
	finally:
		await redis.aclose()
		await pool.close()
