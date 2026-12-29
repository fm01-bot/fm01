"""LogSettings against an in-memory API, with two bot instances sharing an in-process event bus."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from cogs.log.settings import LogConfig, LogSettings
from core.clustering import LocalEventBus
from core.clustering.interfaces import EventBus
from core.settings import EVENTS_CHANNEL, GuildSettings
from tests.fake_api import FakeLog, FakeLogStore
from tests.support import settle

from api import LOG_MODULES

GUILD = 7


def make_bot(store: FakeLogStore, bus: EventBus) -> SimpleNamespace:
	settings = GuildSettings(bus)
	api = SimpleNamespace(log=FakeLog(store, settings.origin))
	return SimpleNamespace(settings=settings, api=api, message_logging_guilds=set())


async def config_of(bot: SimpleNamespace) -> LogConfig:
	cfg = await LogSettings(bot).get(GUILD)
	assert cfg is not None
	return cfg


@pytest.fixture
def store() -> FakeLogStore:
	return FakeLogStore(LocalEventBus())


@pytest.fixture
async def bots(store: FakeLogStore) -> tuple[SimpleNamespace, SimpleNamespace]:
	bus = store.bus
	a, b = make_bot(store, bus), make_bot(store, bus)
	for bot in (a, b):

		async def handler(event: dict, settings: GuildSettings = bot.settings) -> None:
			await settings.handle_event(event)

		await bus.subscribe(EVENTS_CHANNEL, handler)
	return a, b


async def test_a_change_reaches_every_instance_and_its_message_buffering(store, bots):
	a, b = bots
	await LogSettings(b).get(GUILD)  # b knows the log setting
	logs = LogSettings(a)

	await logs.setting.set(GUILD, LogConfig(GUILD, is_on=True, channel_id=1, channels={"on_member_join": 55}))
	await settle()
	cfg = await config_of(b)
	assert cfg.enabled_modules == LOG_MODULES
	assert (cfg.channel_for("on_member_join"), cfg.channel_for("on_member_remove")) == (55, 1)
	assert GUILD in a.message_logging_guilds
	assert GUILD in b.message_logging_guilds  # regression: other clusters never refreshed this

	await logs.setting.set(GUILD, LogConfig(GUILD, is_on=True, channel_id=1, modules=frozenset({"on_member_join"})))
	await settle()
	assert (await config_of(b)).enabled_modules == {"on_member_join"}
	assert GUILD not in a.message_logging_guilds
	assert GUILD not in b.message_logging_guilds


def test_wildcard_rows_from_the_old_config_fallback_log_everything():
	"""Rows written with modules = ARRAY['*'] (the column default) used to log nothing."""
	cfg = LogConfig(guild_id=1, is_on=True, channel_id=2, modules=frozenset({"*"}))

	assert cfg.is_enabled("on_member_join")
	assert cfg.logs_messages
