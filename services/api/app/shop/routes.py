"""Shop routes for the Internal API and the Dashboard API."""

from __future__ import annotations

from typing import Annotated

from api import ErrorCode, ShopItem, ShopItemCreate, Snowflake
from fastapi import APIRouter, Query, Response

from app.auth import CurrentSession, ManagedGuildId, RoleManagedGuildId, State
from app.dashboard.roles import check_roles
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(prefix="/guilds/{guild_id}/shop", tags=["shop"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/shop", tags=["shop"])


@internal.get("")
async def internal_shop(guild_id: Snowflake, state: State) -> list[ShopItem]:
	"""List a guild's shop, oldest item first.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The items.
	"""
	return await state.shop.items(guild_id)


@internal.post("", status_code=201)
async def internal_add_shop_item(guild_id: Snowflake, body: ShopItem, state: State) -> ShopItem:
	"""Add an item to a guild's shop.

	\f
	Args:
		guild_id: The guild.
		body: The item.
		state: The app state.

	Returns:
		The stored item.
	"""
	return await state.shop.add(guild_id, body)


@internal.get("/item")
async def internal_shop_item(guild_id: Snowflake, name: Annotated[str, Query()], state: State) -> ShopItem:
	"""Get an item by its name, ignoring case.

	\f
	Args:
		guild_id: The guild.
		name: The item's name.
		state: The app state.

	Returns:
		The item.

	Raises:
		ApiError: ``not_found`` if the shop has no item with that name.
	"""
	item = await state.shop.get(guild_id, name)
	if item is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such item")
	return item


@internal.delete("/item", status_code=204)
async def internal_remove_shop_item(guild_id: Snowflake, name: Annotated[str, Query()], state: State) -> Response:
	"""Remove an item from a guild's shop, by its name ignoring case.

	\f
	Args:
		guild_id: The guild.
		name: The item's name.
		state: The app state.

	Returns:
		An empty response.

	Raises:
		ApiError: ``not_found`` if the shop has no item with that name.
	"""
	if not await state.shop.remove(guild_id, name):
		raise ApiError(ErrorCode.NOT_FOUND, "no such item")
	return Response(status_code=204)


@dashboard.get("/items")
async def shop_items(guild_id: ManagedGuildId, state: State) -> list[ShopItem]:
	"""List a guild's shop, oldest item first.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The items.
	"""
	return await state.shop.items(guild_id)


@dashboard.post("/items", status_code=201)
async def add_shop_item(
	guild_id: RoleManagedGuildId, body: ShopItemCreate, state: State, session: CurrentSession
) -> ShopItem:
	"""Add an item to a guild's shop.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		body: The item.
		state: The app state.
		session: The caller's session.

	Returns:
		The stored item.

	Raises:
		ApiError: ``invalid_role`` if the role cannot be handed out by the bot for the caller; ``shop_item_taken``
			if an item has that name; ``shop_limit`` if the shop is full.
	"""
	await check_roles(state.discord, guild_id, session.user.id, [body.role_id])
	item = ShopItem(
		name=body.name,
		description=body.description,
		price=body.price,
		role_id=body.role_id,
		creator_id=session.user.id,
	)
	return await state.shop.add(guild_id, item)


@dashboard.delete("/items/{name}", status_code=204)
async def remove_shop_item(guild_id: RoleManagedGuildId, name: str, state: State) -> Response:
	"""Remove an item from a guild's shop, by its name ignoring case.

	\f
	Args:
		guild_id: The guild. The caller must manage it and be able to manage roles.
		name: The item's name.
		state: The app state.

	Returns:
		An empty response.

	Raises:
		ApiError: ``not_found`` if the shop has no item with that name.
	"""
	if not await state.shop.remove(guild_id, name):
		raise ApiError(ErrorCode.NOT_FOUND, "no such item")
	return Response(status_code=204)
