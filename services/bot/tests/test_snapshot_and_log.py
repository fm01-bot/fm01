"""Snapshot capture/storage, and how the Logging cog decides where (and whether) to send a log."""

from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from cogs.log import Logging
from cogs.log.audit import find_audit_entry, format_overwrite_diff
from cogs.log.settings import LogConfig
from cogs.snapshot import Snapshot
from core.clustering import LocalEventBus
from core.settings import GuildSettings

from api import Snapshot as ApiSnapshot


def _role(role_id: int, name: str, position: int) -> MagicMock:
	role = MagicMock(spec=discord.Role)
	role.id, role.name, role.position = role_id, name, position
	role.permissions = discord.Permissions(8)
	role.color = discord.Color(0x123456)
	role.hoist = role.managed = False
	role.display_icon = None
	return role


def _text_channel(channel_id: int, name: str, overwrite_target: MagicMock) -> MagicMock:
	channel = MagicMock(spec=discord.TextChannel)
	channel.id, channel.name, channel.position = channel_id, name, 0
	channel.type = discord.ChannelType.text
	channel.category = None
	channel.slowmode_delay, channel.topic = 5, "hello"
	channel.permissions_synced, channel.default_auto_archive_duration = True, 1440
	channel.is_nsfw.return_value = False
	channel.overwrites = {overwrite_target: discord.PermissionOverwrite(send_messages=False)}
	return channel


def _snapshot_ctx() -> MagicMock:
	everyone = _role(1, "@everyone", 0)
	ctx = MagicMock()
	ctx.guild.id = 42
	ctx.guild.roles = [everyone, _role(2, "Mods", 1)]
	ctx.guild.channels = [_text_channel(10, "general", everyone)]
	ctx.author.id = 7
	return ctx


async def test_save_captures_roles_channels_and_overwrites():
	payload = await Snapshot.save(_snapshot_ctx())

	assert set(payload["roles"]) == {1, 2}
	assert payload["roles"][2] == {
		"perms": 8,
		"color": 0x123456,
		"hoist": False,
		"managable": False,
		"position": 1,
		"name": "Mods",
		"display_icon": None,
	}
	channel = payload["channels"][10]
	assert (channel["name"], channel["type"], channel["slowmode"], channel["topic"]) == ("general", "text", 5, "hello")
	allow, deny = discord.PermissionOverwrite(send_messages=False).pair()
	assert channel["overwrites"][1] == {"allow": allow.value, "deny": deny.value, "role": "@everyone"}


async def test_create_sends_the_payload_with_json_keys_and_returns_the_code():
	bot = MagicMock()
	bot.custom_response = AsyncMock(return_value="Server snapshot")
	code = "0b1c7d3e-8f00-4a6b-9c1d-2e3f4a5b6c7d"
	bot.api.snapshots.create = AsyncMock(
		side_effect=lambda guild_id, snapshot: ApiSnapshot(
			code=code, guild_id=guild_id, date=datetime.datetime.now(tz=datetime.UTC), **snapshot.model_dump()
		)
	)
	cog = Snapshot(bot)

	created = await cog.create_snapshot(_snapshot_ctx())

	assert str(created) == code
	assert bot.api.snapshots.create.await_args is not None
	guild_id, sent = bot.api.snapshots.create.await_args.args
	assert guild_id == 42
	assert (sent.name, sent.author_id) == ("Server snapshot", 7)
	assert sent.payload["roles"]["2"]["name"] == "Mods"  # role IDs become JSON object keys
	assert sent.payload["channels"]["10"]["overwrites"]["1"]["role"] == "@everyone"


async def test_get_returns_the_payload_or_none():
	bot = MagicMock()
	payload = {"roles": {}, "channels": {}}
	stored = ApiSnapshot(code="abc", guild_id=1, name="x", author_id=2, date=datetime.datetime.now(), payload=payload)
	bot.api.snapshots.get = AsyncMock(side_effect=lambda code: stored if code == "abc" else None)
	cog = Snapshot(bot)

	assert await cog.get_snapshot("abc") == payload
	assert await cog.get_snapshot("nope") is None


