"""``bot.api.levels``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from api import (
	Leaderboard,
	LevelConfig,
	LevelOverrides,
	LevelReward,
	MemberLevel,
	UserIds,
	XpAward,
	XpResult,
)

if TYPE_CHECKING:
	from core.api.client import ApiClient


class LevelsApi:
	"""Leveling operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def config(self, guild_id: int) -> LevelConfig:
		"""Get a guild's leveling configuration.

		Args:
			guild_id: The guild.

		Returns:
			The configuration. The defaults if the guild never configured leveling.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/leveling", LevelConfig)

	async def rewards(self, guild_id: int) -> list[LevelReward]:
		"""List a guild's role rewards.

		Args:
			guild_id: The guild.

		Returns:
			The rewards, lowest level first.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/leveling/rewards", list[LevelReward])

	async def overrides(self, guild_id: int) -> LevelOverrides:
		"""List a guild's channel and role XP overrides.

		Args:
			guild_id: The guild.

		Returns:
			The overrides.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/leveling/overrides", LevelOverrides)

	async def award(self, guild_id: int, user_id: int, amount: int) -> XpResult:
		"""Give a member XP and update their level.

		Args:
			guild_id: The guild.
			user_id: The member.
			amount: The XP. Positive.

		Returns:
			The member's new XP and level, and the level they had before.
		"""
		body = XpAward(amount=amount)
		return await self._client.request("POST", f"/guilds/{guild_id}/levels/{user_id}/xp", XpResult, body=body)

	async def member(self, guild_id: int, user_id: int) -> MemberLevel:
		"""Get a member's XP, level and rank.

		Args:
			guild_id: The guild.
			user_id: The member.

		Returns:
			The member's level. All zero, without a rank, if they have no XP.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/levels/{user_id}", MemberLevel)

	async def members(self, guild_id: int, user_ids: Sequence[int]) -> dict[int, MemberLevel]:
		"""Get several members' XP and level.

		Args:
			guild_id: The guild.
			user_ids: The members.

		Returns:
			The members that have XP, by user ID.
		"""
		body = UserIds(user_ids=list(user_ids))
		entries = await self._client.request("POST", f"/guilds/{guild_id}/levels/lookup", list[MemberLevel], body=body)
		return {entry.user_id: entry for entry in entries}

	async def leaderboard(self, guild_id: int, offset: int = 0, limit: int = 10) -> Leaderboard:
		"""List one page of a guild's members by XP, most first.

		Args:
			guild_id: The guild.
			offset: How many members to skip.
			limit: The most members to return, up to 100.

		Returns:
			The page, and how many members have XP.
		"""
		path = f"/guilds/{guild_id}/levels/leaderboard"
		return await self._client.request("GET", path, Leaderboard, offset=offset, limit=limit)
