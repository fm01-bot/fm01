"""A guild's log configuration, and the guild setting it is kept in."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Protocol

from api import LOG_MODULES, LOG_SETTING, GuildLogConfig
from api import LogConfig as StoredLogConfig

if TYPE_CHECKING:
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings


ALL_MODULES = "*"
"""Stored in ``log.modules`` (it is the column default) to mean every module, including ones added later."""

MESSAGE_MODULES = frozenset({"on_message_delete", "on_message_edit"})
"""Modules that need message content, which the bot buffers for logging guilds (see ``Bot.on_message``)."""


@dataclass(frozen=True, slots=True)
class LogConfig:
	"""A guild's log configuration (one row of ``log``)."""

	guild_id: int
	is_on: bool = False
	channel_id: int | None = None
	channels: Mapping[str, int] = field(default_factory=dict)
	modules: frozenset[str] = frozenset({ALL_MODULES})
	excluded_channels: frozenset[int] = frozenset()

	@property
	def enabled_modules(self) -> frozenset[str]:
		"""The modules in effect, with ``*`` expanded."""
		return LOG_MODULES if ALL_MODULES in self.modules else self.modules & LOG_MODULES

	@classmethod
	def from_stored(cls, guild_id: int, stored: StoredLogConfig) -> LogConfig:
		"""Build a config from the one the API stores."""
		return cls(
			guild_id=guild_id,
			is_on=stored.enabled,
			channel_id=stored.channel_id,
			channels=dict(stored.channels),
			modules=frozenset(stored.modules),
			excluded_channels=frozenset(stored.excluded_channels),
		)

	def to_stored(self) -> StoredLogConfig:
		"""The config as the API stores it."""
		return StoredLogConfig(
			enabled=self.is_on,
			channel_id=self.channel_id,
			channels=dict(self.channels),
			modules=sorted(self.modules),
			excluded_channels=sorted(self.excluded_channels),
		)

	def is_channel_excluded(self, channel_id: int | None, parent_id: int | None = None) -> bool:
		"""Check whether events from ``channel_id`` (or its parent category/channel) are excluded."""
		if not self.excluded_channels:
			return False
		return (channel_id is not None and channel_id in self.excluded_channels) or (
			parent_id is not None and parent_id in self.excluded_channels
		)

	def is_enabled(self, event: str) -> bool:
		return self.is_on and event in self.enabled_modules

	@property
	def logs_messages(self) -> bool:
		"""Whether the bot must buffer this guild's messages so deletions and edits can be logged."""
		return any(self.is_enabled(module) for module in MESSAGE_MODULES)

	def channel_for(self, event: str) -> int | None:
		"""Return the per-event channel ID override, or the default channel."""
		return self.channels.get(event) or self.channel_id

	def with_modules(self, added: Iterable[str] = (), removed: Iterable[str] = ()) -> LogConfig:
		"""Return a copy with modules enabled and disabled. Expands ``*`` when something is removed."""
		removed = frozenset(removed)
		base = self.enabled_modules if removed else self.modules
		if ALL_MODULES in base:
			return self
		return replace(self, modules=(base | frozenset(added)) - removed)


def _from_guild(stored: GuildLogConfig) -> LogConfig:
	return LogConfig.from_stored(stored.guild_id, stored)


class LogHost(Protocol):
	"""What `LogSettings` needs from the bot."""

	settings: GuildSettings
	api: ApiClient
	message_logging_guilds: set[int]


class LogSettings:
	"""A guild's log configuration as a guild setting, and the changes the log commands make to it.

	Usable without the Logging cog loaded (the config commands use it directly). Keeps
	``Bot.message_logging_guilds`` in step with which guilds log message deletions or edits.
	"""

	def __init__(self, bot: LogHost) -> None:
		def track_message_logging(guild_id: int, cfg: LogConfig | None) -> None:
			if cfg is not None and cfg.logs_messages:
				bot.message_logging_guilds.add(guild_id)
			else:
				bot.message_logging_guilds.discard(guild_id)

		async def load(guild_id: int) -> LogConfig | None:
			stored = await bot.api.log.get(guild_id)
			return LogConfig.from_stored(guild_id, stored) if stored else None

		async def save(guild_id: int, cfg: LogConfig | None) -> None:
			if cfg is None:
				await bot.api.log.delete(guild_id)
			else:
				await bot.api.log.set(guild_id, cfg.to_stored())

		async def load_all() -> dict[int, LogConfig | None]:
			return {stored.guild_id: _from_guild(stored) for stored in await bot.api.log.all()}

		self.setting: GuildSetting[LogConfig | None] = bot.settings.add_remote(
			LOG_SETTING, load, save, load_all=load_all, on_change=track_message_logging
		)

	async def get(self, guild_id: int) -> LogConfig | None:
		"""The guild's configuration, or ``None`` if logging was never set up."""
		return await self.setting.get(guild_id)

	async def _update(self, guild_id: int, change: Callable[[LogConfig], LogConfig]) -> LogConfig:
		cfg = change(await self.get(guild_id) or LogConfig(guild_id))
		await self.setting.set(guild_id, cfg)
		return cfg

	async def enable(self, guild_id: int, channel_id: int | None = None) -> LogConfig:
		"""Turn logging on, optionally moving it to ``channel_id``. New guilds log every module."""
		return await self._update(
			guild_id, lambda cfg: replace(cfg, is_on=True, channel_id=channel_id or cfg.channel_id)
		)

	async def disable(self, guild_id: int) -> LogConfig:
		"""Turn logging off, keeping the rest of the configuration."""
		return await self._update(guild_id, lambda cfg: replace(cfg, is_on=False))

	async def add_modules(self, guild_id: int, modules: Iterable[str]) -> LogConfig:
		"""Enable event modules. Unknown names are ignored."""
		valid = frozenset(modules) & LOG_MODULES
		return await self._update(guild_id, lambda cfg: cfg.with_modules(added=valid))

	async def remove_modules(self, guild_id: int, modules: Iterable[str]) -> LogConfig:
		"""Disable event modules."""
		return await self._update(guild_id, lambda cfg: cfg.with_modules(removed=modules))

	async def set_event_channel(self, guild_id: int, event_name: str, channel_id: int | None) -> LogConfig:
		"""Set or clear a per-event channel override."""

		def change(cfg: LogConfig) -> LogConfig:
			channels = {k: v for k, v in cfg.channels.items() if k != event_name}
			if channel_id is not None:
				channels[event_name] = channel_id
			return replace(cfg, channels=channels)

		return await self._update(guild_id, change)

	async def set_default_channel(self, guild_id: int, channel_id: int) -> LogConfig:
		"""Set the fallback log channel."""
		return await self._update(guild_id, lambda cfg: replace(cfg, channel_id=channel_id))

	async def exclude_channels(self, guild_id: int, channel_ids: Iterable[int]) -> LogConfig:
		"""Exclude one or more channels from logging."""
		return await self._update(
			guild_id, lambda cfg: replace(cfg, excluded_channels=cfg.excluded_channels | frozenset(channel_ids))
		)

	async def include_channels(self, guild_id: int, channel_ids: Iterable[int]) -> LogConfig:
		"""Stop excluding one or more channels from logging."""
		return await self._update(
			guild_id, lambda cfg: replace(cfg, excluded_channels=cfg.excluded_channels - frozenset(channel_ids))
		)
