"""Shared guild resource lookups and validation helpers for the Dashboard API."""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable
from datetime import timedelta
from typing import Any

import redis.asyncio as aioredis
from api import ErrorCode, GuildChannel, GuildEmoji, GuildRole, GuildSetupStatus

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
)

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
	"""Normalize a Discord REST integer or StateSync string channel type."""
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
