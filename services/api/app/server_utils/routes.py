"""Internal and Dashboard routes for server stats channels, reminders, and Hungarian Community name days."""

from __future__ import annotations

from typing import Annotated

from api import (
	ErrorCode,
	GuildNamedayConfig,
	GuildServerStats,
	NamedayConfig,
	NamedaySentDate,
	Reminder,
	ReminderCreate,
	ServerStatsConfig,
	Snowflake,
)
from fastapi import APIRouter, Query, Response

from app.auth import ManagedGuildId, Origin, State
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["server_utils"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings", tags=["server_utils"])


# --- Internal: server stats ---


@internal.get("/settings/server-stats")
async def internal_all_stats(state: State) -> list[GuildServerStats]:
	"""List every guild's server stats channels."""
	return await state.server_utils.all_stats()


@internal.get("/guilds/{guild_id}/settings/server-stats")
async def internal_get_stats(guild_id: Snowflake, state: State) -> ServerStatsConfig:
	"""Get a guild's server stats channels."""
	return await state.server_utils.get_stats(guild_id)


@internal.put("/guilds/{guild_id}/settings/server-stats")
async def internal_set_stats(
	guild_id: Snowflake, body: ServerStatsConfig, state: State, origin: Origin = None
) -> ServerStatsConfig:
	"""Replace a guild's server stats channels."""
	return await state.server_utils.set_stats(guild_id, body, origin)


# --- Internal: reminders ---


@internal.get("/reminders/pending")
async def internal_pending_reminders(state: State) -> list[Reminder]:
	"""List all active reminders."""
	return await state.server_utils.pending_reminders()


@internal.get("/reminders/{reminder_id}")
async def internal_get_reminder(reminder_id: int, state: State) -> Reminder:
	"""Get a reminder by ID."""
	rec = await state.server_utils.get_reminder(reminder_id)
	if rec is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such reminder")
	return rec


@internal.get("/users/{user_id}/reminders")
async def internal_user_reminders(user_id: Snowflake, state: State) -> list[Reminder]:
	"""List a user's pending reminders."""
	return await state.server_utils.list_user_reminders(user_id)


@internal.post("/reminders", status_code=201)
async def internal_create_reminder(body: ReminderCreate, state: State) -> Reminder:
	"""Create a personal reminder."""
	return await state.server_utils.create_reminder(body)


@internal.delete("/reminders/{reminder_id}", status_code=204)
async def internal_delete_reminder(
	reminder_id: int, state: State, user_id: Annotated[Snowflake | None, Query()] = None
) -> Response:
	"""Delete a reminder (optionally scoped to its owner)."""
	await state.server_utils.delete_reminder(reminder_id, user_id=user_id)
	return Response(status_code=204)


# --- Internal: namedays ---


@internal.get("/settings/namedays")
async def internal_all_namedays(state: State) -> list[GuildNamedayConfig]:
	"""List all guilds with name-day announcements enabled."""
	return await state.server_utils.all_namedays()


@internal.get("/guilds/{guild_id}/settings/namedays")
async def internal_get_namedays(guild_id: Snowflake, state: State) -> NamedayConfig:
	"""Get a guild's name-day configuration."""
	return await state.server_utils.get_namedays(guild_id)


@internal.put("/guilds/{guild_id}/settings/namedays")
async def internal_set_namedays(
	guild_id: Snowflake, body: NamedayConfig, state: State, origin: Origin = None
) -> NamedayConfig:
	"""Replace a guild's name-day configuration."""
	return await state.server_utils.set_namedays(guild_id, body, origin)


@internal.post("/guilds/{guild_id}/settings/namedays/sent", status_code=204)
async def internal_mark_nameday_sent(guild_id: Snowflake, body: NamedaySentDate, state: State) -> Response:
	"""Record the date a guild received today's name-day announcement."""
	await state.server_utils.mark_nameday_sent(guild_id, body.sent_date)
	return Response(status_code=204)


# --- Dashboard ---


@dashboard.get("/server-stats")
async def get_server_stats(guild_id: ManagedGuildId, state: State) -> ServerStatsConfig:
	"""Get a guild's server stats channels."""
	return await state.server_utils.get_stats(guild_id)


@dashboard.put("/server-stats")
async def set_server_stats(guild_id: ManagedGuildId, body: ServerStatsConfig, state: State) -> ServerStatsConfig:
	"""Replace a guild's server stats channels."""
	return await state.server_utils.set_stats(guild_id, body, origin=None)


@dashboard.get("/namedays")
async def get_namedays(guild_id: ManagedGuildId, state: State) -> NamedayConfig:
	"""Get a guild's name-day announcement configuration."""
	return await state.server_utils.get_namedays(guild_id)


@dashboard.put("/namedays")
async def set_namedays(guild_id: ManagedGuildId, body: NamedayConfig, state: State) -> NamedayConfig:
	"""Replace a guild's name-day configuration.

	Enabling name days is allowed only on Hungarian-language Community servers where the bot is present.
	"""
	if body.enabled:
		guild = await state.discord.guild(guild_id)
		if guild is None:
			raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
		features = set(guild.get("features") or ())
		override = (await state.guild_settings.locale(guild_id)).locale
		preferred = str(guild.get("preferred_locale") or "")
		eff = (override if override is not None else preferred).lower()
		is_hu = eff == "hu" or eff.startswith("hu-")
		if "COMMUNITY" not in features or not is_hu:
			raise ApiError(
				ErrorCode.FORBIDDEN,
				"name days are only available on Hungarian Community servers where the bot is present",
			)
	return await state.server_utils.set_namedays(guild_id, body, origin=None)
