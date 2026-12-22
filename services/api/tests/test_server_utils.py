"""API tests for server stats channels, personal reminders, and Hungarian Community-only name days."""

from __future__ import annotations

import datetime

import pytest
from app.dashboard.access import MANAGE_GUILD

pytestmark = pytest.mark.db

GUILD = 400
USER = 10


@pytest.fixture
def discord(api):
	fake = api.discord
	fake.codes["code"] = "access"
	fake.users["access"] = {"id": str(USER), "username": "alice", "global_name": None, "avatar": None}
	fake.guilds["access"] = [
		{"id": str(GUILD), "name": "Test", "icon": None, "owner": True, "permissions": str(MANAGE_GUILD)}
	]
	fake.bot_guilds = {GUILD}
	return fake


async def _sign_in(api) -> dict[str, str]:
	resp = await api.client.post(
		"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dashboard.example/callback"}
	)
	assert resp.status_code == 200
	return {"Authorization": f"Bearer {resp.json()['token']}"}


async def test_server_stats_and_reminders_round_trip(api, events):
	stats_body = {"channels": [{"channel_id": "100", "metric": "members", "template": "Members: {count}"}]}
	saved = await api.client.put(
		f"/internal/guilds/{GUILD}/settings/server-stats", json=stats_body, headers=api.internal
	)
	assert saved.status_code == 200
	listed = (await api.client.get("/internal/settings/server-stats", headers=api.internal)).json()
	assert listed == [{"guild_id": str(GUILD), **stats_body}]

	remind_at = (
		(datetime.datetime.now(tz=datetime.UTC) + datetime.timedelta(hours=1)).isoformat().replace("+00:00", "Z")
	)
	created = await api.client.post(
		"/internal/reminders",
		json={
			"user_id": "55",
			"guild_id": str(GUILD),
			"channel_id": "200",
			"content": "check oven",
			"remind_at": remind_at,
		},
		headers=api.internal,
	)
	assert created.status_code == 201
	rid = created.json()["id"]

	pending = (await api.client.get("/internal/reminders/pending", headers=api.internal)).json()
	assert [r["id"] for r in pending] == [rid]

	deleted = await api.client.delete(f"/internal/reminders/{rid}", headers=api.internal)
	assert deleted.status_code == 204
	assert (await api.client.get(f"/internal/reminders/{rid}", headers=api.internal)).status_code == 404
	assert [e["key"] for e in await events.drain()] == ["server_stats"]


async def test_dashboard_namedays_requires_hungarian_community_guild(api, discord):
	auth = await _sign_in(api)

	# Non-community English guild -> forbidden
	discord.guild_locales[GUILD] = "en-US"
	discord.guild_features[GUILD] = []
	denied_en = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/namedays",
		json={"enabled": True, "channel_id": "123"},
		headers=auth,
	)
	assert denied_en.status_code == 403

	# Hungarian non-community guild -> forbidden
	discord.guild_locales[GUILD] = "hu"
	discord.guild_features[GUILD] = []
	denied_non_comm = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/namedays",
		json={"enabled": True, "channel_id": "123"},
		headers=auth,
	)
	assert denied_non_comm.status_code == 403

	# Hungarian Community guild -> allowed
	discord.guild_locales[GUILD] = "hu"
	discord.guild_features[GUILD] = ["COMMUNITY"]
	allowed = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/namedays",
		json={"enabled": True, "channel_id": "123"},
		headers=auth,
	)
	assert allowed.status_code == 200
	assert allowed.json()["enabled"] is True

	fetched = await api.client.get(f"/dashboard/guilds/{GUILD}/settings/namedays", headers=auth)
	assert fetched.status_code == 200
	assert fetched.json()["channel_id"] == "123"

	marked = await api.client.post(
		f"/internal/guilds/{GUILD}/settings/namedays/sent",
		json={"sent_date": "2026-12-03"},
		headers=api.internal,
	)
	assert marked.status_code == 204
	after_mark = (await api.client.get(f"/dashboard/guilds/{GUILD}/settings/namedays", headers=auth)).json()
	assert after_mark["last_sent_date"] == "2026-12-03"

	dash_stats = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/server-stats",
		json={"channels": [{"channel_id": "100", "metric": "members", "template": "Members: {count}"}]},
		headers=auth,
	)
	assert dash_stats.status_code == 200
	assert (await api.client.get(f"/dashboard/guilds/{GUILD}/settings/server-stats", headers=auth)).json() == {
		"channels": [{"channel_id": "100", "metric": "members", "template": "Members: {count}"}]
	}

	# Entries without channel_id create a locked voice channel on Discord and persist its new ID.
	auto_stats = await api.client.put(
		f"/dashboard/guilds/{GUILD}/settings/server-stats",
		json={
			"channels": [
				{"channel_id": "100", "metric": "members", "template": "Members: {count}"},
				{"metric": "online", "template": "Online: {count}"},
			]
		},
		headers=auth,
	)
	assert auto_stats.status_code == 200
	saved_channels = auto_stats.json()["channels"]
	assert len(saved_channels) == 2
	assert saved_channels[0]["channel_id"] == "100"
	created_id = saved_channels[1]["channel_id"]
	assert len(discord.created_channels) == 1
	assert discord.created_channels[0]["id"] == created_id
	assert discord.created_channels[0]["type"] == 2
	assert discord.created_channels[0]["name"] == "Online: 0"
	assert discord.created_channels[0]["permission_overwrites"] == [{"id": str(GUILD), "type": 0, "deny": str(1 << 20)}]

	# Dashboard GET /settings/locale includes the guild's Discord preferred_locale.
	loc = await api.client.get(f"/dashboard/guilds/{GUILD}/settings/locale", headers=auth)
	assert loc.status_code == 200
	assert loc.json() == {"locale": None, "server_locale": "hu"}
