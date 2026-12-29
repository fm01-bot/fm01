"""Rock-paper-scissors: the rules and the challenge view."""

from __future__ import annotations

import asyncio
from typing import Any, Literal

import discord
from cogs.games.layout import apply_layout, bet_key, render_embed_payload, send_ephemeral_payload
from core import Bot
from core.api import InsufficientFunds, api_actor

_RPS_BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
RPS_EMOJIS = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}


def rps_outcome(first: str, second: str) -> Literal["win", "lose", "draw"]:
	"""Return the outcome of rock-paper-scissors from ``first``'s perspective."""
	if first == second:
		return "draw"
	return "win" if _RPS_BEATS.get(first) == second else "lose"


class RpsChallengeView(discord.ui.LayoutView):
	def __init__(
		self,
		bot: Bot,
		guild_id: int,
		challenger: discord.Member,
		opponent: discord.Member,
		bet: int,
		labels: dict[str, str],
	) -> None:
		super().__init__(timeout=60.0)
		self.bot = bot
		self.guild_id = guild_id
		self.challenger = challenger
		self.opponent = opponent
		self.bet = bet
		self.labels = labels
		self.picks: dict[int, str] = {}
		self.resolved = False
		self._lock = asyncio.Lock()

		self._buttons: list[discord.ui.Button[Any]] = []
		for choice in ("rock", "paper", "scissors"):
			btn = discord.ui.Button(label=labels[choice], emoji=RPS_EMOJIS[choice], style=discord.ButtonStyle.primary)
			btn.callback = self._make_cb(choice)
			self._buttons.append(btn)
		decline_btn = discord.ui.Button(label=labels["decline"], style=discord.ButtonStyle.danger)
		decline_btn.callback = self._decline
		self._buttons.append(decline_btn)
		self._action_row = discord.ui.ActionRow(*self._buttons)
		self.add_item(self._action_row)

	def render(self, payload: dict[str, Any]) -> None:
		apply_layout(self, payload, self._action_row)

	async def interaction_check(self, interaction: discord.Interaction) -> bool:
		return interaction.user.id in (self.challenger.id, self.opponent.id)

	def _disable_all(self) -> None:
		for btn in self._buttons:
			btn.disabled = True

	async def _refund(self) -> None:
		"""Return every stake taken so far: the challenger's at the command, the opponent's at their pick."""
		if self.bet <= 0:
			return
		await self.bot.api.economy.add_money(self.guild_id, self.challenger.id, self.bet)
		if self.opponent.id in self.picks:
			await self.bot.api.economy.add_money(self.guild_id, self.opponent.id, self.bet)

	def _make_cb(self, choice: str):
		async def _cb(interaction: discord.Interaction) -> None:
			with api_actor(interaction.user.id):
				async with self._lock:
					if self.resolved:
						return
					user_id = interaction.user.id
					if user_id == self.opponent.id and self.bet > 0 and user_id not in self.picks:
						try:
							await self.bot.api.economy.remove_money(self.guild_id, user_id, self.bet)
						except InsufficientFunds:
							payload = await render_embed_payload(
								self.bot, "games.errors.insufficient_funds", interaction, amount=self.bet
							)
							await send_ephemeral_payload(interaction, payload)
							return
					self.picks[user_id] = choice
					if len(self.picks) < 2:
						payload = await render_embed_payload(
							self.bot, "games.rps.picked", interaction, choice=self.labels[choice]
						)
						await send_ephemeral_payload(interaction, payload)
						return

					self.resolved = True
					self._disable_all()
					c1, c2 = self.picks[self.challenger.id], self.picks[self.opponent.id]
					outcome = rps_outcome(c1, c2)
					labels = {"choice1": self.labels[c1], "choice2": self.labels[c2]}
					if outcome == "draw":
						await self._refund()
						payload = await render_embed_payload(
							self.bot,
							bet_key("games.rps.pvp_draw", self.bet),
							interaction,
							player1=self.challenger,
							player2=self.opponent,
							**labels,
						)
					else:
						winner = self.challenger if outcome == "win" else self.opponent
						if self.bet > 0:
							await self.bot.api.economy.add_money(self.guild_id, winner.id, self.bet * 2)
						payload = await render_embed_payload(
							self.bot,
							bet_key("games.rps.pvp_win", self.bet),
							interaction,
							winner=winner,
							player1=self.challenger,
							player2=self.opponent,
							payout=self.bet * 2,
							**labels,
						)
					self.render(payload)
					await interaction.response.edit_message(view=self)
					self.stop()

		return _cb

	async def _decline(self, interaction: discord.Interaction) -> None:
		with api_actor(interaction.user.id):
			async with self._lock:
				if self.resolved:
					return
				self.resolved = True
				self._disable_all()
				await self._refund()
				payload = await render_embed_payload(
					self.bot, bet_key("games.rps.declined", self.bet), interaction, opponent=self.opponent
				)
				self.render(payload)
				await interaction.response.edit_message(view=self)
				self.stop()

	async def on_timeout(self) -> None:
		with api_actor(None):
			async with self._lock:
				if not self.resolved:
					self.resolved = True
					await self._refund()
