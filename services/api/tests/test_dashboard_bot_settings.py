"""Dashboard API: logging, AutoMod, join and leave messages, and tickets."""

from __future__ import annotations

import asyncio

import pytest
from api import (
	ALL_LOG_MODULES,
	DEFAULT_AUTOMOD_CASE_DURATION_SECONDS,
	LOG_MODULES,
)
from app.dashboard.access import ADMINISTRATOR, BAN_MEMBERS, KICK_MEMBERS, MANAGE_GUILD, MODERATE_MEMBERS

pytestmark = pytest.mark.db

USER_ID = 1234567890123456789
GUILD = 100
OTHER_GUILD = 200
MEMBER_GUILD = 300
NO_BOT_GUILD = 400
REDIRECT = "https://dashboard.example/callback"

TEXT_CH = 501
TEXT_CH_2 = 502
EXCLUDED_CH = 503
OTHER_GUILD_CH = 599
CATEGORY_CH = 601
ROLE_ID = 701


@pytest.fixture
def discord(api):
	fake = api.discord
	fake.codes["code"] = "access-1"
	fake.users["access-1"] = {"id": str(USER_ID), "username": "alice", "global_name": "Alice", "avatar": None}
	fake.guilds["access-1"] = [
		{"id": str(GUILD), "name": "Managed", "icon": None, "owner": True, "permissions": "0"},
		{"id": str(OTHER_GUILD), "name": "Other", "icon": None, "owner": True, "permissions": "0"},
		{"id": str(MEMBER_GUILD), "name": "Member", "icon": None, "owner": False, "permissions": "1024"},
		{"id": str(NO_BOT_GUILD), "name": "NoBot", "icon": None, "owner": False, "permissions": str(ADMINISTRATOR)},
	]
	fake.bot_guilds = {GUILD, OTHER_GUILD, MEMBER_GUILD}
	fake.channels = {
		TEXT_CH: {"id": str(TEXT_CH), "guild_id": str(GUILD), "name": "logs", "type": 0},
		TEXT_CH_2: {"id": str(TEXT_CH_2), "guild_id": str(GUILD), "name": "mod-logs", "type": 0},
		EXCLUDED_CH: {"id": str(EXCLUDED_CH), "guild_id": str(GUILD), "name": "staff", "type": 0},
		CATEGORY_CH: {"id": str(CATEGORY_CH), "guild_id": str(GUILD), "name": "Tickets", "type": 4},
		OTHER_GUILD_CH: {"id": str(OTHER_GUILD_CH), "guild_id": str(OTHER_GUILD), "name": "other", "type": 0},
	}
	fake.roles = {
		GUILD: [
			{"id": str(GUILD), "name": "@everyone", "permissions": str(MANAGE_GUILD)},
			{"id": str(ROLE_ID), "name": "Support", "permissions": "0"},
		]
	}
	return fake


def _dash_event(key: str, guild_id: int = GUILD) -> dict[str, object]:
	return {"type": "INVALIDATE_SETTING", "key": key, "guild_id": str(guild_id), "origin": None}


async def test_dashboard_settings_auth_and_permissions(api, discord):
	unauth = await api.client.get(f"/dashboard/guilds/{GUILD}/settings/log/config")
	assert unauth.status_code == 401

	auth = await api.sign_in()
	for path in (
		f"/dashboard/guilds/{MEMBER_GUILD}/settings/log/config",
		f"/dashboard/guilds/{MEMBER_GUILD}/settings/automod/config",
		f"/dashboard/guilds/{MEMBER_GUILD}/settings/greetings/join",
		f"/dashboard/guilds/{MEMBER_GUILD}/settings/tickets/config",
		f"/dashboard/guilds/{MEMBER_GUILD}/tickets",
	):
		res = await api.client.get(path, headers=auth)
		assert res.status_code == 403
		assert res.json()["code"] == "forbidden"

	res = await api.client.get(f"/dashboard/guilds/{NO_BOT_GUILD}/settings/automod/config", headers=auth)
	assert res.status_code == 404


