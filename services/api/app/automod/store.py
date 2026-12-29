"""The AutoMod configuration store."""

from __future__ import annotations

import copy
from typing import Any

import asyncpg
from api import (
	AUTOMOD_SETTING,
	AutoModActionsPatch,
	AutoModBypassesPatch,
	AutoModConfig,
	AutoModFeature,
	normalize_automod_action,
)
from pydantic import BaseModel

from app.events import Announcer

__all__ = ("AutoModStore", "normalize_settings")

_SUPPORTED_FEATURES: tuple[AutoModFeature, ...] = ("phrase", "link", "invite", "spam", "mention", "lines")
_DEFAULT_RULES: dict[AutoModFeature, dict[str, Any]] = {
	"phrase": {"enabled": False, "phrases": []},
	"link": {"enabled": False, "allowlist": []},
	"invite": {"enabled": False, "allowlist": []},
	"spam": {"enabled": False, "max_messages": 5, "window_seconds": 6.0},
	"mention": {"enabled": False, "limit": 5},
	"lines": {"enabled": False, "limit": 15},
}
_BYPASS_KEYS = ("channels", "categories", "users", "roles")


def _ensure_dict(parent: dict[str, Any], key: str) -> dict[str, Any]:
	value = parent.get(key)
	if not isinstance(value, dict):
		value = {}
		parent[key] = value
	return value


def normalize_settings(raw: dict[str, Any] | None) -> dict[str, Any]:
	"""Return a deep-copied AutoMod settings dict with all default rules, bypasses, and actions populated."""
	settings: dict[str, Any] = copy.deepcopy(raw) if isinstance(raw, dict) else {}

	rules = _ensure_dict(settings, "rules")
	for feature, defaults in _DEFAULT_RULES.items():
		current_rule = _ensure_dict(rules, feature)
		for key, value in defaults.items():
			current_rule.setdefault(key, copy.deepcopy(value))

	bypasses = _ensure_dict(settings, "bypasses")
	global_bypasses = _ensure_dict(bypasses, "global")
	for key in _BYPASS_KEYS:
		global_bypasses.setdefault(key, [])

	feature_bypasses = _ensure_dict(bypasses, "features")
	for feature in _SUPPORTED_FEATURES:
		entry = _ensure_dict(feature_bypasses, feature)
		for key in _BYPASS_KEYS:
			entry.setdefault(key, [])

	actions = _ensure_dict(settings, "actions")
	default_raw = actions.get("default")
	default_raw_dict = default_raw if isinstance(default_raw, dict) else {}
	default_raw_case = default_raw_dict.get("case")
	default_raw_mute_duration = default_raw_dict.get("mute_duration")
	actions["default"] = normalize_automod_action(default_raw, is_default=True)

	raw_features = _ensure_dict(actions, "features")
	normalized_features: dict[str, dict[str, Any]] = {}
	for feature in _SUPPORTED_FEATURES:
		if feature not in raw_features:
			continue
		entry = normalize_automod_action(
			raw_features[feature],
			is_default=False,
			fallback_mute_duration=default_raw_mute_duration,
			default_raw_case=default_raw_case,
		)
		if entry:
			normalized_features[feature] = entry
	actions["features"] = normalized_features

	return settings


async def _lock(conn: asyncpg.Connection, guild_id: int) -> None:
	await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('automod:' || $1::text, 0))", str(guild_id))