# --- Logging ---------------------------------------------------------------

GUILD = 5


@pytest.fixture
def log_cog(monkeypatch) -> Logging:
	monkeypatch.setattr("cogs.log.audit.RETRY_DELAY", 0)
	api = SimpleNamespace(log=SimpleNamespace(get=AsyncMock(return_value=None)))
	bot = SimpleNamespace(
		api=api,
		settings=GuildSettings(LocalEventBus()),
		message_logging_guilds=set(),
		custom_response=MagicMock(),
		session=None,
		user=None,
	)
	cog = Logging(cast(Any, bot))
	cog.custom_response = MagicMock()
	cog.custom_response.get_message = AsyncMock(return_value={"content": "logged"})
	return cog


def _guild(*channels: MagicMock) -> MagicMock:
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD
	by_id = {c.id: c for c in channels}
	guild.get_channel_or_thread = MagicMock(side_effect=by_id.get)
	return guild


def _channel(channel_id: int) -> MagicMock:
	channel = MagicMock(spec=discord.TextChannel)
	channel.id = channel_id
	channel.send = AsyncMock()
	return channel


async def test_send_skips_guilds_without_logging_or_with_the_module_off(log_cog):
	default = _channel(1)
	guild = _guild(default)

	await log_cog._send(guild, "on_member_join", "log.on_member_join.join")  # no configuration at all
	log_cog.config.setting.remember(
		GUILD, LogConfig(GUILD, is_on=True, channel_id=1, modules=frozenset({"on_member_remove"}))
	)
	await log_cog._send(guild, "on_member_join", "log.on_member_join.join")

	default.send.assert_not_awaited()


async def test_send_uses_the_per_event_channel_over_the_default(log_cog):
	default, joins = _channel(1), _channel(2)
	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1, channels={"on_member_join": 2}))

	await log_cog._send(_guild(default, joins), "on_member_join", "log.on_member_join.join")

	joins.send.assert_awaited_once_with(content="logged")
	default.send.assert_not_awaited()


async def test_on_member_join_logs_with_the_member(log_cog):
	default = _channel(1)
	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))
	member = MagicMock(spec=discord.Member)
	member.guild = _guild(default)

	await log_cog.on_member_join(member)

	key = log_cog.custom_response.get_message.call_args.args[0]
	assert key == "log.on_member_join.join"
	assert log_cog.custom_response.get_message.call_args.kwargs["member"] is member
	default.send.assert_awaited_once()


def test_format_overwrite_diff_uses_language_neutral_symbol_and_mention():
	added_role = _role(1, "Moderátor", 1)
	added_role.mention = "<@&1>"
	removed_role = _role(2, "Személyzeti tagok", 2)
	removed_role.mention = "<@&2>"
	changed_role = _role(3, "VIP", 3)
	changed_role.mention = "<@&3>"

	before = {
		removed_role: discord.PermissionOverwrite(view_channel=True),
		changed_role: discord.PermissionOverwrite(send_messages=True),
	}
	after = {
		added_role: discord.PermissionOverwrite(view_channel=True),
		changed_role: discord.PermissionOverwrite(send_messages=False),
	}

	lines = set(format_overwrite_diff(cast(Any, before), cast(Any, after)).splitlines())
	assert lines == {"**+** <@&1>", "**-** <@&2>", "**~** <@&3>"}
	assert format_overwrite_diff({}, {}) == ""


def _audit_logs_for(entries_by_action: dict[discord.AuditLogAction, list[MagicMock]]):
	def _audit_logs(*, limit: int = 5, action: discord.AuditLogAction | None = None):
		async def _iter():
			for entry in entries_by_action.get(action, [])[:limit] if action is not None else []:
				yield entry

		return _iter()

	return _audit_logs


