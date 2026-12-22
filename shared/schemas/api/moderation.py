"""Moderation cases and the guild's case retention."""

import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from api.snowflake import Snowflake

__all__ = (
	"ESCALATION_SETTING",
	"MAX_ESCALATION_RULES",
	"MAX_MUTE_DURATION_SECONDS",
	"RETENTION_SETTING",
	"CaseClosed",
	"CaseCreate",
	"CaseEscalationConfig",
	"CaseEscalationRule",
	"CaseFilter",
	"CasePatch",
	"CaseRecord",
	"CaseRetention",
	"CaseUpdate",
	"PendingCase",
	"Retention",
	"TempRole",
	"TempRoleCreate",
)

RETENTION_SETTING = "mod.retention"
"""The setting key the bot registers and INVALIDATE_SETTING events name."""

ESCALATION_SETTING = "mod.escalation"
"""The setting key for automatic case escalation rules."""

MAX_ESCALATION_RULES = 20
MAX_MUTE_DURATION_SECONDS = 28 * 24 * 60 * 60
MAX_ESCALATION_WINDOW_SECONDS = 365 * 24 * 60 * 60

Retention = Literal["keep", "delete"]
"""What closing a case does: mark it inactive (``keep``) or remove it (``delete``)."""

CaseFilter = Literal["open", "active", "expired", "all"]
"""Which of a user's cases to list.

``open``: still in force (``active``), regardless of expiry. ``active``: open and not past expiry. ``expired``:
closed, or open but past expiry. ``all``: every case.
"""


class CaseRetention(BaseModel):
	"""A guild's case retention."""

	retention: Retention = "keep"


class CaseCreate(BaseModel):
	"""A new case."""

	case_id: Snowflake
	"""The ID of the message that triggered the case."""
	type: int = Field(ge=1, le=5)
	"""1 warn, 2 mute, 3 kick, 4 ban, 5 softban."""
	user_id: Snowflake
	moderator_id: Snowflake
	reason: str | None = None
	expires: datetime.datetime | None = None
	message: str | None = None
	active: bool = True
	created: datetime.datetime


class CaseRecord(CaseCreate):
	"""A stored case."""

	guild_id: Snowflake


class CaseUpdate(BaseModel):
	"""A case's new reason, expiry and message. Every field is written, ``None`` included."""

	reason: str | None = None
	expires: datetime.datetime | None = None
	message: str | None = None


class CasePatch(BaseModel):
	"""Partial update to a moderation case's reason or message from the dashboard."""

	reason: str | None = None
	message: str | None = None


class CaseClosed(BaseModel):
	"""What closing a case did, following the guild's retention."""

	outcome: Literal["deleted", "deactivated"]


class PendingCase(BaseModel):
	"""An open case that expires."""

	case_id: Snowflake
	guild_id: Snowflake
	expires: datetime.datetime


class TempRoleCreate(BaseModel):
	"""A temporary role assignment to record or refresh."""

	user_id: Snowflake
	role_id: Snowflake
	expires: datetime.datetime


class TempRole(TempRoleCreate):
	"""A stored temporary role assignment."""

	id: int
	guild_id: Snowflake


class CaseEscalationRule(BaseModel):
	"""Automatic escalation rule: after ``threshold`` matching cases (optionally within ``window_seconds``), open a case."""

	threshold: int = Field(ge=1, le=100)
	trigger_types: Annotated[list[Annotated[int, Field(ge=1, le=5)]], Field(max_length=5)] = []
	"""Case types that count toward ``threshold``. Empty means any case type."""
	window_seconds: int | None = Field(default=None, ge=60, le=MAX_ESCALATION_WINDOW_SECONDS)
	"""Rolling time window in seconds. ``None`` counts all time."""
	action_type: int = Field(ge=1, le=5)
	"""The escalated case type: 1 warn, 2 mute, 3 kick, 4 ban, 5 softban."""
	action_duration_seconds: int | None = Field(default=None, ge=60, le=MAX_ESCALATION_WINDOW_SECONDS)
	"""Duration for the escalated case. Required (<= 28 days) for mute, optional for warn/ban, unset for kick/softban."""
	action_reason: str | None = Field(default=None, max_length=500)

	@model_validator(mode="after")
	def _validate_rule(self) -> Self:
		self.trigger_types = sorted(set(self.trigger_types))
		if self.action_reason is not None:
			stripped = self.action_reason.strip()
			self.action_reason = stripped or None
		if self.action_type == 2:
			if self.action_duration_seconds is None:
				raise ValueError("mute escalation requires a duration")
			if self.action_duration_seconds > MAX_MUTE_DURATION_SECONDS:
				raise ValueError("mute duration cannot exceed 28 days")
		elif self.action_type in (3, 5):
			self.action_duration_seconds = None
		return self


class CaseEscalationConfig(BaseModel):
	"""A guild's automatic case escalation settings."""

	enabled: bool = False
	rules: Annotated[list[CaseEscalationRule], Field(max_length=MAX_ESCALATION_RULES)] = []
