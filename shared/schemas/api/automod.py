"""AutoMod: the bot's message filters (phrases, links, invites, spam, mentions, line count)."""

import re
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from api.moderation import MAX_MUTE_DURATION_SECONDS
from api.snowflake import Snowflake

__all__ = (
	"AUTOMOD_SETTING",
	"DEFAULT_AUTOMOD_CASE_DURATION_SECONDS",
	"MAX_AUTOMOD_CASE_DURATION_SECONDS",
	"MIN_AUTOMOD_CASE_DURATION_SECONDS",
	"AutoModActionScope",
	"AutoModActionsPatch",
	"AutoModBypassScope",
	"AutoModBypassesPatch",
	"AutoModCaseAction",
	"AutoModCaseConfig",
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
	"normalize_automod_action",
	"parse_automod_case",
)

AUTOMOD_SETTING = "automod"
"""The setting key the bot registers and INVALIDATE_SETTING events name."""

DEFAULT_AUTOMOD_CASE_DURATION_SECONDS = 7 * 24 * 60 * 60
MIN_AUTOMOD_CASE_DURATION_SECONDS = 60
MAX_AUTOMOD_CASE_DURATION_SECONDS = 365 * 24 * 60 * 60
_DEFAULT_LEGACY_MUTE_SECONDS = 300

_LEGACY_DURATION_PATTERN = re.compile(r"(?:\d+\s*[a-z]+\s*)+")
_LEGACY_DURATION_TOKEN = re.compile(r"(\d+)\s*([a-z]+)")
_LEGACY_DURATION_UNITS: dict[str, int] = {
	"y": 365 * 24 * 60 * 60,
	"yr": 365 * 24 * 60 * 60,
	"yrs": 365 * 24 * 60 * 60,
	"year": 365 * 24 * 60 * 60,
	"years": 365 * 24 * 60 * 60,
	"mo": 30 * 24 * 60 * 60,
	"mos": 30 * 24 * 60 * 60,
	"month": 30 * 24 * 60 * 60,
	"months": 30 * 24 * 60 * 60,
	"w": 7 * 24 * 60 * 60,
	"wk": 7 * 24 * 60 * 60,
	"wks": 7 * 24 * 60 * 60,
	"week": 7 * 24 * 60 * 60,
	"weeks": 7 * 24 * 60 * 60,
	"d": 24 * 60 * 60,
	"dy": 24 * 60 * 60,
	"dys": 24 * 60 * 60,
	"day": 24 * 60 * 60,
	"days": 24 * 60 * 60,
	"h": 60 * 60,
	"hr": 60 * 60,
	"hrs": 60 * 60,
	"hour": 60 * 60,
	"hours": 60 * 60,
	"m": 60,
	"mn": 60,
	"mns": 60,
	"min": 60,
	"mins": 60,
	"minute": 60,
	"minutes": 60,
	"s": 1,
	"sec": 1,
	"secs": 1,
	"second": 1,
	"seconds": 1,
}

AutoModFeature = Literal["phrase", "link", "invite", "spam", "mention", "lines"]
AutoModCaseAction = Literal["warn", "mute", "kick", "ban", "softban"]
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


class AutoModCaseConfig(BaseModel):
	"""The moderation case AutoMod opens on a violation."""

	model_config = ConfigDict(extra="forbid")

	type: AutoModCaseAction = "warn"
	duration_seconds: int | None = Field(
		default=None, ge=MIN_AUTOMOD_CASE_DURATION_SECONDS, le=MAX_AUTOMOD_CASE_DURATION_SECONDS
	)
	reason: str | None = Field(default=None, max_length=500)

	@model_validator(mode="after")
	def _validate_case(self) -> Self:
		if self.reason is not None:
			stripped = self.reason.strip()
			self.reason = stripped or None
		if self.type == "mute":
			if self.duration_seconds is None:
				raise ValueError("mute action requires a duration")
			if self.duration_seconds > MAX_MUTE_DURATION_SECONDS:
				raise ValueError("mute duration cannot exceed 28 days")
		elif self.type in ("kick", "softban"):
			self.duration_seconds = None
		return self


