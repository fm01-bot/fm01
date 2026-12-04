"""Store for personal reminders."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import asyncpg
from api import MAX_USER_REMINDERS, ErrorCode, Reminder, ReminderCreate

from app.db import snowflake
from app.errors import ApiError

__all__ = ("ReminderStore",)


def _reminder(row: Mapping[str, Any]) -> Reminder:
	return Reminder(
		id=int(row["id"]),
		user_id=int(row["user_id"]),
		guild_id=snowflake(row["guild_id"]),
		channel_id=int(row["channel_id"]),
		message_url=row["message_url"],
		content=row["content"],
		remind_at=row["remind_at"],
		created_at=row["created_at"],
	)


class ReminderStore:
	"""Reads and writes personal reminders."""

	def __init__(self, db: asyncpg.Pool) -> None:
		self._db = db

	async def create(self, body: ReminderCreate) -> Reminder:
		async with self._db.acquire() as conn, conn.transaction():
			await conn.execute(
				"SELECT pg_advisory_xact_lock(hashtextextended('reminders:' || $1::numeric::text, 0))", body.user_id
			)
			count = await conn.fetchval("SELECT COUNT(*) FROM reminders WHERE user_id = $1", body.user_id)
			if count >= MAX_USER_REMINDERS:
				raise ApiError(ErrorCode.INVALID_REQUEST, f"at most {MAX_USER_REMINDERS} active reminders per user")
			row = await conn.fetchrow(
				"INSERT INTO reminders (user_id, guild_id, channel_id, message_url, content, remind_at) "
				"VALUES ($1, $2, $3, $4, $5, $6) "
				"RETURNING id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at",
				body.user_id,
				body.guild_id,
				body.channel_id,
				body.message_url,
				body.content,
				body.remind_at,
			)
			assert row is not None
			return _reminder(row)

	async def pending(self) -> list[Reminder]:
		rows = await self._db.fetch(
			"SELECT id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at "
			"FROM reminders ORDER BY remind_at, id"
		)
		return [_reminder(r) for r in rows]

	async def get(self, reminder_id: int) -> Reminder | None:
		row = await self._db.fetchrow(
			"SELECT id, user_id, guild_id, channel_id, message_url, content, remind_at, created_at "
			"FROM reminders WHERE id = $1",
			reminder_id,
		)
		return _reminder(row) if row else None

	async def delete(self, reminder_id: int) -> bool:
		res = await self._db.execute("DELETE FROM reminders WHERE id = $1", reminder_id)
		return res.endswith("1")
