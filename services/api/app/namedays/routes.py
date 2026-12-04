"""Internal and Dashboard routes for Hungarian Community name-day announcements."""

from __future__ import annotations

from api import ErrorCode, GuildNamedayConfig, NamedayConfig, NamedaySentDate, Snowflake
from fastapi import APIRouter, Response

from app.auth import ManagedGuildId, Origin, State
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["namedays"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/namedays", tags=["namedays"])


@internal.get("/settings/namedays")
async def internal_all_namedays(state: State) -> list[GuildNamedayConfig]:
	"""List all guilds with name-day announcements enabled."""
	return await state.namedays.all()


@internal.get("/guilds/{guild_id}/settings/namedays")
async def internal_get_namedays(guild_id: Snowflake, state: State) -> NamedayConfig:
	"""Get a guild's name-day configuration."""
	return await state.namedays.get(guild_id)


@internal.put("/guilds/{guild_id}/settings/namedays")
async def internal_set_namedays(
	guild_id: Snowflake, body: NamedayConfig, state: State, origin: Origin = None
) -> NamedayConfig:
	"""Replace a guild's name-day configuration."""
	return await state.namedays.set(guild_id, body, origin)


@internal.post("/guilds/{guild_id}/settings/namedays/sent", status_code=204)
async def internal_mark_nameday_sent(guild_id: Snowflake, body: NamedaySentDate, state: State) -> Response:
	"""Record the date a guild received today's name-day announcement."""
	await state.namedays.mark_sent(guild_id, body.sent_date)
	return Response(status_code=204)


@dashboard.get("")
async def get_namedays(guild_id: ManagedGuildId, state: State) -> NamedayConfig:
	"""Get a guild's name-day announcement configuration."""
	return await state.namedays.get(guild_id)


@dashboard.put("")
async def set_namedays(guild_id: ManagedGuildId, body: NamedayConfig, state: State) -> NamedayConfig:
	"""Replace a guild's name-day configuration.

	Enabling name days is allowed only on Hungarian-language Community servers.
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
				"name days are only available on Hungarian Community servers",
			)
	return await state.namedays.set(guild_id, body, origin=None)
