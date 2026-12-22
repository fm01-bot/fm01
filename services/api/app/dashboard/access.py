"""The guild manager rule for the dashboard."""

from __future__ import annotations

import asyncio
import json
import weakref
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import redis.asyncio as aioredis
from api import DashboardUser, ErrorCode, GuildChannel, GuildEmoji, GuildRole, GuildSetupStatus, ManagedGuild

from app.blacklist.store import BlacklistStore
from app.dashboard.discord import DiscordClient, OAuthTokenSet
from app.dashboard.resources import (
	guild_setup_status,
	list_guild_channels,
	list_guild_emojis,
	list_guild_roles,
	resolve_users,
)
from app.dashboard.sessions import Session, SessionStore
from app.dashboard.setup import decode_state_sync, evaluate_guild_setup
from app.defense.store import DefenseStore
from app.errors import ApiError
from app.settings.store import GuildSettingsStore

__all__ = (
	"ADMINISTRATOR",
	"BAN_MEMBERS",
	"KICK_MEMBERS",
	"MANAGE_GUILD",
	"MANAGE_NICKNAMES",
	"MANAGE_ROLES",
	"MODERATE_MEMBERS",
	"GuildAccess",
	"has_permission",
	"is_guild_manager",
)

KICK_MEMBERS = 1 << 1
BAN_MEMBERS = 1 << 2
ADMINISTRATOR = 1 << 3
MANAGE_GUILD = 1 << 5
MANAGE_NICKNAMES = 1 << 27
MANAGE_ROLES = 1 << 28
MODERATE_MEMBERS = 1 << 40
_REFRESH_MARGIN = timedelta(minutes=1)
_BOT_GUILDS_KEY = "fm01:bot:guilds"
"""The guilds the bot is in, across every cluster: the Redis set the bot's ``RedisStateStore`` keeps."""


def has_permission(guild: dict[str, Any], permission: int) -> bool:
	"""Check whether the user owns the guild, has Administrator, or has a permission in it.

	Args:
		guild: One entry of Discord's ``/users/@me/guilds``.
		permission: The permission bit.

	Returns:
		Whether the user has the permission.
	"""
	permissions = int(guild.get("permissions", 0))
	return bool(guild.get("owner")) or bool(permissions & (ADMINISTRATOR | permission))


def is_guild_manager(guild: dict[str, Any]) -> bool:
	"""Check whether the user owns the guild or has Administrator or Manage Server.

	Args:
		guild: One entry of Discord's ``/users/@me/guilds``.

	Returns:
		Whether the user is a guild manager.
	"""
	return has_permission(guild, MANAGE_GUILD)


