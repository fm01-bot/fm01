"""The reaction roles store: a guild's panels and the bot's panel messages."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import asyncpg
from api import (
	MAX_PANELS,
	REACTION_ROLES_SETTING,
	ErrorCode,
	GuildReactionRoles,
	PanelMessage,
	ReactionRolePanel,
)
from pydantic import TypeAdapter

from app.db import snowflake
from app.errors import ApiError
from app.events import Announcer

__all__ = ("ReactionRoleStore",)

_COLUMNS = "name, kind, channel_id, exclusive, enabled, title, description, options, message_channel_id, message_id"
_panel_adapter: TypeAdapter[ReactionRolePanel] = TypeAdapter(ReactionRolePanel)


_SNOWFLAKES = ("channel_id", "message_channel_id", "message_id")


def _panel(row: Mapping[str, Any]) -> ReactionRolePanel:
	fields = {key: value for key, value in row.items() if key != "guild_id"}
	return _panel_adapter.validate_python(fields | {key: snowflake(fields[key]) for key in _SNOWFLAKES})


def _values(panel: ReactionRolePanel) -> tuple[Any, ...]:
	"""The columns a write sets, in `_COLUMNS` order up to ``options``. The message columns are the bot's."""
	options = [option.model_dump(mode="json") for option in panel.options]
	return (
		panel.name,
		panel.kind,
		panel.channel_id,
		panel.exclusive,
		panel.enabled,
		panel.title,
		panel.description,
		options,
	)


def _not_found(name: str) -> ApiError:
	return ApiError(ErrorCode.NOT_FOUND, f"no panel named {name!r}")


def _name_taken() -> ApiError:
	return ApiError(ErrorCode.REACTION_ROLE_NAME_TAKEN, "another panel in this guild has that name")


class ReactionRoleStore:
	"""Reads and writes reaction role panels. Announces every write.

	Args:
		db: The database pool.
		announcer: Tells bot instances about changes.
	"""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def panels(self, guild_id: int) -> list[ReactionRolePanel]:
		"""List a guild's panels, by name."""
		rows = await self._db.fetch(
			f"SELECT {_COLUMNS} FROM reaction_role_panels WHERE guild_id = $1 ORDER BY name", guild_id
		)
		return [_panel(row) for row in rows]

	async def all(self) -> list[GuildReactionRoles]:
		"""List the panels of every guild that has any, by name."""
		rows = await self._db.fetch(f"SELECT guild_id, {_COLUMNS} FROM reaction_role_panels ORDER BY guild_id, name")
		guilds: dict[int, list[ReactionRolePanel]] = {}
		for row in rows:
			guilds.setdefault(int(row["guild_id"]), []).append(_panel(row))
		return [GuildReactionRoles(guild_id=guild_id, panels=panels) for guild_id, panels in guilds.items()]

	async def create(self, guild_id: int, panel: ReactionRolePanel, origin: str | None) -> ReactionRolePanel:
		"""Add a panel to a guild. Its message fields are ignored: the bot posts the message.

		Args:
			guild_id: The guild.
			panel: The panel.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored panel.

		Raises:
			ApiError: ``reaction_role_limit`` if the guild has `MAX_PANELS` panels, ``reaction_role_name_taken`` if
				another panel has its name.
		"""
		async with self._db.acquire() as conn, conn.transaction():
			# Serializes creates per guild, so two at once can't both pass the limit.
			await conn.execute(
				"SELECT pg_advisory_xact_lock(hashtextextended('reaction_roles:' || $1::numeric::text, 0))", guild_id
			)
			count = await conn.fetchval("SELECT count(*) FROM reaction_role_panels WHERE guild_id = $1", guild_id)
			if count >= MAX_PANELS:
				raise ApiError(ErrorCode.REACTION_ROLE_LIMIT, f"a guild can have at most {MAX_PANELS} panels")
			try:
				row = await conn.fetchrow(
					"INSERT INTO reaction_role_panels "
					"(guild_id, name, kind, channel_id, exclusive, enabled, title, description, options) "
					f"VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) RETURNING {_COLUMNS}",
					guild_id,
					*_values(panel),
				)
			except asyncpg.UniqueViolationError as exc:
				raise _name_taken() from exc
		await self._announcer.setting_changed(REACTION_ROLES_SETTING, guild_id, origin)
		return _panel(row)

	async def replace(
		self, guild_id: int, name: str, panel: ReactionRolePanel, origin: str | None
	) -> ReactionRolePanel:
		"""Replace a panel's configuration, possibly renaming it. Its message stays; the bot re-renders it.

		Args:
			guild_id: The guild.
			name: The panel's current name.
			panel: The new configuration. Its kind must be the panel's kind.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored panel.

		Raises:
			ApiError: ``not_found`` if the guild has no such panel, ``invalid_request`` if the kind differs,
				``reaction_role_name_taken`` if the new name is another panel's.
		"""
		async with self._db.acquire() as conn, conn.transaction():
			kind = await conn.fetchval(
				"SELECT kind FROM reaction_role_panels WHERE guild_id = $1 AND name = $2 FOR UPDATE", guild_id, name
			)
			if kind is None:
				raise _not_found(name)
			if kind != panel.kind:
				raise ApiError(ErrorCode.INVALID_REQUEST, "a panel's kind can't change; delete it and create another")
			try:
				row = await conn.fetchrow(
					"UPDATE reaction_role_panels SET name = $3, kind = $4, channel_id = $5, exclusive = $6, "
					"enabled = $7, title = $8, description = $9, options = $10 "
					f"WHERE guild_id = $1 AND name = $2 RETURNING {_COLUMNS}",
					guild_id,
					name,
					*_values(panel),
				)
			except asyncpg.UniqueViolationError as exc:
				raise _name_taken() from exc
		await self._announcer.setting_changed(REACTION_ROLES_SETTING, guild_id, origin)
		return _panel(row)

	async def delete(self, guild_id: int, name: str, origin: str | None) -> None:
		"""Remove a panel. The bot deletes its message.

		Raises:
			ApiError: ``not_found`` if the guild has no such panel.
		"""
		deleted = await self._db.fetchval(
			"DELETE FROM reaction_role_panels WHERE guild_id = $1 AND name = $2 RETURNING id", guild_id, name
		)
		if deleted is None:
			raise _not_found(name)
		await self._announcer.setting_changed(REACTION_ROLES_SETTING, guild_id, origin)

	async def set_message(
		self, guild_id: int, name: str, message: PanelMessage, origin: str | None
	) -> ReactionRolePanel:
		"""Record the panel message the bot posted, or that it removed it.

		Raises:
			ApiError: ``not_found`` if the guild has no such panel.
		"""
		row = await self._db.fetchrow(
			"UPDATE reaction_role_panels SET message_channel_id = $3, message_id = $4 "
			f"WHERE guild_id = $1 AND name = $2 RETURNING {_COLUMNS}",
			guild_id,
			name,
			message.message_channel_id,
			message.message_id,
		)
		if row is None:
			raise _not_found(name)
		await self._announcer.setting_changed(REACTION_ROLES_SETTING, guild_id, origin)
		return _panel(row)
