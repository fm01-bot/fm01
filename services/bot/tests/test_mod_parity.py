"""Tests for moderation parity commands: temprole, lock, unlock, nick, roleall, roleremovall, unbanall."""

from __future__ import annotations

import datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from cogs.mod import ConfirmActionView, Moderation, TempRoleScheduler
from tests.fake_api import FakeCases

from api import TempRoleCreate

GUILD_ID = 1 << 22


def _role(role_id: int, position: int, *, default: bool = False, managed: bool = False) -> MagicMock:
	role = MagicMock(spec=discord.Role)
	role.id = role_id
	role.name = f"role-{role_id}"
	role.position = position
	role.is_default = MagicMock(return_value=default)
	role.managed = managed
	role.__ge__ = lambda self, other: self.position >= other.position
	role.__gt__ = lambda self, other: self.position > other.position
	role.__le__ = lambda self, other: self.position <= other.position
	role.__lt__ = lambda self, other: self.position < other.position
	return role


def _member(user_id: int, top_role: MagicMock, *, bot: bool = False, roles: list[Any] | None = None) -> MagicMock:
	member = MagicMock(spec=discord.Member)
	member.id = user_id
	member.bot = bot
	member.top_role = top_role
	member.roles = list(roles or [])
	member.add_roles = AsyncMock()
	member.remove_roles = AsyncMock()
	member.edit = AsyncMock()
	return member


@pytest.fixture
def mod_env():
	bot = MagicMock()
	bot.api.cases = FakeCases()
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.owner_id = 999
	guild.default_role = _role(0, 0, default=True)
	guild.me = _member(2, _role(200, 20), bot=True)
	guild.unban = AsyncMock()
	guild.chunked = False
	guild.chunk = AsyncMock()

	author = _member(1, _role(100, 10))
	author.guild = guild
	target = _member(3, _role(10, 1))
	target.guild = guild
	guild.members = [author, target, guild.me]
	guild.get_member = MagicMock(side_effect=lambda uid: {1: author, 2: guild.me, 3: target}.get(uid))
	bot.get_guild = MagicMock(return_value=guild)

	ctx = MagicMock()
	ctx.guild = guild
	ctx.author = author
	ctx.me = guild.me
	ctx.send = AsyncMock()
	ctx.defer = AsyncMock()

	scheduler = MagicMock(spec=TempRoleScheduler)
	scheduler.schedule_at = MagicMock()
	cog = Moderation(bot, MagicMock())
	cog.temp_roles = scheduler
	cog.custom_response = AsyncMock(return_value="reason")
	return {"bot": bot, "guild": guild, "author": author, "target": target, "ctx": ctx, "cog": cog, "sched": scheduler}


async def test_temprole_grants_persists_and_schedules(mod_env):
	role = _role(50, 5)
	cog, ctx, target = mod_env["cog"], mod_env["ctx"], mod_env["target"]

	await cog.temprole.callback(cog, ctx, target, role, "1h")

	target.add_roles.assert_awaited_once()
	assert len(mod_env["bot"].api.cases.temp_roles) == 1
	mod_env["sched"].schedule_at.assert_called_once()
	ctx.send.assert_awaited_once()
	assert ctx.send.await_args.args[0] == "mod.temprole.response"


async def test_temprole_rejects_managed_and_higher_roles(mod_env):
	cog, ctx, target = mod_env["cog"], mod_env["ctx"], mod_env["target"]

	await cog.temprole.callback(cog, ctx, target, _role(51, 5, managed=True), "1h")
	assert ctx.send.await_args.args[0] == "mod.temprole.errors.unassignable"

	await cog.temprole.callback(cog, ctx, target, _role(52, 15), "1h")
	assert ctx.send.await_args.args[0] == "mod.temprole.errors.hierarchy"
	target.add_roles.assert_not_awaited()


