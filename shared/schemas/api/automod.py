"""AutoMod: the bot's message filters (phrases, links, invites, spam, mentions, line count)."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from api.snowflake import Snowflake

__all__ = (
	"AUTOMOD_SETTING",
	"AutoModActionScope",
	"AutoModActionsPatch",
	"AutoModBypassScope",
	"AutoModBypassesPatch",
	"AutoModCaseAction",
	"AutoModConfig",
	"AutoModConfigPatch",
	"AutoModFeature",
	"AutoModFeatureUpdate",
	"InviteRuleUpdate",
	"LinesRuleUpdate",
	"LinkRuleUpdate",
	"MentionRuleUpdate",
	"PhraseRuleUpdate",
	"SpamRuleUpdate",
)

AUTOMOD_SETTING = "automod"
"""The setting key the bot registers and INVALIDATE_SETTING events name."""

AutoModFeature = Literal["phrase", "link", "invite", "spam", "mention", "lines"]
AutoModCaseAction = Literal["warn", "mute", "kick", "ban"]
AutoModBypassScope = Literal["global", "phrase", "link", "invite", "spam", "mention", "lines"]
AutoModActionScope = Literal["default", "phrase", "link", "invite", "spam", "mention", "lines"]


class AutoModConfig(BaseModel):
	"""A guild's AutoMod configuration. Off with no settings if the guild never configured it."""

	enabled: bool = False
	settings: dict[str, Any] = {}
	"""Rules, bypasses and actions. The bot fills in defaults for missing parts, so the API stores it as given."""


class AutoModConfigPatch(BaseModel):
	"""Toggle AutoMod globally for a guild."""

	enabled: bool


class PhraseRuleUpdate(BaseModel):
	"""Patch for the phrase filter rule."""

	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	phrases: list[str] | None = Field(default=None, max_length=500)


class LinkRuleUpdate(BaseModel):
	"""Patch for the link filter rule."""

	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	allowlist: list[str] | None = Field(default=None, max_length=500)


class InviteRuleUpdate(BaseModel):
	"""Patch for the Discord invite filter rule."""

	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	allowlist: list[str] | None = Field(default=None, max_length=500)


class SpamRuleUpdate(BaseModel):
	"""Patch for the spam rate rule."""

	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	max_messages: int | None = Field(default=None, ge=2, le=100)
	window_seconds: float | None = Field(default=None, gt=0, le=300)


class MentionRuleUpdate(BaseModel):
	"""Patch for the mass-mention rule."""

	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	limit: int | None = Field(default=None, ge=1, le=100)


class LinesRuleUpdate(BaseModel):
	"""Patch for the maximum line count rule."""

	model_config = ConfigDict(extra="forbid")

	enabled: bool | None = None
	limit: int | None = Field(default=None, ge=1, le=200)


AutoModFeatureUpdate = (
	PhraseRuleUpdate | LinkRuleUpdate | InviteRuleUpdate | SpamRuleUpdate | MentionRuleUpdate | LinesRuleUpdate
)


class AutoModBypassesPatch(BaseModel):
	"""Patch for global or per-feature AutoMod bypasses."""

	scope: AutoModBypassScope
	channels: list[Snowflake] | None = None
	categories: list[Snowflake] | None = None
	users: list[Snowflake] | None = None
	roles: list[Snowflake] | None = None


class AutoModActionsPatch(BaseModel):
	"""Patch for default or per-feature AutoMod violation actions."""

	scope: AutoModActionScope = "default"
	delete: bool | None = None
	notify: bool | None = None
	notify_duration: int | None = Field(default=None, ge=0, le=300)
	case: AutoModCaseAction | None = None
	mute_duration: str | None = Field(default=None, min_length=1, max_length=32)
