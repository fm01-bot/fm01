"""The autorole store: one row per role a guild grants members who join."""

from __future__ import annotations

import asyncpg
from api import AUTOROLE_SETTING, AutoRoles

from app.events import Announcer

__all__ = ("AutoRoleStore",)


async def _lock(conn: asyncpg.Connection, guild_id: int) -> None:
	"""Serializes a guild's writes for the transaction, so two replacements at once can't mix their rows."""
	await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('autoroles:' || $1::numeric::text, 0))", guild_id)


async def _roles(db: asyncpg.Pool | asyncpg.Connection, guild_id: int) -> AutoRoles:
	rows = await db.fetch("SELECT kind, role_id FROM autoroles WHERE guild_id = $1 ORDER BY id", guild_id)
	role_ids = [int(row["role_id"]) for row in rows if row["kind"] == "member"]
	bot_role_ids = [int(row["role_id"]) for row in rows if row["kind"] == "bot"]
	return AutoRoles(role_ids=role_ids, bot_role_ids=bot_role_ids)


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

	async def set(self, guild_id: int, value: AutoRoles, origin: str | None) -> AutoRoles:
		"""Replace a guild's autoroles. Empty lists remove them.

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
			rows = [(guild_id, "member", r) for r in value.role_ids] + [
				(guild_id, "bot", r) for r in value.bot_role_ids
			]
			if rows:
				await conn.executemany("INSERT INTO autoroles (guild_id, kind, role_id) VALUES ($1, $2, $3)", rows)
		await self._announcer.setting_changed(AUTOROLE_SETTING, guild_id, origin)
		return value
