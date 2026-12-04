"""The AFK store."""

from __future__ import annotations

import asyncpg
from api import AfkMember, AfkToggle, AfkToggled

__all__ = ("AfkStore",)


class AfkStore:
	"""Reads and writes which members are away.

	Args:
		db: The database pool.
	"""

	def __init__(self, db: asyncpg.Pool) -> None:
		self._db = db

	async def away(self) -> list[AfkMember]:
		"""List every member who is away, in every guild.

		Returns:
			The members, with their reason and previous nickname.
		"""
		rows = await self._db.fetch("SELECT guild_id, user_id, message, previous_nick FROM afk WHERE state = true")
		return [
			AfkMember(
				guild_id=int(row["guild_id"]),
				user_id=int(row["user_id"]),
				message=row["message"],
				previous_nick=row["previous_nick"],
			)
			for row in rows
		]

	async def toggle(self, guild_id: int, user_id: int, status: AfkToggle) -> AfkToggled:
		"""Make a member away, or back if they are away.

		Args:
			guild_id: The guild.
			user_id: The member.
			status: The reason and current nickname, recorded if the member becomes away.

		Returns:
			Whether the member is now away, and the nickname to restore if they're back.
		"""
		row = await self._db.fetchrow(
			"""
			INSERT INTO afk (user_id, guild_id, message, state, previous_nick)
			VALUES ($1, $2, $3, true, $4)
			ON CONFLICT (guild_id, user_id) DO UPDATE
			SET
				state = NOT afk.state,
				message = CASE WHEN afk.state THEN afk.message ELSE EXCLUDED.message END,
				previous_nick = CASE WHEN afk.state THEN afk.previous_nick ELSE EXCLUDED.previous_nick END
			RETURNING state, previous_nick
			""",
			user_id,
			guild_id,
			status.message,
			status.previous_nick,
		)
		assert row is not None
		return AfkToggled(away=bool(row["state"]), previous_nick=row["previous_nick"])

	async def back(self, guild_id: int, user_id: int) -> None:
		"""Mark a member as back. Does nothing if they weren't away.

		Args:
			guild_id: The guild.
			user_id: The member.
		"""
		await self._db.execute("UPDATE afk SET state = false WHERE user_id = $1 AND guild_id = $2", user_id, guild_id)
