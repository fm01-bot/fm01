"""Shared guild resource lookups and validation helpers for the Dashboard API."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Collection, Iterable
from datetime import timedelta
from typing import Any

import redis.asyncio as aioredis
from api import DashboardUser, ErrorCode, GuildChannel, GuildEmoji, GuildRole, GuildSetupStatus

from app.dashboard.discord import DiscordClient
from app.dashboard.setup import decode_state_sync, evaluate_guild_setup
from app.defense.store import DefenseStore
from app.errors import ApiError

__all__ = (
	"guild_setup_status",
	"list_guild_channels",
	"list_guild_emojis",
	"list_guild_roles",
	"require_guild_channel",
	"require_guild_roles",
	"resolve_users",
)

logger = logging.getLogger(__name__)
_USER_CACHE_TTL = timedelta(hours=1)
_USER_MISS_TTL = timedelta(minutes=5)
_USER_FETCH_CONCURRENCY = 8

_DISCORD_CHANNEL_TYPES: dict[int, str] = {
	0: "text",
	2: "voice",
	4: "category",
	5: "news",
	13: "stage_voice",
	15: "forum",
	16: "media",
}


def _channel_type(raw_type: Any) -> str:
	if isinstance(raw_type, int) and not isinstance(raw_type, bool):
		return _DISCORD_CHANNEL_TYPES.get(raw_type, str(raw_type))
	return str(raw_type)


async def require_guild_channel(
	discord: DiscordClient,
	guild_id: int,
	channel_id: int,
	*,
	allowed_types: Collection[int] | None = None,
) -> dict[str, Any]:
	"""Verify a channel belongs to ``guild_id`` and optionally matches one of ``allowed_types``."""
	channel = await discord.guild_channel(guild_id, channel_id)
	if channel is None:
		raise ApiError(ErrorCode.INVALID_CHANNEL, "the channel is not in this guild")
	if allowed_types is not None and channel.get("type") not in allowed_types:
		raise ApiError(ErrorCode.INVALID_CHANNEL, "the channel is not of an allowed type")
	return channel


async def require_guild_roles(discord: DiscordClient, guild_id: int, role_ids: Iterable[int]) -> None:
	"""Verify every role in ``role_ids`` exists in ``guild_id``."""
	ids = list(role_ids)
	if not ids:
		return
	guild = await discord.guild(guild_id)
	if guild is None:
		raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
	valid_role_ids = {int(role["id"]) for role in guild.get("roles", [])}
	for role_id in ids:
		if role_id not in valid_role_ids:
			raise ApiError(ErrorCode.INVALID_ROLE, f"role {role_id} does not exist in guild {guild_id}")


async def list_guild_channels(
	redis: aioredis.Redis,
	discord: DiscordClient,
	guild_id: int,
) -> list[GuildChannel]:
	"""List a guild's channels from Redis StateSync, falling back to Discord REST."""
	raw = await redis.get(f"fm01:guild:{guild_id}:channels")
	if raw is not None:
		channels = json.loads(raw)
	else:
		channels = await discord.guild_channels(guild_id)
		if channels is None:
			raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
	return [
		GuildChannel(
			id=channel["id"],
			name=channel["name"],
			type=_channel_type(channel.get("type", 0)),
			position=int(channel.get("position") or 0),
			parent_id=channel.get("parent_id"),
		)
		for channel in channels
	]


async def list_guild_roles(
	redis: aioredis.Redis,
	discord: DiscordClient,
	guild_id: int,
) -> list[GuildRole]:
	"""List a guild's roles from Redis StateSync, falling back to Discord REST."""
	raw = await redis.get(f"fm01:guild:{guild_id}:roles")
	if raw is not None:
		roles = json.loads(raw)
	else:
		guild = await discord.guild(guild_id)
		if guild is None:
			raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
		roles = guild.get("roles", [])
	return [
		GuildRole(
			id=role["id"],
			name=role["name"],
			color=int(role.get("color") or 0),
			position=int(role.get("position") or 0),
			permissions=str(int(role.get("permissions") or 0)),
			managed=bool(role.get("managed", False)),
			mentionable=bool(role.get("mentionable", False)),
		)
		for role in roles
	]