def _channel_state(
	guild: MagicMock,
	channel_id: int,
	overwrites: dict[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite],
) -> MagicMock:
	channel = MagicMock(spec=discord.TextChannel)
	channel.id = channel_id
	channel.name = "general"
	channel.mention = f"<#{channel_id}>"
	channel.topic = None
	channel.nsfw = False
	channel.slowmode_delay = 0
	channel.position = 0
	channel.category = None
	channel.parent_id = None
	channel.guild = guild
	channel.overwrites = overwrites
	return channel


def _actor(user_id: int, name: str) -> MagicMock:
	member = MagicMock(spec=discord.Member)
	member.id = user_id
	member.name = name
	member.display_name = name
	member.mention = f"<@{user_id}>"
	member.display_avatar.url = "https://example.com/a.png"
	member.bot = False
	member.roles = []
	member.joined_at = None
	member.created_at = datetime.datetime.now(tz=datetime.UTC)
	return member


@pytest.mark.parametrize(
	("before_ow", "after_ow", "expected_action"),
	[
		(None, discord.PermissionOverwrite(view_channel=True), discord.AuditLogAction.overwrite_create),
		(
			discord.PermissionOverwrite(view_channel=True),
			discord.PermissionOverwrite(view_channel=False),
			discord.AuditLogAction.overwrite_update,
		),
		(discord.PermissionOverwrite(view_channel=True), None, discord.AuditLogAction.overwrite_delete),
	],
)
async def test_channel_overwrite_update_resolves_actor_from_overwrite_audit_action(
	log_cog, before_ow, after_ow, expected_action
):
	log_channel = _channel(1)
	guild = _guild(log_channel)
	actor = _actor(99, "mod")
	role = _role(7, "Moderátor", 1)
	role.mention = "<@&7>"

	entry = MagicMock(spec=discord.AuditLogEntry)
	entry.created_at = discord.utils.utcnow()
	entry.target = SimpleNamespace(id=50)
	entry.extra = None
	entry.user = actor
	guild.audit_logs = MagicMock(side_effect=_audit_logs_for({expected_action: [entry]}))

	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))
	before = _channel_state(guild, 50, {role: before_ow} if before_ow is not None else {})
	after = _channel_state(guild, 50, {role: after_ow} if after_ow is not None else {})

	await log_cog.on_guild_channel_update(before, after)

	log_cog.custom_response.get_message.assert_awaited_once()
	call = log_cog.custom_response.get_message.call_args
	assert call.args[0] == "log.on_guild_channel_update.permissions"
	assert call.kwargs["updated_by"].mention == "<@99>"
	guild.audit_logs.assert_called_once_with(limit=5, action=expected_action)


async def test_channel_overwrite_update_falls_back_to_channel_update_audit_action(log_cog):
	log_channel = _channel(1)
	guild = _guild(log_channel)
	actor = _actor(88, "admin")
	role = _role(7, "Moderátor", 1)
	role.mention = "<@&7>"

	entry = MagicMock(spec=discord.AuditLogEntry)
	entry.created_at = discord.utils.utcnow()
	entry.target = SimpleNamespace(id=50)
	entry.extra = None
	entry.user = actor
	guild.audit_logs = MagicMock(side_effect=_audit_logs_for({discord.AuditLogAction.channel_update: [entry]}))

	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))
	before = _channel_state(guild, 50, {})
	after = _channel_state(guild, 50, {role: discord.PermissionOverwrite(view_channel=True)})

	await log_cog.on_guild_channel_update(before, after)

	call = log_cog.custom_response.get_message.call_args
	assert call.args[0] == "log.on_guild_channel_update.permissions"
	assert call.kwargs["updated_by"].mention == "<@88>"


def _real_member(guild: MagicMock, nick: str | None, roles: list[str]) -> discord.Member:
	user: Any = {"id": "77", "username": "ann", "discriminator": "0", "global_name": "Ann", "avatar": None}
	data: Any = {"user": user, "nick": nick, "roles": roles, "flags": 0, "joined_at": None, "premium_since": None}
	state = MagicMock()
	state.store_user = lambda user: discord.User(state=state, data=user)
	return discord.Member(data=data, guild=guild, state=state)


