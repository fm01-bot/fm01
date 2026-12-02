"""The autorole store: one row per role a guild grants members who join."""

from __future__ import annotations

import asyncpg
from api import AUTOROLE_SETTING, MAX_AUTOROLES, AutoRoles, ErrorCode

from app.errors import ApiError
from app.events import Announcer

__all__ = ("AutoRoleStore",)


async def _lock(conn: asyncpg.Connection, guild_id: int) -> None:
	"""Serializes a guild's writes for the transaction, so two adds at once can't both pass the limit."""
	await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('autoroles:' || $1::numeric::text, 0))", guild_id)


async def _roles(db: asyncpg.Pool | asyncpg.Connection, guild_id: int) -> AutoRoles:
	rows = await db.fetch("SELECT role_id FROM autoroles WHERE guild_id = $1 ORDER BY id", guild_id)
	return AutoRoles(role_ids=[int(row["role_id"]) for row in rows])


class AutoRoleStore:
	"""Reads and writes guilds' autoroles. Announces every write.

	Args:
		db: The database pool.
		announcer: Tells bot instances about changes.
	"""

	def __init__(self, db: asyncpg.Pool, announcer: Announcer) -> None:
		self._db = db
		self._announcer = announcer

	async def get(self, guild_id: int) -> AutoRoles:
		"""Get a guild's autoroles, in the order they were added. Empty if it has none."""
		return await _roles(self._db, guild_id)

	async def add(self, guild_id: int, role_id: int, origin: str | None) -> AutoRoles:
		"""Add a role to a guild's autoroles. Adding one it already has changes nothing.

		Args:
			guild_id: The guild.
			role_id: The role.
			origin: The calling bot instance.

		Returns:
			The stored autoroles.

		Raises:
			ApiError: ``autorole_limit`` if the guild already has `MAX_AUTOROLES` other roles.
		"""
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			current = await _roles(conn, guild_id)
			if role_id not in current.role_ids:
				if len(current.role_ids) >= MAX_AUTOROLES:
					raise ApiError(ErrorCode.AUTOROLE_LIMIT, f"a guild can have at most {MAX_AUTOROLES} autoroles")
				await conn.execute("INSERT INTO autoroles (guild_id, role_id) VALUES ($1, $2)", guild_id, role_id)
				current.role_ids.append(role_id)
		await self._announcer.setting_changed(AUTOROLE_SETTING, guild_id, origin)
		return current

	async def remove(self, guild_id: int, role_id: int, origin: str | None) -> AutoRoles:
		"""Remove a role from a guild's autoroles. Removing one it doesn't have changes nothing.

		Args:
			guild_id: The guild.
			role_id: The role.
			origin: The calling bot instance.

		Returns:
			The stored autoroles.
		"""
		await self._db.execute("DELETE FROM autoroles WHERE guild_id = $1 AND role_id = $2", guild_id, role_id)
		await self._announcer.setting_changed(AUTOROLE_SETTING, guild_id, origin)
		return await self.get(guild_id)

	async def set(self, guild_id: int, value: AutoRoles, origin: str | None) -> AutoRoles:
		"""Replace a guild's autoroles. An empty list removes them.

		Args:
			guild_id: The guild.
			value: The new autoroles, in order.
			origin: The calling bot instance. ``None`` for the dashboard.

		Returns:
			The stored autoroles.
		"""
		async with self._db.acquire() as conn, conn.transaction():
			await _lock(conn, guild_id)
			await conn.execute("DELETE FROM autoroles WHERE guild_id = $1", guild_id)
			# One statement per role, so the rising IDs keep the list's order.
			await conn.executemany(
				"INSERT INTO autoroles (guild_id, role_id) VALUES ($1, $2)", [(guild_id, r) for r in value.role_ids]
			)
		await self._announcer.setting_changed(AUTOROLE_SETTING, guild_id, origin)
		return value
