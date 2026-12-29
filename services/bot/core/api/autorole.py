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
