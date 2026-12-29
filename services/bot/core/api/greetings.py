"""``bot.api.greetings``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import GreetingConfig, GreetingKind

if TYPE_CHECKING:
	from core.api.client import ApiClient


class GreetingsApi:
	"""Join and leave message operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def get(self, kind: GreetingKind, guild_id: int) -> GreetingConfig | None:
		"""Get a guild's join or leave configuration.

		Args:
			kind: Join or leave messages.
			guild_id: The guild.

		Returns:
			The configuration, or ``None`` if the guild never configured it.
		"""
		return await self._client.request(
			"GET",
			f"/guilds/{guild_id}/settings/greetings/{kind}",
			GreetingConfig | None,  # ty: ignore[invalid-argument-type]
		)
