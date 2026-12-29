"""``bot.api.shop``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import ShopItem
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class ShopApi:
	"""Shop operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def items(self, guild_id: int) -> list[ShopItem]:
		"""List a guild's shop.

		Args:
			guild_id: The guild.

		Returns:
			The items, oldest first.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/shop", list[ShopItem])

	async def get(self, guild_id: int, name: str) -> ShopItem | None:
		"""Get an item by its name, ignoring case.

		Args:
			guild_id: The guild.
			name: The item's name.

		Returns:
			The item, or ``None`` if the shop has none with that name.
		"""
		return await or_none(self._client.request("GET", f"/guilds/{guild_id}/shop/item", ShopItem, name=name))

	async def add(self, guild_id: int, item: ShopItem) -> None:
		"""Add an item to a guild's shop.

		Args:
			guild_id: The guild.
			item: The item.

		Raises:
			ApiError: ``shop_item_taken`` or ``shop_limit``.
		"""
		await self._client.send("POST", f"/guilds/{guild_id}/shop", body=item)

	async def remove(self, guild_id: int, name: str) -> bool:
		"""Remove an item from a guild's shop.

		Args:
			guild_id: The guild.
			name: The item's name, ignoring case.

		Returns:
			Whether there was such an item.
		"""
		removed = await or_none(self._client.send("DELETE", f"/guilds/{guild_id}/shop/item", name=name))
		return removed is not None
