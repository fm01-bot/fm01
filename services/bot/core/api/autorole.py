"""``bot.api.autorole``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import AutoRoles

if TYPE_CHECKING:
	from core.api.client import ApiClient


class AutoRoleApi:
	"""Autorole operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def get(self, guild_id: int) -> AutoRoles:
		"""Get the roles a guild grants members who join. Empty if it has none."""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/autorole", AutoRoles)

	async def add(self, guild_id: int, role_id: int) -> AutoRoles:
		"""Add a role to a guild's autoroles. Adding one it already has changes nothing.

		Raises:
			ApiError: ``autorole_limit`` if the guild already has `MAX_AUTOROLES` other roles.
		"""
		return await self._client.request("PUT", f"/guilds/{guild_id}/settings/autorole/{role_id}", AutoRoles)

	async def remove(self, guild_id: int, role_id: int) -> AutoRoles:
		"""Remove a role from a guild's autoroles. Removing one it doesn't have changes nothing."""
		return await self._client.request("DELETE", f"/guilds/{guild_id}/settings/autorole/{role_id}", AutoRoles)

	async def add_bot(self, guild_id: int, role_id: int) -> AutoRoles:
		"""Add a role to a guild's bot autoroles."""
		return await self._client.request("PUT", f"/guilds/{guild_id}/settings/autorole/bots/{role_id}", AutoRoles)

	async def remove_bot(self, guild_id: int, role_id: int) -> AutoRoles:
		"""Remove a role from a guild's bot autoroles."""
		return await self._client.request("DELETE", f"/guilds/{guild_id}/settings/autorole/bots/{role_id}", AutoRoles)