async def test_log_config_patch_clear_and_delete(api, discord, events):
	auth = await api.sign_in()
	base = f"/dashboard/guilds/{GUILD}/settings/log"

	initial = await api.client.get(f"{base}/config", headers=auth)
	assert initial.status_code == 200
	assert initial.json() == {
		"enabled": False,
		"channel_id": None,
		"channels": {},
		"modules": [ALL_LOG_MODULES],
		"excluded_channels": [],
	}
	assert (await api.client.get(f"/internal/guilds/{GUILD}/settings/log", headers=api.internal)).json() is None

	created = await api.client.patch(
		f"{base}/config",
		headers=auth,
		json={
			"channel_id": str(TEXT_CH),
			"excluded_channels": [str(EXCLUDED_CH), str(EXCLUDED_CH)],
		},
	)
	assert created.status_code == 200
	assert created.json() == {
		"enabled": True,
		"channel_id": str(TEXT_CH),
		"channels": {},
		"modules": [ALL_LOG_MODULES],
		"excluded_channels": [str(EXCLUDED_CH)],
	}
	assert await events.drain() == [_dash_event("log")]

	cleared = await api.client.patch(
		f"{base}/config",
		headers=auth,
		json={"channel_id": None, "enabled": None, "excluded_channels": None},
	)
	assert cleared.status_code == 200
	assert cleared.json() == {
		"enabled": True,
		"channel_id": None,
		"channels": {},
		"modules": [ALL_LOG_MODULES],
		"excluded_channels": [str(EXCLUDED_CH)],
	}
	assert await events.drain() == [_dash_event("log")]

	deleted = await api.client.delete(f"{base}/config", headers=auth)
	assert deleted.status_code == 204
	assert await events.drain() == [_dash_event("log")]
	after_delete = await api.client.get(f"{base}/config", headers=auth)
	assert after_delete.json()["enabled"] is False


async def test_log_config_validation_and_event_channels(api, discord, events):
	auth = await api.sign_in()
	base = f"/dashboard/guilds/{GUILD}/settings/log"

	bad_ch = await api.client.patch(f"{base}/config", headers=auth, json={"channel_id": str(OTHER_GUILD_CH)})
	assert bad_ch.status_code == 422
	assert bad_ch.json()["code"] == "invalid_channel"

	bad_excl = await api.client.patch(f"{base}/config", headers=auth, json={"excluded_channels": ["999999"]})
	assert bad_excl.status_code == 422
	assert bad_excl.json()["code"] == "invalid_channel"

	bad_ev = await api.client.put(f"{base}/channels/not_an_event", headers=auth, json={"channel_id": str(TEXT_CH)})
	assert bad_ev.status_code == 422
	assert bad_ev.json()["code"] == "invalid_request"

	bad_ev_ch = await api.client.put(
		f"{base}/channels/on_message_delete", headers=auth, json={"channel_id": str(OTHER_GUILD_CH)}
	)
	assert bad_ev_ch.status_code == 422
	assert bad_ev_ch.json()["code"] == "invalid_channel"

	ok1 = await api.client.put(f"{base}/channels/on_message_delete", headers=auth, json={"channel_id": str(TEXT_CH)})
	assert ok1.status_code == 200
	assert ok1.json()["channels"] == {"on_message_delete": str(TEXT_CH)}

	ok2 = await api.client.put(f"{base}/channels/on_message_edit", headers=auth, json={"channel_id": str(TEXT_CH_2)})
	assert ok2.status_code == 200
	assert ok2.json()["channels"] == {
		"on_message_delete": str(TEXT_CH),
		"on_message_edit": str(TEXT_CH_2),
	}

	cleared = await api.client.put(f"{base}/channels/on_message_delete", headers=auth, json={"channel_id": None})
	assert cleared.status_code == 200
	assert cleared.json()["channels"] == {"on_message_edit": str(TEXT_CH_2)}
	assert len(await events.drain()) == 3


