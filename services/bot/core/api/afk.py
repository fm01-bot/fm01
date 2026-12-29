"""``bot.api.afk``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import AfkMember, AfkToggle, AfkToggled

if TYPE_CHECKING:
	from core.api.client import ApiClient


class AfkApi:
	"""AFK operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def away(self) -> list[AfkMember]:
		"""List every member who is away, in every guild.

		Returns:
			The members, with their reason and previous nickname.
		"""
		return await self._client.request("GET", "/afk", list[AfkMember])

	async def toggle(self, guild_id: int, user_id: int, message: str, nick: str) -> AfkToggled:
		"""Make a member away, or back if they are away.

		Args:
			guild_id: The guild.
			user_id: The member.
			message: The reason, recorded if they become away.
			nick: Their current nickname, recorded if they become away.

		Returns:
			Whether they are now away, and the nickname to restore if they're back.
		"""
		body = AfkToggle(message=message, previous_nick=nick)
		return await self._client.request("POST", f"/guilds/{guild_id}/afk/{user_id}/toggle", AfkToggled, body=body)

	async def back(self, guild_id: int, user_id: int) -> None:
		"""Mark a member as back.

		Args:
			guild_id: The guild.
			user_id: The member.
		"""
		await self._client.send("DELETE", f"/guilds/{guild_id}/afk/{user_id}")