async def list_guild_emojis(
	redis: aioredis.Redis,
	discord: DiscordClient,
	guild_id: int,
	ttl: timedelta,
) -> list[GuildEmoji]:
	"""List a guild's custom emojis, cached in Redis for ``ttl``."""
	key = f"dashboard:emojis:{guild_id}"
	cached = await redis.get(key)
	if cached is not None:
		return [GuildEmoji.model_validate(item) for item in json.loads(cached)]
	raw_emojis = await discord.guild_emojis(guild_id)
	if raw_emojis is None:
		raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
	emojis = [
		GuildEmoji(
			id=emoji["id"],
			name=emoji["name"],
			animated=bool(emoji.get("animated", False)),
			available=bool(emoji.get("available", True)),
		)
		for emoji in raw_emojis
	]
	await redis.set(key, json.dumps([emoji.model_dump(mode="json") for emoji in emojis]), ex=ttl)
	return emojis


async def guild_setup_status(
	redis: aioredis.Redis,
	discord: DiscordClient,
	defense: DefenseStore,
	guild_id: int,
) -> GuildSetupStatus:
	"""Evaluate a guild's six security and verification criteria from Redis StateSync or Discord REST."""
	guild_raw, roles_raw = await redis.mget(f"fm01:guild:{guild_id}", f"fm01:guild:{guild_id}:roles")
	mfa_level, roles = decode_state_sync(guild_raw, roles_raw)

	if mfa_level is None or roles is None:
		discord_guild = await discord.guild(guild_id)
		if discord_guild is None:
			raise ApiError(ErrorCode.NOT_FOUND, "the bot is not in this guild")
		if mfa_level is None:
			discord_mfa = discord_guild.get("mfa_level")
			mfa_level = int(discord_mfa) if discord_mfa is not None else None
		if roles is None:
			roles = discord_guild.get("roles", [])

	cfg = await defense.get(guild_id)
	verification_ready = (
		cfg.verification.enabled and cfg.verification.channel_id is not None and cfg.verification.role_id is not None
	)
	return evaluate_guild_setup(guild_id, mfa_level, roles, verification_ready)


async def resolve_users(
	redis: aioredis.Redis,
	discord: DiscordClient,
	user_ids: Iterable[int],
) -> list[DashboardUser]:
	"""Resolve Discord user IDs to usernames and avatars, caching profiles in Redis."""
	unique_ids = list(dict.fromkeys(user_ids))
	if not unique_ids:
		return []

	keys = [f"dashboard:user:{uid}" for uid in unique_ids]
	cached = await redis.mget(keys)
	resolved: dict[int, DashboardUser] = {}
	missing: list[int] = []
	for uid, raw in zip(unique_ids, cached, strict=True):
		if raw is None:
			missing.append(uid)
			continue
		parsed = json.loads(raw)
		if parsed is not None:
			resolved[uid] = DashboardUser.model_validate(parsed)

	if missing:
		sem = asyncio.Semaphore(_USER_FETCH_CONCURRENCY)

		async def fetch_one(uid: int) -> tuple[int, DashboardUser | None, bool]:
			async with sem:
				try:
					data = await discord.user(uid)
				except ApiError:
					logger.warning("Discord user lookup failed for %s", uid)
					return uid, None, False
			if data is None:
				return uid, None, True
			user = DashboardUser(
				id=data["id"],
				username=data["username"],
				global_name=data.get("global_name"),
				avatar=data.get("avatar"),
			)
			return uid, user, True

		results = await asyncio.gather(*(fetch_one(uid) for uid in missing))
		pipe = redis.pipeline()
		writes = 0
		for uid, user, cacheable in results:
			if user is not None:
				resolved[uid] = user
				pipe.set(f"dashboard:user:{uid}", json.dumps(user.model_dump(mode="json")), ex=_USER_CACHE_TTL)
				writes += 1
			elif cacheable:
				pipe.set(f"dashboard:user:{uid}", "null", ex=_USER_MISS_TTL)
				writes += 1
		if writes:
			await pipe.execute()

	return [resolved[uid] for uid in unique_ids if uid in resolved]
