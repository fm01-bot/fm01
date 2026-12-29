"""``bot.api.suggestions``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import (
	CastVote,
	Decide,
	DecisionStatus,
	NewSuggestion,
	Suggestion,
	SuggestionConfig,
	SuggestionMessage,
	Vote,
	VoteResult,
)
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class SuggestionsApi:
	"""Suggestion operations: the guild setting, suggestions, votes and decisions. Every method can also raise
	`ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def config(self, guild_id: int) -> SuggestionConfig:
		"""Get a guild's suggestions setting.

		Args:
			guild_id: The guild.

		Returns:
			The setting. Off if the guild never set it.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/suggestions", SuggestionConfig)

	async def set_config(self, guild_id: int, config: SuggestionConfig) -> None:
		"""Set a guild's suggestions setting.

		Args:
			guild_id: The guild.
			config: The setting. A ``None`` channel turns suggestions off.
		"""
		await self._client.send("PUT", f"/guilds/{guild_id}/settings/suggestions", body=config)

	async def create(self, guild_id: int, author_id: int, content: str) -> Suggestion:
		"""Create a suggestion with the guild's next number.

		Args:
			guild_id: The guild.
			author_id: The member making the suggestion.
			content: The suggestion, 1 to 1000 characters.

		Returns:
			The suggestion, which the caller posts and records with `set_message`.

		Raises:
			SuggestionsDisabled: The guild has no suggestions channel.
		"""
		body = NewSuggestion(author_id=author_id, content=content)
		return await self._client.request("POST", f"/guilds/{guild_id}/suggestions", Suggestion, body=body)

	async def get(self, guild_id: int, number: int) -> Suggestion | None:
		"""Get a suggestion.

		Args:
			guild_id: The guild.
			number: The suggestion's number in the guild.

		Returns:
			The suggestion, or ``None`` if there is none.
		"""
		return await or_none(self._client.request("GET", f"/guilds/{guild_id}/suggestions/{number}", Suggestion))

	async def set_message(self, guild_id: int, number: int, channel_id: int, message_id: int) -> Suggestion | None:
		"""Record the message the bot posted for a suggestion.

		Args:
			guild_id: The guild.
			number: The suggestion's number in the guild.
			channel_id: The channel it was posted in.
			message_id: The posted message.

		Returns:
			The suggestion, or ``None`` if there is none.
		"""
		body = SuggestionMessage(channel_id=channel_id, message_id=message_id)
		return await or_none(
			self._client.request("PUT", f"/guilds/{guild_id}/suggestions/{number}/message", Suggestion, body=body)
		)

	async def vote(self, guild_id: int, number: int, user_id: int, vote: Vote) -> VoteResult | None:
		"""Cast a vote. The same vote again takes it back, the opposite vote replaces it.

		Args:
			guild_id: The guild.
			number: The suggestion's number in the guild.
			user_id: The voter.
			vote: Their vote.

		Returns:
			The counts and the voter's vote now, or ``None`` if there is no such suggestion.

		Raises:
			SuggestionClosed: The suggestion has a decision.
		"""
		body = CastVote(user_id=user_id, vote=vote)
		return await or_none(
			self._client.request("POST", f"/guilds/{guild_id}/suggestions/{number}/votes", VoteResult, body=body)
		)

	async def decide(
		self, guild_id: int, number: int, moderator_id: int, status: DecisionStatus, reason: str | None
	) -> Suggestion | None:
		"""Approve or deny a suggestion. Deciding again overwrites the earlier decision.

		Args:
			guild_id: The guild.
			number: The suggestion's number in the guild.
			moderator_id: The moderator deciding.
			status: The decision.
			reason: Why, up to 500 characters.

		Returns:
			The decided suggestion, or ``None`` if there is none.
		"""
		body = Decide(moderator_id=moderator_id, status=status, reason=reason)
		return await or_none(
			self._client.request("POST", f"/guilds/{guild_id}/suggestions/{number}/decision", Suggestion, body=body)
		)
