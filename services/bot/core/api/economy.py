"""``bot.api.economy``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import AddMoneyRequest, Balance, LeaderboardEntry, MoveRequest, RemoveMoneyRequest, TransferRequest, Wallet

if TYPE_CHECKING:
	from core.api.client import ApiClient


class EconomyApi:
	"""The Ledger's operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def balance(self, guild_id: int, user_id: int) -> Balance:
		"""Get a member's balance.

		Args:
			guild_id: The guild the account belongs to.
			user_id: The member.

		Returns:
			The balance. All zero if the member has no account.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/economy/accounts/{user_id}", Balance)

	async def add_money(self, guild_id: int, user_id: int, amount: int, wallet: Wallet = "cash") -> Balance:
		"""Add money to a member's wallet, paying off debt first.

		Args:
			guild_id: The guild the account belongs to.
			user_id: The member to pay.
			amount: How much to add. Positive.
			wallet: The wallet the money goes to.

		Returns:
			The new balance.
		"""
		body = AddMoneyRequest(user_id=user_id, amount=amount, wallet=wallet)
		return await self._client.request("POST", f"/guilds/{guild_id}/economy/add-money", Balance, body=body)

	async def remove_money(self, guild_id: int, user_id: int, amount: int, wallet: Wallet = "cash") -> Balance:
		"""Take money from a member's account.

		Args:
			guild_id: The guild the account belongs to.
			user_id: The member to charge.
			amount: How much to take. Positive.
			wallet: The wallet the money comes from. The bank may go negative.

		Returns:
			The new balance.

		Raises:
			InsufficientFunds: ``wallet`` is ``"cash"`` and the member holds less than ``amount``.
		"""
		body = RemoveMoneyRequest(user_id=user_id, amount=amount, wallet=wallet)
		return await self._client.request("POST", f"/guilds/{guild_id}/economy/remove-money", Balance, body=body)

	async def move(self, guild_id: int, user_id: int, amount: int, source: Wallet, target: Wallet) -> Balance:
		"""Move money between a member's own wallets (deposit or withdraw).

		Args:
			guild_id: The guild the account belongs to.
			user_id: The member.
			amount: How much to move. Positive.
			source: The wallet the money leaves.
			target: The wallet the money reaches.

		Returns:
			The new balance.

		Raises:
			InsufficientFunds: ``source`` holds less than ``amount``.
		"""
		body = MoveRequest(user_id=user_id, amount=amount, source=source, target=target)
		return await self._client.request("POST", f"/guilds/{guild_id}/economy/move", Balance, body=body)

	async def transfer(self, guild_id: int, sender_id: int, recipient_id: int, amount: int) -> None:
		"""Give cash from one member to another. If it fails, neither balance changes.

		Args:
			guild_id: The guild both accounts belong to.
			sender_id: The member who pays.
			recipient_id: The member who receives.
			amount: How much cash to give. Positive.

		Raises:
			ValueError: The sender is the recipient.
			InsufficientFunds: The sender holds less cash than ``amount``.
		"""
		if sender_id == recipient_id:
			raise ValueError("cannot transfer to the same account")
		body = TransferRequest(sender_id=sender_id, recipient_id=recipient_id, amount=amount)
		await self._client.send("POST", f"/guilds/{guild_id}/economy/transfer", body=body)

	async def leaderboard(self, guild_id: int, limit: int = 10) -> list[LeaderboardEntry]:
		"""List a guild's richest members.

		Args:
			guild_id: The guild.
			limit: The most members to return, up to 100.

		Returns:
			Members by cash plus bank, richest first.
		"""
		return await self._client.request(
			"GET", f"/guilds/{guild_id}/economy/leaderboard", list[LeaderboardEntry], limit=limit
		)