async def test_a_nickname_set_while_a_role_change_is_logged_is_not_logged_twice(log_cog):
	guild = _guild(_channel(1))
	role = _role(7, "Dev", 1)
	role.mention = "<@&7>"
	guild.get_role.return_value = role
	guild.default_role = None
	before, after = _real_member(guild, None, []), _real_member(guild, None, ["7"])

	async def no_entries():
		after.nick = "Boss"  # discord.py updates the cached member for the next event meanwhile
		for entry in ():
			yield entry

	guild.audit_logs = lambda **_: no_entries()
	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))

	await log_cog.on_member_update(before, after)

	keys = [call.args[0] for call in log_cog.custom_response.get_message.await_args_list]
	assert keys == ["log.unknown_user", "log.on_member_update.roles"]


async def test_an_unknown_actor_is_named_in_the_guilds_language(log_cog):
	guild = _guild(_channel(1))
	guild.audit_logs = MagicMock(side_effect=_audit_logs_for({}))
	log_cog.custom_response.get_message = AsyncMock(side_effect=["Ismeretlen", {"content": "logged"}])
	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))

	await log_cog.on_member_update(_real_member(guild, None, []), _real_member(guild, "Boss", []))

	assert log_cog.custom_response.get_message.await_args_list[0].args == ("log.unknown_user", guild)
	assert log_cog.custom_response.get_message.call_args.kwargs["updated_by"].mention == "Ismeretlen"


async def test_a_first_nickname_is_logged_against_the_name_shown_before(log_cog):
	guild = _guild(_channel(1))
	guild.audit_logs = MagicMock(side_effect=_audit_logs_for({}))
	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))

	await log_cog.on_member_update(_real_member(guild, None, []), _real_member(guild, "Boss", []))

	kwargs = log_cog.custom_response.get_message.call_args.kwargs
	assert (kwargs["before_nick"], kwargs["after_nick"]) == ("Ann", "Boss")


async def test_an_audit_entry_written_after_the_event_is_found(monkeypatch):
	monkeypatch.setattr("cogs.log.audit.RETRY_DELAY", 0)
	action = discord.AuditLogAction.member_role_update
	entry = SimpleNamespace(created_at=discord.utils.utcnow(), target=SimpleNamespace(id=77), extra=None)
	late = [_audit_logs_for({}), _audit_logs_for({action: [cast(Any, entry)]})]
	guild = MagicMock(audit_logs=lambda **kwargs: late.pop(0)(**kwargs))

	assert await find_audit_entry(guild, action, SimpleNamespace(id=77)) is entry


async def test_a_deleted_message_of_someone_not_cached_names_them(log_cog):
	guild = _guild(_channel(1))
	guild.get_member.return_value = None
	guild.audit_logs = MagicMock(side_effect=_audit_logs_for({}))
	user = discord.User(
		state=MagicMock(), data=cast(Any, {"id": "77", "username": "ann", "discriminator": "0", "avatar": None})
	)
	snapshot = {"id": 9, "channel_id": 2, "guild_id": GUILD, "author_id": 77, "author_name": "ann", "content": ""}
	bot = log_cog.client
	bot.get_guild, bot.get_user, bot.fetch_user = lambda _: guild, lambda _: None, AsyncMock(return_value=user)
	bot.message_buffer = SimpleNamespace(get_message=AsyncMock(return_value=snapshot))
	log_cog.config.setting.remember(GUILD, LogConfig(GUILD, is_on=True, channel_id=1))

	await log_cog.on_raw_message_delete(
		SimpleNamespace(guild_id=GUILD, channel_id=2, message_id=9, cached_message=None)
	)

	kwargs = log_cog.custom_response.get_message.call_args.kwargs
	assert (kwargs["deleted_by"].id, str(kwargs["message"].author)) == (77, "ann")
	assert kwargs["message"].content is None  # drops the content field instead of showing an empty code block
