"""``bot.api.log``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import GuildLogConfig, LogConfig

if TYPE_CHECKING:
	from core.api.client import ApiClient


class LogApi:
	"""Log configuration operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def get(self, guild_id: int) -> LogConfig | None:
		"""Get a guild's log configuration.

		Args:
			guild_id: The guild.

		Returns:
			The configuration, or ``None`` if the guild never configured logging.
		"""
		return await self._client.request(
			"GET",
			f"/guilds/{guild_id}/settings/log",
			LogConfig | None,  # ty: ignore[invalid-argument-type]
		)

	async def all(self) -> list[GuildLogConfig]:
		"""List every guild's log configuration.

		Returns:
			The configurations of every guild that configured logging.
		"""
		return await self._client.request("GET", "/settings/log", list[GuildLogConfig])

	async def set(self, guild_id: int, config: LogConfig) -> None:
		"""Replace a guild's log configuration.

		Args:
			guild_id: The guild.
			config: The configuration.
		"""
		await self._client.send("PUT", f"/guilds/{guild_id}/settings/log", body=config)

	async def delete(self, guild_id: int) -> None:
		"""Remove a guild's log configuration.

		Args:
			guild_id: The guild.
		"""
		await self._client.send("DELETE", f"/guilds/{guild_id}/settings/log")