async def test_log_modules_wildcard_and_partial_updates(api, discord, events):
	auth = await api.sign_in()
	url = f"/dashboard/guilds/{GUILD}/settings/log/modules"

	keep_all = await api.client.patch(url, headers=auth, json={"enable": ["on_message_delete"], "disable": []})
	assert keep_all.status_code == 200
	assert keep_all.json()["modules"] == [ALL_LOG_MODULES]

	expanded = await api.client.patch(url, headers=auth, json={"enable": [], "disable": ["on_message_delete"]})
	assert expanded.status_code == 200
	expected = sorted(LOG_MODULES - {"on_message_delete"})
	assert expanded.json()["modules"] == expected

	cleared = await api.client.patch(url, headers=auth, json={"enable": ["on_member_join"], "disable": ["*"]})
	assert cleared.status_code == 200
	assert cleared.json()["modules"] == ["on_member_join"]

	restored = await api.client.patch(url, headers=auth, json={"enable": ["*"], "disable": ["on_member_join"]})
	assert restored.status_code == 200
	assert restored.json()["modules"] == [ALL_LOG_MODULES]

	r1, r2 = await asyncio.gather(
		api.client.put(
			f"/dashboard/guilds/{GUILD}/settings/log/channels/on_member_join",
			headers=auth,
			json={"channel_id": str(TEXT_CH)},
		),
		api.client.put(
			f"/dashboard/guilds/{GUILD}/settings/log/channels/on_member_remove",
			headers=auth,
			json={"channel_id": str(TEXT_CH_2)},
		),
	)
	assert r1.status_code == 200 and r2.status_code == 200
	final = (await api.client.get(f"/dashboard/guilds/{GUILD}/settings/log/config", headers=auth)).json()
	assert final["channels"] == {"on_member_join": str(TEXT_CH), "on_member_remove": str(TEXT_CH_2)}
	assert len(await events.drain()) == 6


