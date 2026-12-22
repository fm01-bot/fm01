"""Server defense settings: antialt, whitelist, verification CAPTCHA, and role-based auto-nicknames."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from api.snowflake import Snowflake

__all__ = (
	"AUTONICK_SETTING",
	"DEFENSE_SETTING",
	"MAX_AUTONICK_RULES",
	"MAX_WHITELIST_USERS",
	"AntiAltConfig",
	"AutoNickConfig",
	"AutoNickRule",
	"GuildServerDefense",
	"ServerDefenseConfig",
	"VerificationConfig",
	"VerificationMessage",
	"VerificationMode",
	"WhitelistConfig",
)

DEFENSE_SETTING = "defense"
"""The setting key for antialt, whitelist, and verification."""

AUTONICK_SETTING = "autonick"
"""The setting key for role-based auto-nicknames."""

MAX_AUTONICK_RULES = 25
MAX_WHITELIST_USERS = 1000

VerificationMode = Literal["code", "image", "audio"]


class AntiAltConfig(BaseModel):
	"""Automatically kick joining accounts younger than ``min_account_age_days``."""

	enabled: bool = False
	min_account_age_days: int = Field(default=7, ge=1, le=3650)


class WhitelistConfig(BaseModel):
	"""Server-entry allowlist. Listed users also bypass antialt."""

	enabled: bool = False
	user_ids: Annotated[list[Snowflake], Field(max_length=MAX_WHITELIST_USERS)] = []

	@model_validator(mode="after")
	def _unique(self) -> Self:
		if len(set(self.user_ids)) != len(self.user_ids):
			raise ValueError("each user can be in the whitelist only once")
		return self


class VerificationConfig(BaseModel):
	"""In-server verification panel settings."""

	enabled: bool = False
	channel_id: Snowflake | None = None
	message_channel_id: Snowflake | None = None
	message_id: Snowflake | None = None
	role_id: Snowflake | None = None
	mode: VerificationMode = "code"
	max_attempts: int = Field(default=3, ge=1, le=10)


class VerificationMessage(BaseModel):
	"""The posted verification panel message location."""

	channel_id: Snowflake | None = None
	message_id: Snowflake | None = None


class ServerDefenseConfig(BaseModel):
	"""Combined server defense configuration for a guild."""

	antialt: AntiAltConfig = Field(default_factory=AntiAltConfig)
	whitelist: WhitelistConfig = Field(default_factory=WhitelistConfig)
	verification: VerificationConfig = Field(default_factory=VerificationConfig)


class GuildServerDefense(ServerDefenseConfig):
	"""Server defense configuration with its guild ID."""

	guild_id: Snowflake


class AutoNickRule(BaseModel):
	"""Nickname template applied when a member holds ``role_id``."""

	role_id: Snowflake
	template: str = Field(min_length=1, max_length=64)


class AutoNickConfig(BaseModel):
	"""Role-based auto-nickname rules for a guild."""

	rules: Annotated[list[AutoNickRule], Field(max_length=MAX_AUTONICK_RULES)] = []

	@model_validator(mode="after")
	def _unique_roles(self) -> Self:
		ids = [r.role_id for r in self.rules]
		if len(set(ids)) != len(ids):
			raise ValueError("each role can have at most one auto-nickname rule")
		return self
