"""``bot.api.tickets``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import OpenTicketCount, Ticket, TicketClose, TicketConfig, TicketConfigUpdate, TicketOpen
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class TicketsApi:
	"""Support ticket and ticket configuration operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def config(self, guild_id: int) -> TicketConfig | None:
		"""Get a guild's ticket configuration.

		Args:
			guild_id: The guild.

		Returns:
			The configuration, or ``None`` if the guild never configured tickets.
		"""
		return await self._client.request(
			"GET",
			f"/guilds/{guild_id}/settings/tickets",
			TicketConfig | None,  # ty: ignore[invalid-argument-type]
		)

	async def update_config(self, guild_id: int, changes: TicketConfigUpdate) -> TicketConfig:
		"""Change a guild's ticket configuration. Only the fields set on ``changes`` are written.

		Args:
			guild_id: The guild.
			changes: The changes. ``None`` clears a channel or role.

		Returns:
			The stored configuration.

		Raises:
			ValueError: A minimum length would exceed its maximum.
		"""
		path = f"/guilds/{guild_id}/settings/tickets"
		return TicketConfig.model_validate_json(
			await self._client.send("PATCH", path, body=changes, exclude_unset=True)
		)

	async def open(self, guild_id: int, ticket: TicketOpen) -> Ticket:
		"""Record a ticket the bot opened a channel for.

		Args:
			guild_id: The guild.
			ticket: The ticket.

		Returns:
			The stored ticket.
		"""
		return await self._client.request("POST", f"/guilds/{guild_id}/tickets", Ticket, body=ticket)

	async def in_channel(self, channel_id: int) -> Ticket | None:
		"""Get the open ticket of a channel.

		Args:
			channel_id: The channel.

		Returns:
			The ticket, or ``None`` if the channel has no open ticket.
		"""
		return await or_none(self._client.request("GET", f"/channels/{channel_id}/ticket", Ticket))

	async def open_count(self, guild_id: int, user_id: int) -> int:
		"""Count a member's open tickets.

		Args:
			guild_id: The guild.
			user_id: The member.

		Returns:
			The count.
		"""
		path = f"/guilds/{guild_id}/tickets/open-count"
		return (await self._client.request("GET", path, OpenTicketCount, user_id=user_id)).count

	async def archive(self, guild_id: int, ticket_id: int) -> None:
		"""Archive a ticket.

		Args:
			guild_id: The guild.
			ticket_id: The ticket.
		"""
		await self._client.send("POST", f"/guilds/{guild_id}/tickets/{ticket_id}/archive")

	async def reopen(self, guild_id: int, ticket_id: int) -> None:
		"""Reopen an archived ticket.

		Args:
			guild_id: The guild.
			ticket_id: The ticket.
		"""
		await self._client.send("POST", f"/guilds/{guild_id}/tickets/{ticket_id}/reopen")

	async def close(self, guild_id: int, ticket_id: int, closed_by: int) -> None:
		"""Close a ticket.

		Args:
			guild_id: The guild.
			ticket_id: The ticket.
			closed_by: Who closed it.
		"""
		body = TicketClose(closed_by=closed_by)
		await self._client.send("POST", f"/guilds/{guild_id}/tickets/{ticket_id}/close", body=body)

	async def channel_deleted(self, channel_id: int) -> None:
		"""Close the open tickets of a deleted channel.

		Args:
			channel_id: The deleted channel.
		"""
		await self._client.send("POST", f"/channels/{channel_id}/deleted")