async def test_automod_defaults_normalization_features_bypasses_and_actions(api, discord, events):
	auth = await api.sign_in()
	base = f"/dashboard/guilds/{GUILD}/settings/automod"

	initial = await api.client.get(f"{base}/config", headers=auth)
	assert initial.status_code == 200
	assert initial.json() == {
		"enabled": False,
		"settings": {
			"rules": {
				"phrase": {"enabled": False, "phrases": []},
				"link": {"enabled": False, "allowlist": []},
				"invite": {"enabled": False, "allowlist": []},
				"spam": {"enabled": False, "max_messages": 5, "window_seconds": 6.0},
				"mention": {"enabled": False, "limit": 5},
				"lines": {"enabled": False, "limit": 15},
			},
			"bypasses": {
				"global": {"channels": [], "categories": [], "users": [], "roles": []},
				"features": {
					feat: {"channels": [], "categories": [], "users": [], "roles": []}
					for feat in ("phrase", "link", "invite", "spam", "mention", "lines")
				},
			},
			"actions": {
				"default": {
					"delete": True,
					"case": None,
				},
				"features": {},
			},
		},
	}

	assert (await api.client.get(f"/internal/guilds/{GUILD}/settings/automod", headers=api.internal)).json() == {
		"enabled": False,
		"settings": {},
	}
	await api.client.put(
		f"/internal/guilds/{GUILD}/settings/automod",
		headers=api.internal,
		json={
			"enabled": True,
			"settings": {
				"rules": {"spam": {"enabled": True}},
				"actions": {
					"default": {
						"delete": False,
						"notify": True,
						"notify_duration": 10,
						"case": "mute",
						"mute_duration": "15m",
					},
					"features": {
						"spam": {"mute_duration": "10m"},
						"link": {"notify": False, "notify_duration": 0},
						"phrase": {"delete": True, "notify": False},
					},
				},
			},
		},
	)
	normalized_partial = (await api.client.get(f"{base}/config", headers=auth)).json()
	assert normalized_partial["enabled"] is True
	assert normalized_partial["settings"]["rules"]["spam"] == {
		"enabled": True,
		"max_messages": 5,
		"window_seconds": 6.0,
	}
	assert normalized_partial["settings"]["actions"] == {
		"default": {
			"delete": False,
			"case": {"type": "mute", "duration_seconds": 900, "reason": None},
		},
		"features": {
			"spam": {"case": {"type": "mute", "duration_seconds": 600, "reason": None}},
			"phrase": {"delete": True},
		},
	}
	await events.drain()

	toggled = await api.client.patch(f"{base}/config", headers=auth, json={"enabled": True})
	assert toggled.status_code == 200
	assert toggled.json()["enabled"] is True

	phrase = await api.client.patch(f"{base}/features/phrase", headers=auth, json={"enabled": True, "phrases": ["bad"]})
	assert phrase.status_code == 200
	assert phrase.json()["settings"]["rules"]["phrase"] == {"enabled": True, "phrases": ["bad"]}

	phrase_null = await api.client.patch(f"{base}/features/phrase", headers=auth, json={"phrases": None})
	assert phrase_null.status_code == 200
	assert phrase_null.json()["settings"]["rules"]["phrase"] == {"enabled": True, "phrases": ["bad"]}

	lines_ok = await api.client.patch(f"{base}/features/lines", headers=auth, json={"limit": 150})
	assert lines_ok.status_code == 200
	assert lines_ok.json()["settings"]["rules"]["lines"] == {"enabled": False, "limit": 150}

	spam_ok = await api.client.patch(
		f"{base}/features/spam", headers=auth, json={"enabled": True, "max_messages": 8, "window_seconds": 4.5}
	)
	assert spam_ok.status_code == 200
	assert spam_ok.json()["settings"]["rules"]["spam"] == {"enabled": True, "max_messages": 8, "window_seconds": 4.5}

	wrong_field = await api.client.patch(f"{base}/features/phrase", headers=auth, json={"allowlist": ["example.com"]})
	assert wrong_field.status_code == 422
	assert wrong_field.json()["code"] == "invalid_request"

	wrong_limit = await api.client.patch(f"{base}/features/mention", headers=auth, json={"limit": 150})
	assert wrong_limit.status_code == 422
	assert wrong_limit.json()["code"] == "invalid_request"

	bad_cat = await api.client.patch(
		f"{base}/bypasses", headers=auth, json={"scope": "global", "categories": [TEXT_CH]}
	)
	assert bad_cat.status_code == 422
	assert bad_cat.json()["code"] == "invalid_channel"

	bad_ch = await api.client.patch(
		f"{base}/bypasses", headers=auth, json={"scope": "global", "channels": [OTHER_GUILD_CH]}
	)
	assert bad_ch.status_code == 422
	assert bad_ch.json()["code"] == "invalid_channel"

	bad_role = await api.client.patch(f"{base}/bypasses", headers=auth, json={"scope": "spam", "roles": ["999999"]})
	assert bad_role.status_code == 422
	assert bad_role.json()["code"] == "invalid_role"

	good_bypass = await api.client.patch(
		f"{base}/bypasses",
		headers=auth,
		json={
			"scope": "global",
			"channels": [str(TEXT_CH)],
			"categories": [str(CATEGORY_CH)],
			"users": ["42"],
			"roles": [str(ROLE_ID)],
		},
	)
	assert good_bypass.status_code == 200
	assert good_bypass.json()["settings"]["bypasses"]["global"] == {
		"channels": [TEXT_CH],
		"categories": [CATEGORY_CH],
		"users": [42],
		"roles": [ROLE_ID],
	}
	keep_bypass = await api.client.patch(f"{base}/bypasses", headers=auth, json={"scope": "global", "channels": []})
	assert keep_bypass.status_code == 200
	assert keep_bypass.json()["settings"]["bypasses"]["global"] == {
		"channels": [],
		"categories": [CATEGORY_CH],
		"users": [42],
		"roles": [ROLE_ID],
	}

	act_default = await api.client.patch(
		f"{base}/actions",
		headers=auth,
		json={"scope": "default", "case": {"type": "mute", "duration_seconds": 600, "reason": "  no spam  "}},
	)
	assert act_default.status_code == 200
	assert act_default.json()["settings"]["actions"]["default"] == {
		"delete": False,
		"case": {"type": "mute", "duration_seconds": 600, "reason": "no spam"},
	}

	act_softban = await api.client.patch(
		f"{base}/actions",
		headers=auth,
		json={"scope": "default", "case": {"type": "softban", "duration_seconds": 3600}},
	)
	assert act_softban.status_code == 200
	assert act_softban.json()["settings"]["actions"]["default"]["case"] == {
		"type": "softban",
		"duration_seconds": None,
		"reason": None,
	}

	act_feature = await api.client.patch(
		f"{base}/actions", headers=auth, json={"scope": "spam", "delete": False, "case": None}
	)
	assert act_feature.status_code == 200
	assert act_feature.json()["settings"]["actions"]["features"]["spam"] == {"delete": False, "case": None}

	act_clear = await api.client.patch(
		f"{base}/actions",
		headers=auth,
		json={"scope": "default", "case": None, "delete": None},
	)
	assert act_clear.status_code == 200
	assert act_clear.json()["settings"]["actions"]["default"] == {"delete": False, "case": None}

	act_legacy_rejected = await api.client.patch(
		f"{base}/actions", headers=auth, json={"scope": "default", "notify": False}
	)
	assert act_legacy_rejected.status_code == 422

	act_mute_missing_duration = await api.client.patch(
		f"{base}/actions", headers=auth, json={"scope": "default", "case": {"type": "mute"}}
	)
	assert act_mute_missing_duration.status_code == 422

	r_link, r_invite = await asyncio.gather(
		api.client.patch(f"{base}/features/link", headers=auth, json={"enabled": True, "allowlist": ["example.com"]}),
		api.client.patch(f"{base}/features/invite", headers=auth, json={"enabled": True, "allowlist": ["fm01"]}),
	)
	assert r_link.status_code == 200 and r_invite.status_code == 200
	latest = (await api.client.get(f"{base}/config", headers=auth)).json()
	assert latest["settings"]["rules"]["link"] == {"enabled": True, "allowlist": ["example.com"]}
	assert latest["settings"]["rules"]["invite"] == {"enabled": True, "allowlist": ["fm01"]}
	assert all(e == _dash_event("automod") for e in await events.drain())