async def test_temp_role_scheduler_removes_expired_role_and_deletes_row(mod_env):
	role = _role(50, 5)
	target = mod_env["target"]
	target.roles = [role]
	mod_env["guild"].get_role = MagicMock(return_value=role)
	api = mod_env["bot"].api.cases
	record = await api.upsert_temp_role(
		GUILD_ID,
		TempRoleCreate(user_id=target.id, role_id=role.id, expires=datetime.datetime.now(tz=datetime.UTC)),
	)

	scheduler = TempRoleScheduler(mod_env["bot"])
	with patch("cogs.mod.custom_response.CustomResponse") as resp_cls:
		resp_cls.return_value.get_message = AsyncMock(return_value="expired")
		await scheduler.process_expired(record.id, GUILD_ID)

	target.remove_roles.assert_awaited_once_with(role, reason="expired")
	assert record.id not in api.temp_roles


async def test_lock_and_unlock_channel(mod_env):
	cog, ctx, guild = mod_env["cog"], mod_env["ctx"], mod_env["guild"]
	channel = MagicMock(spec=discord.TextChannel)
	channel.guild = guild
	channel.permissions_for = MagicMock(return_value=discord.Permissions(manage_channels=True))
	channel.overwrites_for = MagicMock(return_value=discord.PermissionOverwrite())
	channel.set_permissions = AsyncMock()

	await cog.lock.callback(cog, ctx, channel=channel, role=None)
	assert channel.set_permissions.await_args is not None
	locked_ow = channel.set_permissions.await_args.kwargs["overwrite"]
	assert locked_ow.send_messages is False

	channel.overwrites_for = MagicMock(return_value=discord.PermissionOverwrite(send_messages=False))
	await cog.unlock.callback(cog, ctx, channel=channel, role=None)
	assert channel.set_permissions.await_args is not None
	assert channel.set_permissions.await_args.kwargs["overwrite"] is None


async def test_nick_sets_and_resets_within_hierarchy(mod_env):
	cog, ctx, target = mod_env["cog"], mod_env["ctx"], mod_env["target"]

	await cog.nick.callback(cog, ctx, target, nickname="NewNick")
	target.edit.assert_awaited_with(nick="NewNick", reason="reason")
	assert ctx.send.await_args.args[0] == "mod.nick.response"

	await cog.nick.callback(cog, ctx, target, nickname=None)
	target.edit.assert_awaited_with(nick=None, reason="reason")
	assert ctx.send.await_args.args[0] == "mod.nick.reset"


async def test_roleall_and_roleremovall_respect_confirmation(mod_env):
	cog, ctx, target, author = mod_env["cog"], mod_env["ctx"], mod_env["target"], mod_env["author"]
	role = _role(60, 5)
	cog._confirm_bulk = AsyncMock(return_value=True)

	await cog.roleall.callback(cog, ctx, role)
	author.add_roles.assert_awaited_once()
	target.add_roles.assert_awaited_once()
	assert ctx.send.await_args.kwargs["count"] == 2

	target.roles = [role]
	await cog.roleremovall.callback(cog, ctx, role)
	target.remove_roles.assert_awaited_once()
	assert ctx.send.await_args.kwargs["count"] == 1


async def test_unbanall_unbans_after_confirmation(mod_env):
	cog, ctx, guild = mod_env["cog"], mod_env["ctx"], mod_env["guild"]
	user_a = MagicMock(spec=discord.User, id=10)
	user_b = MagicMock(spec=discord.User, id=11)

	async def fake_bans(limit=None):
		yield MagicMock(user=user_a)
		yield MagicMock(user=user_b)

	guild.bans = fake_bans
	cog._confirm_bulk = AsyncMock(return_value=True)

	await cog.unbanall.callback(cog, ctx)

	assert guild.unban.await_count == 2
	assert ctx.send.await_args.args[0] == "mod.unbanall.response"
	assert ctx.send.await_args.kwargs["count"] == 2


async def test_confirm_action_view_uses_components_v2_and_disables_on_click():
	view = ConfirmActionView(author_id=1, prompt="Continue?", confirm_label="Confirm", cancel_label="Cancel")
	assert view.has_components_v2()

	interaction = MagicMock(spec=discord.Interaction)
	interaction.user = MagicMock(id=1)
	interaction.response = MagicMock()
	interaction.response.edit_message = AsyncMock()

	await view._confirm(interaction)

	assert view.confirmed is True
	assert view.confirm_button.disabled is True
	assert view.cancel_button.disabled is True
	interaction.response.edit_message.assert_awaited_once_with(view=view)