class GuildAccess:
	"""Checks guild managers against the user's Discord guild list, cached in Redis.

	Blacklisted guilds are never managed: they aren't listed, and configuring them is refused.

	Args:
		discord: The Discord client.
		sessions: The session store, for saving refreshed Discord tokens.
		blacklist: The blacklist.
		defense: The server defense store, for checking verification readiness.
		guild_settings: The guild settings store, for pending first setups.
		redis: The cache.
		ttl: How long a result is cached. A demoted user keeps access this long.
	"""

	def __init__(
		self,
		discord: DiscordClient,
		sessions: SessionStore,
		blacklist: BlacklistStore,
		defense: DefenseStore,
		guild_settings: GuildSettingsStore,
		redis: aioredis.Redis,
		ttl: timedelta,
	) -> None:
		self._discord = discord
		self._sessions = sessions
		self._blacklist = blacklist
		self._defense = defense
		self._guild_settings = guild_settings
		self._redis = redis
		self._ttl = ttl
		self._refresh_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()
		self._managed_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()
		self._bot_guild_locks: weakref.WeakValueDictionary[int, asyncio.Lock] = weakref.WeakValueDictionary()

	async def managed_guilds(self, session: Session) -> list[ManagedGuild]:
		"""List the guilds the session's user manages, with or without the bot, except blacklisted ones.

		Args:
			session: The user's dashboard session.

		Returns:
			The managed guilds.

		Raises:
			ApiError: ``unauthorized`` if Discord rejects the user's tokens, which also ends the session.
				``discord_unavailable`` if Discord fails.
		"""
		guilds = await self._managed(session)
		blacklisted = await self._blacklist.blacklisted_guilds(int(guild["id"]) for guild in guilds)
		guilds = [guild for guild in guilds if int(guild["id"]) not in blacklisted]
		if not guilds:
			return []
		in_server = await self._redis.smismember(_BOT_GUILDS_KEY, [str(guild["id"]) for guild in guilds])
		in_server_ids = [int(guild["id"]) for guild, present in zip(guilds, in_server, strict=True) if present]
		setup_by_guild: dict[int, bool] = {}
		first_setups: set[int] = set()
		if in_server_ids:
			guild_blobs = await self._redis.mget([f"fm01:guild:{gid}" for gid in in_server_ids])
			roles_blobs = await self._redis.mget([f"fm01:guild:{gid}:roles" for gid in in_server_ids])
			verified = await self._defense.verified_guild_ids(in_server_ids)
			first_setups = await self._guild_settings.first_setup_pending(in_server_ids)
			for gid, guild_raw, roles_raw in zip(in_server_ids, guild_blobs, roles_blobs, strict=True):
				mfa_level, roles = decode_state_sync(guild_raw, roles_raw)
				setup_by_guild[gid] = evaluate_guild_setup(gid, mfa_level, roles, gid in verified).is_setup
		return [
			ManagedGuild(
				id=guild["id"],
				name=guild["name"],
				icon=guild.get("icon"),
				is_in_server=bool(present),
				is_setup=setup_by_guild.get(int(guild["id"]), False) if present else False,
				first_setup_pending=int(guild["id"]) in first_setups,
			)
			for guild, present in zip(guilds, in_server, strict=True)
		]

	async def require_manager(self, session: Session, guild_id: int, permission: int = 0) -> None:
		"""Check that the session's user may configure a guild.

		Args:
			session: The user's dashboard session.
			guild_id: The guild.
			permission: A permission bit the user needs on top, for settings that act on members (owners and
				Administrators have every permission).

		Raises:
			ApiError: ``forbidden`` if the user isn't a guild manager of it or lacks ``permission``. ``blacklisted``
				if the guild is blacklisted. ``not_found`` if the bot isn't in it. Also anything `managed_guilds`
				raises.
		"""
		guild = next((guild for guild in await self._managed(session) if int(guild["id"]) == guild_id), None)
		if guild is None:
			raise ApiError(ErrorCode.FORBIDDEN, "you are not a manager of this guild")
		if permission and not has_permission(guild, permission):
			raise ApiError(ErrorCode.FORBIDDEN, "you lack a permission this setting needs in this guild")
		if await self._blacklist.is_blacklisted("guild", guild_id):
			raise ApiError(ErrorCode.BLACKLISTED, "this guild is blacklisted")
		if not await self._bot_in_guild(guild_id):
			raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")

	async def setup_status(self, guild_id: int) -> GuildSetupStatus:
		"""Evaluate a guild's six security and verification criteria.

		Args:
			guild_id: The guild.

		Returns:
			The setup status breakdown.

		Raises:
			ApiError: ``not_found`` if the bot is not in the guild.
		"""
		return await guild_setup_status(self._redis, self._discord, self._defense, guild_id)

	async def guild_channels(self, guild_id: int) -> list[GuildChannel]:
		"""List a guild's channels.

		Args:
			guild_id: The guild.

		Returns:
			The guild's channels.

		Raises:
			ApiError: ``not_found`` if the bot is not in the guild.
		"""
		return await list_guild_channels(self._redis, self._discord, guild_id)

	async def guild_roles(self, guild_id: int) -> list[GuildRole]:
		"""List a guild's roles.

		Args:
			guild_id: The guild.

		Returns:
			The guild's roles.

		Raises:
			ApiError: ``not_found`` if the bot is not in the guild.
		"""
		return await list_guild_roles(self._redis, self._discord, guild_id)

	async def guild_emojis(self, guild_id: int) -> list[GuildEmoji]:
		"""List a guild's custom emojis.

		Args:
			guild_id: The guild.

		Returns:
			The guild's custom emojis.

		Raises:
			ApiError: ``not_found`` if the bot is not in the guild.
		"""
		return await list_guild_emojis(self._redis, self._discord, guild_id, self._ttl)

	async def guild_preferred_locale(self, guild_id: int) -> str | None:
		"""Return a guild's Discord preferred locale from Redis StateSync, falling back to Discord REST."""
		raw = await self._redis.get(f"fm01:guild:{guild_id}")
		if raw is not None:
			parsed = json.loads(raw)
			if isinstance(parsed, dict) and parsed.get("preferred_locale"):
				return str(parsed["preferred_locale"])
		guild = await self._discord.guild(guild_id)
		if guild is None:
			return None
		preferred = guild.get("preferred_locale")
		return str(preferred) if preferred else None

	async def resolve_users(self, user_ids: Iterable[int]) -> list[DashboardUser]:
		"""Resolve Discord user IDs to usernames and avatars, backed by Redis cache.

		Args:
			user_ids: The Discord user IDs to look up.

		Returns:
			The resolved Discord user profiles in requested order.
		"""
		return await resolve_users(self._redis, self._discord, user_ids)

	async def _managed(self, session: Session) -> list[dict[str, Any]]:
		"""Get the user's managed guilds, as Discord lists them (with ``owner`` and ``permissions``), with caching.

		Concurrent cache misses for one session coalesce behind one lock so a page loading several endpoints in
		parallel makes a single ``/users/@me/guilds`` call instead of tripping Discord's rate limit.

		Raises:
			ApiError: See `managed_guilds`.
		"""
		key = f"dashboard:guilds:{session.id}"
		cached = await self._redis.get(key)
		if cached is not None:
			return json.loads(cached)
		async with _lock_for(self._managed_locks, session.id):
			cached = await self._redis.get(key)
			if cached is not None:
				return json.loads(cached)
			access_token = await self._fresh_access_token(session)
			guilds = [
				{field: guild.get(field) for field in ("id", "name", "icon", "owner", "permissions")}
				for guild in await self._discord.current_user_guilds(access_token)
				if is_guild_manager(guild)
			]
			await self._redis.set(key, json.dumps(guilds), ex=self._ttl)
			return guilds

	async def _bot_in_guild(self, guild_id: int) -> bool:
		"""Check whether the bot is in a guild, with caching and per-guild singleflight locking.

		Args:
			guild_id: The guild.

		Returns:
			Whether the bot is a member.
		"""
		key = f"dashboard:bot_in_guild:{guild_id}"
		cached = await self._redis.get(key)
		if cached is not None:
			return cached in (b"1", "1")
		async with _lock_for(self._bot_guild_locks, guild_id):
			cached = await self._redis.get(key)
			if cached is not None:
				return cached in (b"1", "1")
			present = await self._discord.bot_in_guild(guild_id)
			await self._redis.set(key, "1" if present else "0", ex=self._ttl)
			return present

	async def _fresh_access_token(self, session: Session) -> str:
		"""Get the session's Discord access token, refreshed if it expires within a minute.

		Refreshes of one session run one at a time: Discord rotates the refresh token, so a second refresh with the
		old one would fail and end the session.

		Args:
			session: The user's dashboard session.

		Returns:
			A valid access token.

		Raises:
			ApiError: ``unauthorized`` if the refresh fails, which also ends the session. ``discord_unavailable`` if
				Discord fails.
		"""
		if not _expiring(session.discord):
			return session.discord.access_token
		async with _lock_for(self._refresh_locks, session.id):
			# Another request may have refreshed them while this one waited.
			current = await self._sessions.discord_tokens(session.id)
			if current is None:
				raise ApiError(ErrorCode.UNAUTHORIZED, "invalid or expired session")
			if not _expiring(current):
				return current.access_token
			try:
				tokens: OAuthTokenSet = await self._discord.refresh(current.refresh_token)
			except ApiError as exc:
				if exc.code is ErrorCode.UNAUTHORIZED:
					await self._sessions.revoke(session.id)
				raise
			await self._sessions.update_tokens(session.id, tokens)
			return tokens.access_token


def _lock_for[K](locks: weakref.WeakValueDictionary[K, asyncio.Lock], key: K) -> asyncio.Lock:
	lock = locks.get(key)
	if lock is None:
		lock = locks[key] = asyncio.Lock()
	return lock


def _expiring(tokens: OAuthTokenSet) -> bool:
	"""Check whether Discord tokens expire within a minute."""
	return tokens.expires_at - _REFRESH_MARGIN <= datetime.now(UTC)