async def test_automod_action_permissions(api, discord, events):
	discord.guilds["access-1"] = [
		{"id": str(GUILD), "name": "Managed", "icon": None, "owner": False, "permissions": str(MANAGE_GUILD)}
	]
	auth = await api.sign_in()
	url = f"/dashboard/guilds/{GUILD}/settings/automod/actions"

	warn_res = await api.client.patch(
		url,
		headers=auth,
		json={"scope": "default", "case": {"type": "warn", "duration_seconds": DEFAULT_AUTOMOD_CASE_DURATION_SECONDS}},
	)
	assert warn_res.status_code == 200
	clear_res = await api.client.patch(url, headers=auth, json={"scope": "default", "case": None})
	assert clear_res.status_code == 200

	for case_payload in (
		{"type": "mute", "duration_seconds": 600},
		{"type": "kick"},
		{"type": "ban"},
		{"type": "softban"},
	):
		denied = await api.client.patch(url, headers=auth, json={"scope": "default", "case": case_payload})
		assert denied.status_code == 403
		assert denied.json()["code"] == "forbidden"

	session_id = await api.db.fetchval("SELECT id FROM dashboard_sessions")
	await api.redis.delete(f"dashboard:guilds:{session_id}")
	discord.guilds["access-1"][0]["permissions"] = str(MANAGE_GUILD | MODERATE_MEMBERS)
	mute_ok = await api.client.patch(
		url, headers=auth, json={"scope": "default", "case": {"type": "mute", "duration_seconds": 600}}
	)
	assert mute_ok.status_code == 200
	for case_payload in ({"type": "kick"}, {"type": "ban"}, {"type": "softban"}):
		assert (
			await api.client.patch(url, headers=auth, json={"scope": "default", "case": case_payload})
		).status_code == 403

	await api.redis.delete(f"dashboard:guilds:{session_id}")
	discord.guilds["access-1"][0]["permissions"] = str(MANAGE_GUILD | KICK_MEMBERS)
	assert (
		await api.client.patch(url, headers=auth, json={"scope": "default", "case": {"type": "kick"}})
	).status_code == 200
	for case_payload in ({"type": "ban"}, {"type": "softban"}):
		assert (
			await api.client.patch(url, headers=auth, json={"scope": "default", "case": case_payload})
		).status_code == 403

	await api.redis.delete(f"dashboard:guilds:{session_id}")
	discord.guilds["access-1"][0]["permissions"] = str(MANAGE_GUILD | BAN_MEMBERS)
	assert (
		await api.client.patch(url, headers=auth, json={"scope": "default", "case": {"type": "ban"}})
	).status_code == 200
	assert (
		await api.client.patch(url, headers=auth, json={"scope": "default", "case": {"type": "softban"}})
	).status_code == 200
	await events.drain()


