"""``bot.api.giveaways``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from pydantic import RootModel

from api import (
	GiveawayCreate,
	GiveawayEntrants,
	GiveawayEntry,
	GiveawayEntryChange,
	GiveawayEntryCount,
	GiveawayMessage,
	GiveawayRecord,
	GiveawayStatus,
	GiveawayWinners,
	MessageCount,
)
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class MessageCounts(RootModel[list[MessageCount]]):
	"""A batch of giveaway message counts, as one request body."""


class GiveawaysApi:
	"""Giveaway operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def active(self) -> list[GiveawayRecord]:
		"""List every active giveaway, in every guild.

		Returns:
			The giveaways.
		"""
		return await self._client.request("GET", "/giveaways/active", list[GiveawayRecord])

	async def get(self, giveaway_id: int) -> GiveawayRecord | None:
		"""Get a giveaway.

		Args:
			giveaway_id: The giveaway.

		Returns:
			The giveaway, or ``None`` if there is none.
		"""
		return await or_none(self._client.request("GET", f"/giveaways/{giveaway_id}", GiveawayRecord))

	async def find(
		self, channel_id: int, status: GiveawayStatus, message_id: int | None = None
	) -> GiveawayRecord | None:
		"""Find a channel's giveaway with a status: the one with the message, else the newest.

		Args:
			channel_id: The channel.
			status: The status it must have.
			message_id: Its message. ``None`` for the newest.

		Returns:
			The giveaway, or ``None`` if none matches.
		"""
		params: dict[str, Any] = {"status": status}
		if message_id is not None:
			params["message_id"] = message_id
		return await or_none(self._client.request("GET", f"/channels/{channel_id}/giveaway", GiveawayRecord, **params))

	async def create(self, guild_id: int, giveaway: GiveawayCreate) -> GiveawayRecord:
		"""Start a giveaway.

		Args:
			guild_id: The guild.
			giveaway: The giveaway.

		Returns:
			The stored giveaway.

		Raises:
			ApiError: ``giveaway_limit`` if the guild runs the most active giveaways it may.
		"""
		return await self._client.request("POST", f"/guilds/{guild_id}/giveaways", GiveawayRecord, body=giveaway)

	async def set_message(self, giveaway_id: int, message_id: int) -> GiveawayRecord | None:
		"""Record the message the bot posted for a giveaway.

		Args:
			giveaway_id: The giveaway.
			message_id: The message.

		Returns:
			The stored giveaway, or ``None`` if it no longer exists.
		"""
		body = GiveawayMessage(message_id=message_id)
		return await or_none(
			self._client.request("PUT", f"/giveaways/{giveaway_id}/message", GiveawayRecord, body=body)
		)

	async def delete(self, giveaway_id: int) -> None:
		"""Delete a giveaway with its entries.

		Args:
			giveaway_id: The giveaway.
		"""
		await self._client.send("DELETE", f"/giveaways/{giveaway_id}")

	async def end(self, giveaway_id: int) -> GiveawayRecord | None:
		"""End an active giveaway.

		Args:
			giveaway_id: The giveaway.

		Returns:
			The ended giveaway, or ``None`` if it wasn't active.
		"""
		return await or_none(self._client.request("POST", f"/giveaways/{giveaway_id}/end", GiveawayRecord))

	async def cancel(self, giveaway_id: int) -> GiveawayRecord | None:
		"""Cancel an active giveaway.

		Args:
			giveaway_id: The giveaway.

		Returns:
			The cancelled giveaway, or ``None`` if it wasn't active.
		"""
		return await or_none(self._client.request("POST", f"/giveaways/{giveaway_id}/cancel", GiveawayRecord))

	async def entry(self, giveaway_id: int, user_id: int) -> GiveawayEntry:
		"""Get a member's entry in a giveaway.

		Args:
			giveaway_id: The giveaway.
			user_id: The member.

		Returns:
			Whether they entered, and their stored message count.
		"""
		return await self._client.request("GET", f"/giveaways/{giveaway_id}/entries/{user_id}", GiveawayEntry)

	async def enter(self, giveaway_id: int, user_id: int) -> bool:
		"""Enter a member into a giveaway.

		Args:
			giveaway_id: The giveaway.
			user_id: The member.

		Returns:
			Whether they were newly entered.
		"""
		path = f"/giveaways/{giveaway_id}/entries/{user_id}"
		return (await self._client.request("PUT", path, GiveawayEntryChange)).changed

	async def leave(self, giveaway_id: int, user_id: int) -> bool:
		"""Remove a member's entry from a giveaway.

		Args:
			giveaway_id: The giveaway.
			user_id: The member.

		Returns:
			Whether they had entered.
		"""
		path = f"/giveaways/{giveaway_id}/entries/{user_id}"
		return (await self._client.request("DELETE", path, GiveawayEntryChange)).changed

	async def entry_count(self, giveaway_id: int) -> int:
		"""Count a giveaway's entries.

		Args:
			giveaway_id: The giveaway.

		Returns:
			How many members entered.
		"""
		return (await self._client.request("GET", f"/giveaways/{giveaway_id}/entries/count", GiveawayEntryCount)).count

	async def entrants(self, giveaway_id: int) -> list[int]:
		"""List the members who entered a giveaway and haven't won it.

		Args:
			giveaway_id: The giveaway.

		Returns:
			The members.
		"""
		return (await self._client.request("GET", f"/giveaways/{giveaway_id}/entries", GiveawayEntrants)).user_ids

	async def mark_winners(self, giveaway_id: int, user_ids: Sequence[int]) -> None:
		"""Record that members won a giveaway.

		Args:
			giveaway_id: The giveaway.
			user_ids: The winners, at most 100.
		"""
		body = GiveawayWinners(user_ids=list(user_ids))
		await self._client.send("POST", f"/giveaways/{giveaway_id}/winners", body=body)

	async def add_message_counts(self, counts: Sequence[tuple[int, int, int]]) -> None:
		"""Add messages members sent to their counts.

		Args:
			counts: ``(giveaway_id, user_id, count)`` per giveaway and member.
		"""
		body = MessageCounts([MessageCount(giveaway_id=g, user_id=u, count=c) for g, u, c in counts])
		await self._client.send("POST", "/giveaways/message-counts", body=body)

	async def message_counts(self, giveaway_id: int) -> dict[int, int]:
		"""Get the message counts of a giveaway's members.

		Args:
			giveaway_id: The giveaway.

		Returns:
			Messages sent since it started, by user ID.
		"""
		counts = await self._client.request("GET", f"/giveaways/{giveaway_id}/message-counts", list[MessageCount])
		return {count.user_id: count.count for count in counts}

	async def purge(self) -> None:
		"""Delete the entries and message counts of giveaways that finished more than 30 days ago."""
		await self._client.send("POST", "/giveaways/purge")
