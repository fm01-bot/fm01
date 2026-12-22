"""Store for server defense settings (antialt, whitelist, verification) and role-based auto-nicknames."""

from __future__ import annotations

import builtins
from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast

import asyncpg
from api import (
	AUTONICK_SETTING,
	DEFENSE_SETTING,
	AntiAltConfig,
	AutoNickConfig,
	AutoNickRule,
	GuildServerDefense,
	ServerDefenseConfig,
	VerificationConfig,
	VerificationMode,
	WhitelistConfig,
)

from app.db import snowflake
from app.events import Announcer

__all__ = ("DefenseStore",)

_MODES: frozenset[str] = frozenset({"code", "image", "audio"})


def _defense_from_row(row: Mapping[str, Any]) -> ServerDefenseConfig:
	raw_mode = str(row["verification_mode"] or "code")
	mode: VerificationMode = cast(Literal["code", "image", "audio"], raw_mode if raw_mode in _MODES else "code")
	return ServerDefenseConfig(
		antialt=AntiAltConfig(
			enabled=bool(row["antialt_enabled"]),
			min_account_age_days=int(row["antialt_min_days"]),
		),
		whitelist=WhitelistConfig(
			enabled=bool(row["whitelist_enabled"]),
			user_ids=[int(u) for u in (row["whitelist_user_ids"] or ())],
		),
		verification=VerificationConfig(
			enabled=bool(row["verification_enabled"]),
			channel_id=snowflake(row["verification_channel_id"]),
			message_channel_id=snowflake(row["verification_message_channel_id"]),
			message_id=snowflake(row["verification_message_id"]),
			role_id=snowflake(row["verification_role_id"]),
			mode=mode,
			max_attempts=int(row["verification_max_attempts"]),
		),
	)


class DefenseStore:
	"""Reads and writes guilds' server defense and auto-nickname configurations. Announces every write."""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def get(self, guild_id: int) -> ServerDefenseConfig:
		"""Get a guild's server defense configuration (defaults if unconfigured)."""
		row = await self._db.fetchrow(
			"SELECT antialt_enabled, antialt_min_days, whitelist_enabled, whitelist_user_ids, "
			"verification_enabled, verification_channel_id, verification_message_channel_id, "
			"verification_message_id, verification_role_id, verification_mode, verification_max_attempts "
			"FROM server_defense WHERE guild_id = $1",
			guild_id,
		)
		return _defense_from_row(row) if row else ServerDefenseConfig()

	async def all(self) -> list[GuildServerDefense]:
		"""List every guild's stored server defense configuration."""
		rows = await self._db.fetch(
			"SELECT guild_id, antialt_enabled, antialt_min_days, whitelist_enabled, whitelist_user_ids, "
			"verification_enabled, verification_channel_id, verification_message_channel_id, "
			"verification_message_id, verification_role_id, verification_mode, verification_max_attempts "
			"FROM server_defense"
		)
		return [
			GuildServerDefense(guild_id=int(row["guild_id"]), **_defense_from_row(row).model_dump()) for row in rows
		]

	async def verified_guild_ids(self, guild_ids: Sequence[int]) -> builtins.set[int]:
		"""Return the subset of ``guild_ids`` with verification enabled and both channel and role configured."""
		if not guild_ids:
			return set()
		rows = await self._db.fetch(
			"SELECT guild_id FROM server_defense "
			"WHERE guild_id = ANY($1::numeric[]) "
			"AND verification_enabled = true "
			"AND verification_channel_id IS NOT NULL "
			"AND verification_role_id IS NOT NULL",
			list(guild_ids),
		)
		return {int(row["guild_id"]) for row in rows}

	async def set(self, guild_id: int, config: ServerDefenseConfig, origin: str | None) -> ServerDefenseConfig:
		"""Replace a guild's server defense configuration."""
		await self._db.execute(
			"INSERT INTO server_defense (guild_id, antialt_enabled, antialt_min_days, whitelist_enabled, "
			"whitelist_user_ids, verification_enabled, verification_channel_id, verification_message_channel_id, "
			"verification_message_id, verification_role_id, verification_mode, verification_max_attempts) "
			"VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12) "
			"ON CONFLICT (guild_id) DO UPDATE SET "
			"antialt_enabled = EXCLUDED.antialt_enabled, "
			"antialt_min_days = EXCLUDED.antialt_min_days, "
			"whitelist_enabled = EXCLUDED.whitelist_enabled, "
			"whitelist_user_ids = EXCLUDED.whitelist_user_ids, "
			"verification_enabled = EXCLUDED.verification_enabled, "
			"verification_channel_id = EXCLUDED.verification_channel_id, "
			"verification_message_channel_id = EXCLUDED.verification_message_channel_id, "
			"verification_message_id = EXCLUDED.verification_message_id, "
			"verification_role_id = EXCLUDED.verification_role_id, "
			"verification_mode = EXCLUDED.verification_mode, "
			"verification_max_attempts = EXCLUDED.verification_max_attempts",
			guild_id,
			config.antialt.enabled,
			config.antialt.min_account_age_days,
			config.whitelist.enabled,
			list(config.whitelist.user_ids),
			config.verification.enabled,
			config.verification.channel_id,
			config.verification.message_channel_id,
			config.verification.message_id,
			config.verification.role_id,
			config.verification.mode,
			config.verification.max_attempts,
		)
		await self._announcer.setting_changed(DEFENSE_SETTING, guild_id, origin)
		return config

	async def set_verification_message(
		self, guild_id: int, channel_id: int | None, message_id: int | None, origin: str | None
	) -> ServerDefenseConfig:
		"""Record the posted verification panel message location."""
		current = await self.get(guild_id)
		updated = current.model_copy(
			update={
				"verification": current.verification.model_copy(
					update={"message_channel_id": channel_id, "message_id": message_id}
				)
			}
		)
		return await self.set(guild_id, updated, origin)

	async def get_autonick(self, guild_id: int) -> AutoNickConfig:
		"""Get a guild's role-based auto-nickname rules."""
		rows = await self._db.fetch(
			"SELECT role_id, template FROM auto_nick_rules WHERE guild_id = $1 ORDER BY id", guild_id
		)
		return AutoNickConfig(rules=[AutoNickRule(role_id=int(r["role_id"]), template=r["template"]) for r in rows])

	async def set_autonick(self, guild_id: int, config: AutoNickConfig, origin: str | None) -> AutoNickConfig:
		"""Replace a guild's role-based auto-nickname rules."""
		async with self._db.acquire() as conn, conn.transaction():
			await conn.execute(
				"SELECT pg_advisory_xact_lock(hashtextextended('autonick:' || $1::numeric::text, 0))", guild_id
			)
			await conn.execute("DELETE FROM auto_nick_rules WHERE guild_id = $1", guild_id)
			if config.rules:
				await conn.executemany(
					"INSERT INTO auto_nick_rules (guild_id, role_id, template) VALUES ($1, $2, $3)",
					[(guild_id, r.role_id, r.template) for r in config.rules],
				)
		await self._announcer.setting_changed(AUTONICK_SETTING, guild_id, origin)
		return config