async def test_greetings_get_patch_and_validation(api, discord, events):
	auth = await api.sign_in()
	base = f"/dashboard/guilds/{GUILD}/settings/greetings"

	assert (await api.client.get(f"{base}/join", headers=auth)).json() == {
		"enabled": False,
		"channel_id": None,
		"message": None,
	}
	assert (await api.client.get(f"{base}/leave", headers=auth)).json() == {
		"enabled": False,
		"channel_id": None,
		"message": None,
	}

	bad_ch = await api.client.patch(f"{base}/join", headers=auth, json={"channel_id": str(OTHER_GUILD_CH)})
	assert bad_ch.status_code == 422
	assert bad_ch.json()["code"] == "invalid_channel"

	bad_msg = await api.client.patch(f"{base}/join", headers=auth, json={"message": ""})
	assert bad_msg.status_code == 422

	bad_kind = await api.client.get(f"{base}/welcome", headers=auth)
	assert bad_kind.status_code == 422

	created = await api.client.patch(
		f"{base}/join", headers=auth, json={"channel_id": str(TEXT_CH), "message": "Welcome {member}!"}
	)
	assert created.status_code == 200
	assert created.json() == {"enabled": True, "channel_id": str(TEXT_CH), "message": "Welcome {member}!"}

	updated = await api.client.patch(f"{base}/join", headers=auth, json={"enabled": None, "channel_id": None})
	assert updated.status_code == 200
	assert updated.json() == {"enabled": True, "channel_id": None, "message": "Welcome {member}!"}

	leave = await api.client.patch(f"{base}/leave", headers=auth, json={"enabled": False, "message": "Bye!"})
	assert leave.status_code == 200
	assert leave.json() == {"enabled": False, "channel_id": None, "message": "Bye!"}

	assert await events.drain() == [_dash_event("join"), _dash_event("join"), _dash_event("leave")]


async def test_ticket_panel_channel_and_the_bots_bookkeeping(api, discord, events):
	auth = await api.sign_in()
	url = f"/dashboard/guilds/{GUILD}/settings/tickets/config"
	internal = f"/internal/guilds/{GUILD}/settings/tickets"
	message = {"panel_message_channel_id": str(TEXT_CH), "panel_message_id": "555"}

	unconfigured = await api.client.put(f"{internal}/panel-message", headers=api.internal, json=message)
	assert unconfigured.status_code == 404

	for channel in (CATEGORY_CH, OTHER_GUILD_CH):
		bad = await api.client.patch(url, headers=auth, json={"panel_channel_id": str(channel)})
		assert bad.json()["code"] == "invalid_channel"

	saved = await api.client.patch(url, headers=auth, json={"panel_channel_id": str(TEXT_CH)})
	assert saved.json()["panel_channel_id"] == str(TEXT_CH)
	assert "panel_message_id" not in saved.json()

	posted = await api.client.put(f"{internal}/panel-message", headers=api.internal, json=message)
	assert posted.json() == saved.json() | message
	everyone = await api.client.get("/internal/settings/tickets", headers=api.internal)
	assert everyone.json() == [posted.json() | {"guild_id": str(GUILD)}]

	cleared = await api.client.patch(url, headers=auth, json={"panel_channel_id": None})
	assert cleared.json()["panel_channel_id"] is None
	assert await events.drain() == [_dash_event("ticket")] * 3


async def test_ticket_panel_text_is_stored_and_cleared(api, discord):
	auth = await api.sign_in()
	url = f"/dashboard/guilds/{GUILD}/settings/tickets/config"
	text = {"panel_title": "Help desk", "panel_description": "Ask us.", "panel_button": "Ask"}

	saved = (await api.client.patch(url, headers=auth, json=text)).json()
	kept = (await api.client.patch(url, headers=auth, json={"panel_title": None})).json()
	too_long = await api.client.patch(url, headers=auth, json={"panel_button": "x" * 81})

	assert {key: saved[key] for key in text} == text
	assert (kept["panel_title"], kept["panel_description"], kept["panel_button"]) == (None, "Ask us.", "Ask")
	assert too_long.status_code == 422


