"""Log configuration: which server events the bot logs, and where."""

import re

from pydantic import BaseModel, field_validator

from api.snowflake import Snowflake

__all__ = (
	"ALL_LOG_MODULES",
	"LOG_MODULES",
	"LOG_SETTING",
	"GuildLogConfig",
	"LogConfig",
	"LogConfigUpdate",
	"LogEventChannelUpdate",
	"LogModulesUpdate",
)

LOG_SETTING = "log"
"""The setting key the bot registers and INVALIDATE_SETTING events name."""

ALL_LOG_MODULES = "*"
"""A module name meaning every module, including ones added later. New configurations start with it."""

LOG_MODULES: frozenset[str] = frozenset(
	{
		"on_message_delete",
		"on_bulk_message_delete",
		"on_message_edit",
		"on_guild_channel_create",
		"on_guild_channel_delete",
		"on_guild_channel_update",
		"on_guild_channel_pins_update",
		"on_guild_role_create",
		"on_guild_role_update",
		"on_guild_role_delete",
		"on_member_join",
		"on_member_remove",
		"on_member_update",
		"on_member_ban",
		"on_member_unban",
		"on_voice_state_update",
		"on_automod_rule_create",
		"on_automod_rule_update",
		"on_automod_rule_delete",
		"on_automod_action",
		"on_guild_update",
		"on_guild_emojis_update",
		"on_guild_stickers_update",
		"on_invite_create",
		"on_invite_delete",
		"on_webhooks_update",
		"on_guild_integrations_update",
		"on_raw_integration_delete",
		"on_thread_create",
		"on_thread_delete",
		"on_thread_update",
		"on_thread_join",
		"on_thread_remove",
		"on_thread_member_join",
		"on_thread_member_remove",
		"on_scheduled_event_create",
		"on_scheduled_event_delete",
		"on_scheduled_event_update",
		"on_soundboard_sound_create",
		"on_soundboard_sound_delete",
		"on_soundboard_sound_update",
		"on_stage_instance_create",
		"on_stage_instance_delete",
		"on_stage_instance_update",
		"on_reaction_add",
		"on_reaction_remove",
		"on_reaction_clear",
		"on_reaction_clear_emoji",
		"on_poll_vote_add",
		"on_poll_vote_remove",
	}
)

_WEBHOOK_URL_RE = re.compile(r"https://discord\.com/api/webhooks/\d+/[A-Za-z0-9._-]+")


class LogConfig(BaseModel):
	"""A guild's log configuration."""

	enabled: bool = True
	channel_id: Snowflake | None = None
	"""The default channel, for events without a channel of their own."""
	channels: dict[str, Snowflake] = {}
	"""Event name -> the channel that event is logged in."""
	modules: list[str] = [ALL_LOG_MODULES]
	"""The events that are logged."""
	webhook_url: str | None = None
	excluded_channels: list[Snowflake] = []
	"""Channel IDs whose events are skipped by logging."""


class GuildLogConfig(LogConfig):
	"""A guild's log configuration, with the guild's ID."""

	guild_id: Snowflake


class LogConfigUpdate(BaseModel):
	"""Partial update to a guild's log configuration."""

	enabled: bool | None = None
	channel_id: Snowflake | None = None
	webhook_url: str | None = None
	excluded_channels: list[Snowflake] | None = None

	@field_validator("webhook_url")
	@classmethod
	def _validate_webhook_url(cls, value: str | None) -> str | None:
		if value is not None and _WEBHOOK_URL_RE.fullmatch(value) is None:
			raise ValueError("webhook_url must match https://discord.com/api/webhooks/<id>/<token>")
		return value


class LogModulesUpdate(BaseModel):
	"""Modules to enable or disable for guild event logging."""

	enable: list[str] = []
	disable: list[str] = []

	@field_validator("enable", "disable")
	@classmethod
	def _validate_modules(cls, values: list[str]) -> list[str]:
		for entry in values:
			if entry != ALL_LOG_MODULES and entry not in LOG_MODULES:
				raise ValueError(f"unknown log module: {entry}")
		return values


class LogEventChannelUpdate(BaseModel):
	"""Per-event logging channel override."""

	channel_id: Snowflake | None = None
