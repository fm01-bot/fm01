"""``bot.api.defense``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import AutoNickConfig, GuildServerDefense, ServerDefenseConfig, VerificationMessage

if TYPE_CHECKING:
	from core.api.client import ApiClient


class DefenseApi:
	"""Server defense (antialt, whitelist, verification) and role-based auto-nickname operations."""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def all(self) -> list[GuildServerDefense]:
		"""List every guild's server defense configuration."""
		return await self._client.request("GET", "/settings/defense", list[GuildServerDefense])

	async def get(self, guild_id: int) -> ServerDefenseConfig:
		"""Get a guild's server defense configuration."""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/defense", ServerDefenseConfig)

	async def set(self, guild_id: int, config: ServerDefenseConfig) -> ServerDefenseConfig:
		"""Replace a guild's server defense configuration."""
		return await self._client.request(
			"PUT", f"/guilds/{guild_id}/settings/defense", ServerDefenseConfig, body=config
		)

	async def set_verification_message(
		self, guild_id: int, channel_id: int | None, message_id: int | None
	) -> ServerDefenseConfig:
		"""Record the posted verification panel message location."""
		return await self._client.request(
			"PUT",
			f"/guilds/{guild_id}/settings/defense/verification-message",
			ServerDefenseConfig,
			body=VerificationMessage(channel_id=channel_id, message_id=message_id),
		)

	async def get_autonick(self, guild_id: int) -> AutoNickConfig:
		"""Get a guild's role-based auto-nickname rules."""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/autonick", AutoNickConfig)

	async def set_autonick(self, guild_id: int, config: AutoNickConfig) -> AutoNickConfig:
		"""Replace a guild's role-based auto-nickname rules."""
		return await self._client.request("PUT", f"/guilds/{guild_id}/settings/autonick", AutoNickConfig, body=config)