async def test_tickets_config_and_ticket_listing(api, discord, events):
	auth = await api.sign_in()
	cfg_url = f"/dashboard/guilds/{GUILD}/settings/tickets/config"
	list_url = f"/dashboard/guilds/{GUILD}/tickets"

	initial = await api.client.get(cfg_url, headers=auth)
	assert initial.status_code == 200
	assert initial.json()["enabled"] is False

	bad_cat = await api.client.patch(cfg_url, headers=auth, json={"category_id": str(TEXT_CH)})
	assert bad_cat.status_code == 422
	assert bad_cat.json()["code"] == "invalid_channel"

	bad_log = await api.client.patch(cfg_url, headers=auth, json={"log_channel_id": str(OTHER_GUILD_CH)})
	assert bad_log.status_code == 422
	assert bad_log.json()["code"] == "invalid_channel"

	bad_role = await api.client.patch(cfg_url, headers=auth, json={"support_role_id": "999999"})
	assert bad_role.status_code == 422
	assert bad_role.json()["code"] == "invalid_role"

	saved = await api.client.patch(
		cfg_url,
		headers=auth,
		json={
			"category_id": str(CATEGORY_CH),
			"log_channel_id": str(TEXT_CH),
			"support_role_id": str(ROLE_ID),
			"max_tickets": 3,
		},
	)
	assert saved.status_code == 200
	assert saved.json()["enabled"] is True
	assert saved.json()["category_id"] == str(CATEGORY_CH)
	assert saved.json()["log_channel_id"] == str(TEXT_CH)
	assert saved.json()["support_role_id"] == str(ROLE_ID)
	assert saved.json()["max_tickets"] == 3

	cleared = await api.client.patch(cfg_url, headers=auth, json={"category_id": None, "support_role_id": None})
	assert cleared.status_code == 200
	assert cleared.json()["category_id"] is None
	assert cleared.json()["log_channel_id"] == str(TEXT_CH)
	assert cleared.json()["support_role_id"] is None
	assert await events.drain() == [_dash_event("ticket"), _dash_event("ticket")]

	assert (await api.client.get(list_url, headers=auth)).json() == []

	t1 = (
		await api.client.post(
			f"/internal/guilds/{GUILD}/tickets",
			json={"channel_id": "2001", "user_id": "10", "title": "First", "description": "First issue"},
			headers=api.internal,
		)
	).json()
	t2 = (
		await api.client.post(
			f"/internal/guilds/{GUILD}/tickets",
			json={"channel_id": "2002", "user_id": "11", "title": "Second", "description": "Second issue"},
			headers=api.internal,
		)
	).json()
	t3 = (
		await api.client.post(
			f"/internal/guilds/{GUILD}/tickets",
			json={"channel_id": "2003", "user_id": "12", "title": "Third", "description": "Third issue"},
			headers=api.internal,
		)
	).json()
	await api.client.post(
		f"/internal/guilds/{OTHER_GUILD}/tickets",
		json={"channel_id": "2999", "user_id": "99", "title": "Other", "description": "Other guild"},
		headers=api.internal,
	)
	await api.client.post(
		f"/internal/guilds/{GUILD}/tickets/{t2['id']}/close",
		json={"closed_by": "50"},
		headers=api.internal,
	)

	all_tickets = (await api.client.get(list_url, headers=auth)).json()
	assert [t["id"] for t in all_tickets] == [t3["id"], t2["id"], t1["id"]]

	open_tickets = (await api.client.get(list_url, params={"status": "open"}, headers=auth)).json()
	assert [t["id"] for t in open_tickets] == [t3["id"], t1["id"]]

	closed_tickets = (await api.client.get(list_url, params={"status": "closed"}, headers=auth)).json()
	assert [t["id"] for t in closed_tickets] == [t2["id"]]

	paged = (await api.client.get(list_url, params={"offset": 1, "limit": 1}, headers=auth)).json()
	assert [t["id"] for t in paged] == [t2["id"]]

	assert (await api.client.get(list_url, params={"status": "pending"}, headers=auth)).status_code == 422
	assert (await api.client.get(list_url, params={"offset": -1}, headers=auth)).status_code == 422
	assert (await api.client.get(list_url, params={"limit": 101}, headers=auth)).status_code == 422
