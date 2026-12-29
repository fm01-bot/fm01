"""Dashboard API routes for sign-in and the signed-in user."""

from __future__ import annotations

from api import (
	DashboardUser,
	ErrorCode,
	GuildChannel,
	GuildEmoji,
	GuildRole,
	GuildSetupStatus,
	ManagedGuild,
	SessionExchange,
	SessionGrant,
	UserLookup,
)
from fastapi import APIRouter, status

from app.auth import AnySession, CurrentSession, ManagedGuildId, State
from app.dashboard.discord import REQUIRED_SCOPES
from app.errors import ApiError

__all__ = ("dashboard",)

dashboard = APIRouter(tags=["account"])


@dashboard.post("/auth/exchange")
async def exchange(body: SessionExchange, state: State) -> SessionGrant:
	"""Trade a Discord OAuth2 code for a dashboard session.

	Keep the returned token on the dashboard's server, never in the browser.

	\f
	Args:
		body: The OAuth2 code and its redirect URI.
		state: The app state.

	Returns:
		The session token, its expiry and the user.

	Raises:
		ApiError: ``not_found`` if sign-in isn't configured. ``unauthorized`` if Discord rejects the code.
			``forbidden`` if the ``identify`` or ``guilds`` scope is missing. ``blacklisted`` if the user is.
	"""
	if not state.config.dashboard_enabled:
		raise ApiError(ErrorCode.NOT_FOUND, "dashboard sign-in is not configured")
	tokens = await state.discord.exchange_code(body.code, body.redirect_uri)
	if missing := REQUIRED_SCOPES - tokens.scopes:
		await state.discord.revoke(tokens.access_token)
		raise ApiError(ErrorCode.FORBIDDEN, f"missing OAuth2 scopes: {', '.join(sorted(missing))}")
	user = await state.discord.current_user(tokens.access_token)
	if await state.blacklist.is_blacklisted("user", user.id):
		await state.discord.revoke(tokens.access_token)
		raise ApiError(ErrorCode.BLACKLISTED, "you are blacklisted")
	token, expires_at = await state.sessions.create(user, tokens)
	return SessionGrant(token=token, expires_at=expires_at, user=user)


@dashboard.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(session: AnySession, state: State) -> None:
	"""Sign out and revoke the user's Discord tokens. Blacklisted users may too.

	\f
	Args:
		session: The caller's dashboard session.
		state: The app state.
	"""
	await state.sessions.revoke(session.id)
	await state.discord.revoke(session.discord.refresh_token)


@dashboard.get("/me")
async def me(session: CurrentSession) -> DashboardUser:
	"""Get the signed-in user's Discord profile, as of sign-in.

	\f
	Args:
		session: The caller's dashboard session.

	Returns:
		The user's profile.
	"""
	return session.user


@dashboard.get("/guilds")
async def guilds(session: CurrentSession, state: State) -> list[ManagedGuild]:
	"""List the guilds the signed-in user manages, with or without the bot.

	\f
	Args:
		session: The caller's dashboard session.
		state: The app state.

	Returns:
		The managed guilds.

	Raises:
		ApiError: ``unauthorized`` if Discord rejects the user's tokens. ``discord_unavailable`` if Discord fails.
	"""
	return await state.access.managed_guilds(session)


@dashboard.get("/guilds/{guild_id}/setup")
async def guild_setup(guild_id: ManagedGuildId, state: State) -> GuildSetupStatus:
	"""Get a guild's six security and verification setup criteria.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The setup breakdown.
	"""
	return await state.access.setup_status(guild_id)


@dashboard.get("/guilds/{guild_id}/channels")
async def guild_channels(guild_id: ManagedGuildId, state: State) -> list[GuildChannel]:
	"""List a guild's channels.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The guild's channels.
	"""
	return await state.access.guild_channels(guild_id)


@dashboard.get("/guilds/{guild_id}/roles")
async def guild_roles(guild_id: ManagedGuildId, state: State) -> list[GuildRole]:
	"""List a guild's roles.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The guild's roles.
	"""
	return await state.access.guild_roles(guild_id)


@dashboard.get("/guilds/{guild_id}/emojis")
async def guild_emojis(guild_id: ManagedGuildId, state: State) -> list[GuildEmoji]:
	"""List a guild's custom emojis.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The guild's custom emojis.
	"""
	return await state.access.guild_emojis(guild_id)


@dashboard.post("/users/lookup")
async def lookup_users(body: UserLookup, _session: CurrentSession, state: State) -> list[DashboardUser]:
	"""Resolve up to 100 Discord user IDs to usernames and avatars, cached in Redis.

	\f
	Args:
		body: The Discord user IDs to look up.
		_session: The caller's dashboard session.
		state: The app state.

	Returns:
		The resolved Discord user profiles.
	"""
	return await state.access.resolve_users(body.user_ids)
