"""``bot.api.automod``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import AutoModConfig

if TYPE_CHECKING:
	from core.api.client import ApiClient


class AutoModApi:
	"""AutoMod configuration operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def get(self, guild_id: int) -> AutoModConfig:
		"""Get a guild's AutoMod configuration.

		Args:
			guild_id: The guild.

		Returns:
			The configuration. Off with no settings if the guild never configured AutoMod.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/automod", AutoModConfig)

	async def set(self, guild_id: int, config: AutoModConfig) -> None:
		"""Replace a guild's AutoMod configuration.

		Args:
			guild_id: The guild.
			config: The configuration.
		"""
		await self._client.send("PUT", f"/guilds/{guild_id}/settings/automod", body=config)
