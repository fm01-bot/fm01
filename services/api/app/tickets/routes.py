"""Support ticket and ticket configuration routes for the Internal API and Dashboard API."""

from __future__ import annotations

from typing import Annotated, Literal

from api import (
	ErrorCode,
	GuildTicketConfig,
	OpenTicketCount,
	Snowflake,
	Ticket,
	TicketClose,
	TicketConfig,
	TicketConfigState,
	TicketConfigUpdate,
	TicketOpen,
	TicketPanelMessage,
)
from fastapi import APIRouter, Query, Response

from app.auth import ManagedGuildId, Origin, State
from app.dashboard.resources import require_guild_channel, require_guild_roles
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["tickets"])
dashboard = APIRouter(prefix="/guilds/{guild_id}", tags=["tickets"])


@internal.get("/settings/tickets")
async def all_ticket_configs(state: State) -> list[GuildTicketConfig]:
	"""List every guild's ticket configuration.

	\f
	Args:
		state: The app state.

	Returns:
		The configurations.
	"""
	return await state.tickets.all_configs()


@internal.get("/guilds/{guild_id}/settings/tickets")
async def internal_ticket_config(guild_id: Snowflake, state: State) -> TicketConfigState | None:
	"""Get a guild's ticket configuration. `null` if the guild never configured tickets.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The configuration, or ``None``.
	"""
	return await state.tickets.config(guild_id)


@internal.patch("/guilds/{guild_id}/settings/tickets")
async def internal_update_ticket_config(
	guild_id: Snowflake, body: TicketConfigUpdate, state: State, origin: Origin = None
) -> TicketConfigState:
	"""Change a guild's ticket configuration. Fields left out keep their value; `null` clears a channel or role.

	\f
	Args:
		guild_id: The guild.
		body: The changes.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored configuration.
	"""
	return await state.tickets.update_config(guild_id, body, origin)


@internal.put("/guilds/{guild_id}/settings/tickets/panel-message")
async def internal_set_ticket_panel_message(
	guild_id: Snowflake, body: TicketPanelMessage, state: State, origin: Origin = None
) -> TicketConfigState:
	"""Record the ticket panel the bot posted. `null` fields record that it removed it.

	\f
	Args:
		guild_id: The guild.
		body: The message.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored configuration.
	"""
	return await state.tickets.set_panel_message(guild_id, body, origin)


@internal.post("/guilds/{guild_id}/tickets", status_code=201)
async def internal_open_ticket(guild_id: Snowflake, body: TicketOpen, state: State) -> Ticket:
	"""Record a ticket the bot opened a channel for.

	\f
	Args:
		guild_id: The guild.
		body: The ticket.
		state: The app state.

	Returns:
		The stored ticket.
	"""
	return await state.tickets.open(guild_id, body)


@internal.get("/guilds/{guild_id}/tickets/open-count")
async def internal_open_ticket_count(
	guild_id: Snowflake, user_id: Annotated[Snowflake, Query()], state: State
) -> OpenTicketCount:
	"""Count a member's open tickets.

	\f
	Args:
		guild_id: The guild.
		user_id: The member.
		state: The app state.

	Returns:
		The count.
	"""
	return OpenTicketCount(count=await state.tickets.open_count(guild_id, user_id))


@internal.post("/guilds/{guild_id}/tickets/{ticket_id}/archive")
async def internal_archive_ticket(guild_id: Snowflake, ticket_id: int, state: State) -> Ticket:
	"""Archive a ticket: the opener can still read it but no longer write.

	\f
	Args:
		guild_id: The guild.
		ticket_id: The ticket.
		state: The app state.

	Returns:
		The stored ticket.
	"""
	return await state.tickets.set_archived(guild_id, ticket_id, archived=True)


@internal.post("/guilds/{guild_id}/tickets/{ticket_id}/reopen")
async def internal_reopen_ticket(guild_id: Snowflake, ticket_id: int, state: State) -> Ticket:
	"""Reopen an archived ticket.

	\f
	Args:
		guild_id: The guild.
		ticket_id: The ticket.
		state: The app state.

	Returns:
		The stored ticket.
	"""
	return await state.tickets.set_archived(guild_id, ticket_id, archived=False)


@internal.post("/guilds/{guild_id}/tickets/{ticket_id}/close")
async def internal_close_ticket(guild_id: Snowflake, ticket_id: int, body: TicketClose, state: State) -> Ticket:
	"""Close a ticket.

	\f
	Args:
		guild_id: The guild.
		ticket_id: The ticket.
		body: Who closed it.
		state: The app state.

	Returns:
		The stored ticket.
	"""
	return await state.tickets.close(guild_id, ticket_id, body.closed_by)


@internal.get("/channels/{channel_id}/ticket")
async def internal_channel_ticket(channel_id: Snowflake, state: State) -> Ticket:
	"""Get the open ticket of a channel.

	\f
	Args:
		channel_id: The channel.
		state: The app state.

	Returns:
		The ticket.

	Raises:
		ApiError: ``not_found`` if the channel has no open ticket.
	"""
	ticket = await state.tickets.by_channel(channel_id)
	if ticket is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no open ticket in this channel")
	return ticket


@internal.post("/channels/{channel_id}/deleted", status_code=204)
async def internal_channel_deleted(channel_id: Snowflake, state: State) -> Response:
	"""Close the open tickets of a deleted channel.

	\f
	Args:
		channel_id: The deleted channel.
		state: The app state.

	Returns:
		An empty response.
	"""
	await state.tickets.channel_deleted(channel_id)
	return Response(status_code=204)


@dashboard.get("/settings/tickets/config")
async def ticket_config(guild_id: ManagedGuildId, state: State) -> TicketConfig:
	"""Get a guild's ticket configuration. Disabled defaults if unconfigured."""
	return (await state.tickets.config(guild_id)) or TicketConfig(enabled=False)


@dashboard.patch("/settings/tickets/config")
async def patch_ticket_config(guild_id: ManagedGuildId, body: TicketConfigUpdate, state: State) -> TicketConfig:
	"""Change a guild's ticket configuration.

	While tickets are on, the bot keeps the ticket panel in `panel_channel_id`. If it can't post there, it clears it.
	"""
	if body.category_id is not None:
		await require_guild_channel(state.discord, guild_id, body.category_id, allowed_types={4})
	if body.log_channel_id is not None:
		await require_guild_channel(state.discord, guild_id, body.log_channel_id)
	if body.panel_channel_id is not None:
		await require_guild_channel(state.discord, guild_id, body.panel_channel_id, allowed_types={0, 5})
	if body.support_role_id is not None:
		await require_guild_roles(state.discord, guild_id, [body.support_role_id])
	return await state.tickets.update_config(guild_id, body, origin=None)


@dashboard.get("/tickets")
async def list_tickets(
	guild_id: ManagedGuildId,
	state: State,
	status: Literal["open", "closed", "all"] = "all",
	offset: Annotated[int, Query(ge=0)] = 0,
	limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Ticket]:
	"""List support tickets for a guild, newest first."""
	return await state.tickets.list_for_guild(guild_id, status=status, offset=offset, limit=limit)