class AutoModActionsPatch(BaseModel):
	"""Patch for default or per-feature AutoMod violation actions."""

	model_config = ConfigDict(extra="forbid")

	scope: AutoModActionScope = "default"
	delete: bool | None = None
	case: AutoModCaseConfig | None = None


def _parse_legacy_mute_duration(raw: Any) -> int:
	if isinstance(raw, bool):
		return _DEFAULT_LEGACY_MUTE_SECONDS
	if isinstance(raw, int):
		if raw <= 0:
			return _DEFAULT_LEGACY_MUTE_SECONDS
		return max(MIN_AUTOMOD_CASE_DURATION_SECONDS, min(raw, MAX_MUTE_DURATION_SECONDS))
	if not isinstance(raw, str):
		return _DEFAULT_LEGACY_MUTE_SECONDS

	text = raw.strip().lower()
	if not text:
		return _DEFAULT_LEGACY_MUTE_SECONDS
	if text.isdigit():
		total = int(text)
	else:
		if not _LEGACY_DURATION_PATTERN.fullmatch(text):
			return _DEFAULT_LEGACY_MUTE_SECONDS
		total = 0
		for amount_str, unit in _LEGACY_DURATION_TOKEN.findall(text):
			multiplier = _LEGACY_DURATION_UNITS.get(unit)
			if multiplier is None:
				return _DEFAULT_LEGACY_MUTE_SECONDS
			total += int(amount_str) * multiplier

	if total <= 0:
		return _DEFAULT_LEGACY_MUTE_SECONDS
	return max(MIN_AUTOMOD_CASE_DURATION_SECONDS, min(total, MAX_MUTE_DURATION_SECONDS))


def _coerce_legacy_case_action(raw: str) -> AutoModCaseAction | None:
	match raw:
		case "warn" | "mute" | "kick" | "ban" | "softban":
			return raw
		case _:
			return None


def parse_automod_case(raw: Any, *, legacy_mute_duration: Any = None) -> AutoModCaseConfig | None:
	"""Parse a stored or legacy AutoMod ``case`` value into an ``AutoModCaseConfig``."""
	if raw is None:
		return None
	if isinstance(raw, AutoModCaseConfig):
		return raw
	if isinstance(raw, dict):
		try:
			return AutoModCaseConfig.model_validate(raw)
		except ValidationError:
			return None
	if isinstance(raw, str):
		action = _coerce_legacy_case_action(raw)
		if action is None:
			return None
		duration = _parse_legacy_mute_duration(legacy_mute_duration) if action == "mute" else None
		return AutoModCaseConfig(type=action, duration_seconds=duration, reason=None)
	return None


def normalize_automod_action(
	raw: Any,
	*,
	is_default: bool = False,
	fallback_mute_duration: Any = None,
	default_raw_case: Any = None,
) -> dict[str, Any]:
	"""Normalize a default or per-feature AutoMod action dict to ``{delete, case}``."""
	source = raw if isinstance(raw, dict) else {}
	result: dict[str, Any] = {}
	mute_duration = source["mute_duration"] if source.get("mute_duration") is not None else fallback_mute_duration

	if is_default:
		delete = source.get("delete")
		result["delete"] = delete if isinstance(delete, bool) else True
		parsed = parse_automod_case(source.get("case"), legacy_mute_duration=mute_duration)
		result["case"] = parsed.model_dump() if parsed is not None else None
		return result

	if isinstance(source.get("delete"), bool):
		result["delete"] = source["delete"]
	if "case" in source:
		parsed = parse_automod_case(source["case"], legacy_mute_duration=mute_duration)
		result["case"] = parsed.model_dump() if parsed is not None else None
	elif "mute_duration" in source and default_raw_case == "mute":
		result["case"] = AutoModCaseConfig(
			type="mute",
			duration_seconds=_parse_legacy_mute_duration(source["mute_duration"]),
			reason=None,
		).model_dump()
	return result
