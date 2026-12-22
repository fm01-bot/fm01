"""The first setup: offered when the bot joins a guild without settings, until someone finishes or skips it."""

from __future__ import annotations

import pytest
from api import ErrorCode
from app.dashboard.access import MANAGE_GUILD
from app.settings.store import SETTINGS_TABLES

pytestmark = pytest.mark.db

GUILD = 2222


async def _pending(api) -> bool:
	return await api.db.fetchval("SELECT first_setup_pending FROM guilds WHERE guild_id = $1", GUILD)


async def _join(api) -> None:
	response = await api.client.post(f"/internal/guilds/{GUILD}/settings/first-setup", headers=api.internal)
	assert response.status_code == 204


async def test_guilds_without_a_join_have_no_first_setup(api):
	await api.client.get(f"/internal/guilds/{GUILD}/settings/prefix", headers=api.internal)

	assert await _pending(api) is False


async def test_joining_a_guild_without_settings_starts_the_first_setup(api):
	await api.client.get(f"/internal/guilds/{GUILD}/settings/prefix", headers=api.internal)
	await _join(api)

	assert await _pending(api) is True


@pytest.mark.parametrize(
	("path", "body"),
	[
		("prefix", {"prefix": "$", "mention": True}),
		("prefix", {"prefix": "?!", "mention": False}),
		("locale", {"locale": "hu"}),
		("suggestions", {"channel_id": "5", "threads": False}),
	],
)
async def test_joining_a_guild_with_settings_does_not_start_the_first_setup(api, path, body):
	await api.client.put(f"/internal/guilds/{GUILD}/settings/{path}", json=body, headers=api.internal)
	await _join(api)

	assert await _pending(api) is False


async def test_every_guild_table_is_classified_as_settings_or_records(api):
	"""A new guild table has to be added here or to ``SETTINGS_TABLES``, or a re-invited guild gets the first setup."""
	records = {
		"afk",
		"cases",
		"economy",
		"giveaways",
		"guilds",
		"messages",
		"reminders",
		"snapshots",
		"starboard_messages",
		"starboard_stars",
		"suggestion_votes",
		"suggestions",
		"temp_roles",
		"tickets",
		"user_levels",
	}
	rows = await api.db.fetch(
		"SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' AND column_name = 'guild_id'"
	)

	assert {row["table_name"] for row in rows} == records | set(SETTINGS_TABLES)


async def test_the_dashboard_shows_the_first_setup_until_it_is_finished(api):
	api.discord.codes["code"] = "access"
	api.discord.users["access"] = {"id": "1", "username": "alice", "global_name": None, "avatar": None}
	api.discord.guilds["access"] = [
		{"id": str(GUILD), "name": "New", "icon": None, "owner": False, "permissions": str(MANAGE_GUILD)}
	]
	api.discord.bot_guilds = {GUILD}
	await api.redis.sadd("fm01:bot:guilds", str(GUILD))
	grant = await api.client.post("/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://x/cb"})
	auth = {"Authorization": f"Bearer {grant.json()['token']}"}
	await _join(api)

	async def shown() -> bool:
		return (await api.client.get("/dashboard/guilds", headers=auth)).json()[0]["first_setup_pending"]

	assert await shown() is True
	# Saving is several requests. The setup has to survive a failure between them.
	await api.client.put(f"/dashboard/guilds/{GUILD}/settings/locale", json={"locale": "hu"}, headers=auth)
	assert await shown() is True

	response = await api.client.delete(f"/dashboard/guilds/{GUILD}/settings/first-setup", headers=auth)
	assert response.status_code == 204
	assert await shown() is False


async def test_only_managers_can_finish_the_first_setup(api):
	response = await api.client.delete(f"/dashboard/guilds/{GUILD}/settings/first-setup")

	assert response.json()["code"] == ErrorCode.UNAUTHORIZED