class AutoModStore:
	"""Reads and writes guilds' AutoMod configurations. Announces every write.

	Args:
		db: The database pool.
		announcer: Tells bot instances about changes.
	"""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def _get(self, db: asyncpg.Pool | asyncpg.Connection, guild_id: int) -> AutoModConfig:
		row = await db.fetchrow("SELECT is_on, settings FROM automod_config WHERE guild_id = $1", guild_id)
		if row is None:
			return AutoModConfig()
		settings = row["settings"]
		return AutoModConfig(enabled=row["is_on"], settings=settings if isinstance(settings, dict) else {})

	async def _upsert(self, db: asyncpg.Pool | asyncpg.Connection, guild_id: int, config: AutoModConfig) -> None:
		await db.execute(
			"INSERT INTO automod_config (guild_id, is_on, settings) VALUES ($1, $2, $3) "
			"ON CONFLICT (guild_id) DO UPDATE SET is_on = EXCLUDED.is_on, settings = EXCLUDED.settings",
			guild_id,
			config.enabled,
			config.settings,
		)

	async def get(self, guild_id: int) -> AutoModConfig:
		"""Get a guild's AutoMod configuration.

		Args:
			guild_id: The guild.

		Returns:
			The configuration. Off with no settings if the guild never configured AutoMod.
		"""
		return await self._get(self._db, guild_id)

	async def get_normalized(self, guild_id: int) -> AutoModConfig:
		"""Get a guild's AutoMod configuration with the full normalized settings tree."""
		config = await self._get(self._db, guild_id)
		return AutoModConfig(enabled=config.enabled, settings=normalize_settings(config.settings))

	async def set(self, guild_id: int, config: AutoModConfig, origin: str | None) -> AutoModConfig:
		"""Replace a guild's AutoMod configuration.

		Args:
			guild_id: The guild.
			config: The configuration.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored configuration.
		"""
		await self._upsert(self._db, guild_id, config)
		await self._announcer.setting_changed(AUTOMOD_SETTING, guild_id, origin)
		return config

	async def patch_enabled(self, guild_id: int, enabled: bool, origin: str | None) -> AutoModConfig:
		"""Atomically toggle AutoMod for a guild while preserving normalized settings."""
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			current = await self._get(conn, guild_id)
			updated = AutoModConfig(enabled=enabled, settings=normalize_settings(current.settings))
			await self._upsert(conn, guild_id, updated)
		await self._announcer.setting_changed(AUTOMOD_SETTING, guild_id, origin)
		return updated

	async def patch_feature(
		self, guild_id: int, feature: AutoModFeature, changes: BaseModel, origin: str | None
	) -> AutoModConfig:
		"""Atomically merge non-None fields from ``changes`` into ``settings['rules'][feature]``."""
		updates = {key: value for key, value in changes.model_dump(exclude_unset=True).items() if value is not None}
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			current = await self._get(conn, guild_id)
			settings = normalize_settings(current.settings)
			settings["rules"][feature].update(updates)
			updated = AutoModConfig(enabled=current.enabled, settings=settings)
			await self._upsert(conn, guild_id, updated)
		await self._announcer.setting_changed(AUTOMOD_SETTING, guild_id, origin)
		return updated

	async def patch_bypasses(self, guild_id: int, changes: AutoModBypassesPatch, origin: str | None) -> AutoModConfig:
		"""Atomically update global or per-feature bypass lists with integer Snowflake IDs."""
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			current = await self._get(conn, guild_id)
			settings = normalize_settings(current.settings)
			target = (
				settings["bypasses"]["global"]
				if changes.scope == "global"
				else settings["bypasses"]["features"][changes.scope]
			)
			for key in _BYPASS_KEYS:
				value = getattr(changes, key)
				if value is not None:
					target[key] = list(dict.fromkeys(int(item) for item in value))
			updated = AutoModConfig(enabled=current.enabled, settings=settings)
			await self._upsert(conn, guild_id, updated)
		await self._announcer.setting_changed(AUTOMOD_SETTING, guild_id, origin)
		return updated

	async def patch_actions(self, guild_id: int, changes: AutoModActionsPatch, origin: str | None) -> AutoModConfig:
		"""Atomically update default or per-feature violation actions, allowing explicit ``case: None``."""
		updates: dict[str, Any] = {}
		if "delete" in changes.model_fields_set and changes.delete is not None:
			updates["delete"] = changes.delete
		if "case" in changes.model_fields_set:
			updates["case"] = changes.case.model_dump() if changes.case is not None else None
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			current = await self._get(conn, guild_id)
			settings = normalize_settings(current.settings)
			if changes.scope == "default":
				settings["actions"]["default"].update(updates)
			elif updates:
				settings["actions"]["features"].setdefault(changes.scope, {}).update(updates)
			updated = AutoModConfig(enabled=current.enabled, settings=settings)
			await self._upsert(conn, guild_id, updated)
		await self._announcer.setting_changed(AUTOMOD_SETTING, guild_id, origin)
		return updated
