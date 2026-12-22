"""Signing in to the dashboard and choosing a guild."""

from datetime import datetime

from pydantic import BaseModel, Field

from api.snowflake import Snowflake

__all__ = (
	"DashboardUser",
	"GuildChannel",
	"GuildEmoji",
	"GuildRole",
	"GuildSetupStatus",
	"ManagedGuild",
	"SessionExchange",
	"SessionGrant",
	"UserLookup",
)


class SessionExchange(BaseModel):
	"""The Discord OAuth2 authorization code the dashboard received, to trade for a dashboard session."""

	code: str
	redirect_uri: str
	"""The redirect URI the code was issued for. Discord requires it again."""


class DashboardUser(BaseModel):
	"""A Discord user's profile (username and avatar)."""

	id: Snowflake
	username: str
	global_name: str | None = None
	avatar: str | None = None
	"""Discord avatar hash. ``None`` for the default avatar."""


class UserLookup(BaseModel):
	"""Discord user IDs to resolve to usernames and avatars."""

	user_ids: list[Snowflake] = Field(max_length=100)


class SessionGrant(BaseModel):
	"""A new dashboard session."""

	token: str
	"""The dashboard session token. Send it as ``Authorization: Bearer <token>`` and keep it out of the browser."""
	expires_at: datetime
	user: DashboardUser


class ManagedGuild(BaseModel):
	"""A guild the signed-in user is a guild manager of."""

	id: Snowflake
	name: str
	icon: str | None = None
	"""Discord icon hash."""
	is_in_server: bool
	"""Whether the bot is in the guild."""
	is_setup: bool
	"""Whether the guild passes all six server security and verification criteria."""
	first_setup_pending: bool = False
	"""Whether the dashboard shows the first setup: the bot was invited to a guild without settings, and nobody has
	finished or skipped it yet."""


class GuildSetupStatus(BaseModel):
	"""Evaluation of a guild's six server security and verification criteria."""

	is_setup: bool
	everyone_no_mod_perms: bool
	mfa_required: bool
	single_admin_role: bool
	everyone_read_history: bool
	verification_enabled: bool
	everyone_no_external_apps: bool


class GuildChannel(BaseModel):
	"""A Discord guild channel."""

	id: Snowflake
	name: str
	type: str
	position: int = 0
	parent_id: Snowflake | None = None


class GuildRole(BaseModel):
	"""A Discord guild role."""

	id: Snowflake
	name: str
	color: int = 0
	position: int = 0
	permissions: str
	managed: bool = False
	mentionable: bool = False


class GuildEmoji(BaseModel):
	"""A custom emoji in a Discord guild."""

	id: Snowflake
	name: str
	animated: bool = False
	available: bool = True
