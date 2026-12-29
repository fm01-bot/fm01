"""Tests for PR 3: log channel exclusions, AutoMod ticket bypass, and Info parity commands."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from cogs.automod import AutoMod, AutoModConfig
from cogs.info import Info, StealEmojiView
from cogs.log import Logging
from cogs.log.settings import LogConfig
from core.clustering import LocalEventBus
from core.settings import GuildSettings
from discord.ext import commands

from api import TicketConfigState

GUILD_ID = 42


async def test_log_skips_excluded_channel_and_child_threads():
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

	log_ch = MagicMock(spec=discord.TextChannel)
	log_ch.id = 1
	log_ch.send = AsyncMock()
	excluded_ch = MagicMock(spec=discord.TextChannel)
	excluded_ch.id = 50
	excluded_ch.parent_id = None
	child_thread = MagicMock(spec=discord.Thread)
	child_thread.id = 51
	child_thread.parent_id = 50
	normal_ch = MagicMock(spec=discord.TextChannel)
	normal_ch.id = 60
	normal_ch.parent_id = None

	channels = {1: log_ch, 50: excluded_ch, 51: child_thread, 60: normal_ch}
	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.get_channel_or_thread = MagicMock(side_effect=channels.get)

	cog.config.setting.remember(
		GUILD_ID, LogConfig(GUILD_ID, is_on=True, channel_id=1, excluded_channels=frozenset({50}))
	)

	await cog._send(guild, "on_message_delete", "log.on_message_delete.delete", source_channel_id=50)
	await cog._send(guild, "on_message_delete", "log.on_message_delete.delete", source_channel_id=51)
	log_ch.send.assert_not_awaited()

	await cog._send(guild, "on_message_delete", "log.on_message_delete.delete", source_channel_id=60)
	log_ch.send.assert_awaited_once()


async def test_automod_ignores_open_ticket_channels():
	settings = GuildSettings(LocalEventBus())
	ticket_obj = MagicMock()
	api = SimpleNamespace(
		automod=SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock()),
		tickets=SimpleNamespace(
			config=AsyncMock(return_value=TicketConfigState(enabled=True)),
			all_configs=AsyncMock(return_value={}),
			in_channel=AsyncMock(side_effect=lambda cid: ticket_obj if cid == 900 else None),
		),
	)
	bot = SimpleNamespace(settings=settings, api=api, get_cog=lambda name: None)
	cog = AutoMod(cast(Any, bot))
	cfg = AutoModConfig(GUILD_ID, is_on=True)
	cfg.settings["rules"]["invite"]["enabled"] = True
	cog.config.remember(GUILD_ID, cfg)
	cog.handle_violation = AsyncMock()

	guild = MagicMock(spec=discord.Guild)
	guild.id = GUILD_ID
	guild.owner_id = 1
	guild.vanity_url_code = None

	member = MagicMock(spec=discord.Member)
	member.id = 7
	member.bot = False
	member.guild = guild
	member.guild_permissions = discord.Permissions()
	member.roles = []

	ticket_ch = MagicMock(spec=discord.TextChannel)
	ticket_ch.id = 900
	ticket_ch.category_id = None

	msg = MagicMock(spec=discord.Message)
	msg.author = member
	msg.webhook_id = None
	msg.guild = guild
	msg.channel = ticket_ch
	msg.content = "join discord.gg/badinvite"

	await cog.inspect_message(msg)
	cog.handle_violation.assert_not_awaited()

	normal_ch = MagicMock(spec=discord.TextChannel)
	normal_ch.id = 901
	normal_ch.category_id = None
	msg.channel = normal_ch

	await cog.inspect_message(msg)
	cog.handle_violation.assert_awaited_once()


async def test_info_minecraft_online_and_offline():
	bot = MagicMock()
	bot.session = None
	bot.request = AsyncMock(
		return_value={
			"online": True,
			"ip": "1.2.3.4",
			"port": 25565,
			"version": "1.21",
			"software": "Paper",
			"players": {"online": 12, "max": 100},
			"motd": {"clean": ["Welcome!"]},
		}
	)
	cog = Info(bot)
	ctx = MagicMock()
	ctx.defer = AsyncMock()
	ctx.send = AsyncMock()

	await cog.minecraft.callback(cog, ctx, "play.example.com", "java")
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "info.minecraft.response"
	assert ctx.send.await_args.kwargs["online"] == 12

	bot.request = AsyncMock(return_value={"online": False})
	await cog.minecraft.callback(cog, ctx, "offline.example.com", "java")
	assert ctx.send.await_args.args[0] == "info.minecraft.offline"

	with pytest.raises(commands.BadArgument):
		await cog.minecraft.callback(cog, ctx, "bad address/path", "java")


async def test_info_weather_fetches_open_meteo():
	bot = MagicMock()
	bot.request = AsyncMock(
		side_effect=[
			{"results": [{"name": "Budapest", "country": "Hungary", "latitude": 47.49, "longitude": 19.04}]},
			{
				"current": {
					"temperature_2m": 18.4,
					"apparent_temperature": 17.9,
					"relative_humidity_2m": 55,
					"wind_speed_10m": 12.3,
					"surface_pressure": 1015,
					"cloud_cover": 20,
					"weather_code": 0,
				}
			},
		]
	)
	bot.custom_response.get_message = AsyncMock(return_value="Clear sky")
	cog = Info(bot)
	ctx = MagicMock()
	ctx.defer = AsyncMock()
	ctx.send = AsyncMock()

	await cog.weather.callback(cog, ctx, location="Budapest")

	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "info.weather.response"
	assert ctx.send.await_args.kwargs["location"] == "Budapest, Hungary"
	assert ctx.send.await_args.kwargs["condition"] == "Clear sky"


async def test_info_emoji_external_and_steal_button():
	bot = MagicMock()
	bot.custom_response.get_message = AsyncMock(return_value="Add to server")
	cog = Info(bot)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild)
	ctx.author = MagicMock(spec=discord.Member)
	ctx.author.id = 1
	ctx.author.guild_permissions = discord.Permissions(manage_expressions=True)
	ctx.send = AsyncMock()

	with (
		patch("cogs.info.commands.EmojiConverter.convert", AsyncMock(side_effect=commands.BadArgument)),
		patch("cogs.info.PartialEmoji.from_emoji", return_value="ext"),
	):
		await cog.emoji.callback(cog, ctx, "<:pepe:123456789012345678>")

	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "info.emoji.external_emoji"
	assert isinstance(ctx.send.await_args.kwargs["view"], StealEmojiView)
