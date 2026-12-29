"""Blackjack: hands, scoring and the table view."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

import discord
from cogs.games.layout import apply_layout, bet_key, render_embed_payload
from core import Bot, Context
from core.api import api_actor

CARD_RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
CARD_SUITS = ("♠", "♥", "♦", "♣")


def blackjack_score(hand: Sequence[tuple[str, str]]) -> int:
	"""Compute the optimal Blackjack hand value, treating Aces as 11 or 1."""
	total = 0
	aces = 0
	for rank, _suit in hand:
		if rank == "A":
			total += 11
			aces += 1
		elif rank in ("K", "Q", "J"):
			total += 10
		else:
			total += int(rank)
	while total > 21 and aces > 0:
		total -= 10
		aces -= 1
	return total


def format_hand(hand: Sequence[tuple[str, str]], *, hide_second: bool = False) -> str:
	if hide_second and len(hand) >= 2:
		return f"`{hand[0][0]}{hand[0][1]}` `??`"
	return " ".join(f"`{r}{s}`" for r, s in hand)


class BlackjackView(discord.ui.LayoutView):
	def __init__(
		self,
		bot: Bot,
		ctx: Context,
		deck: list[tuple[str, str]],
		player_hand: list[tuple[str, str]],
		dealer_hand: list[tuple[str, str]],
		bet: int,
		hit_label: str,
		stand_label: str,
	) -> None:
		super().__init__(timeout=90.0)
		self.bot = bot
		self.ctx = ctx
		self.deck = deck
		self.player_hand = player_hand
		self.dealer_hand = dealer_hand
		self.bet = bet
		self.finished = False
		self._lock = asyncio.Lock()

		self.hit_btn = discord.ui.Button(label=hit_label, style=discord.ButtonStyle.primary)
		self.stand_btn = discord.ui.Button(label=stand_label, style=discord.ButtonStyle.secondary)
		self.hit_btn.callback = self._hit
		self.stand_btn.callback = self._stand
		self._action_row = discord.ui.ActionRow(self.hit_btn, self.stand_btn)
		self.add_item(self._action_row)

	def render(self, payload: dict[str, Any]) -> None:
		apply_layout(self, payload, self._action_row)

	async def interaction_check(self, interaction: discord.Interaction) -> bool:
		return interaction.user.id == self.ctx.author.id

	def _disable_all(self) -> None:
		self.hit_btn.disabled = True
		self.stand_btn.disabled = True

	async def _finish(self, interaction: discord.Interaction, result_key: str, payout: int) -> None:
		self.finished = True
		self._disable_all()
		if payout > 0 and self.ctx.guild is not None:
			await self.bot.api.economy.add_money(self.ctx.guild.id, self.ctx.author.id, payout)
		payload = await render_embed_payload(
			self.bot,
			bet_key(result_key, self.bet),
			interaction,
			player_hand=format_hand(self.player_hand),
			player_score=blackjack_score(self.player_hand),
			dealer_hand=format_hand(self.dealer_hand),
			dealer_score=blackjack_score(self.dealer_hand),
			bet=self.bet,
			payout=payout,
		)
		self.render(payload)
		await interaction.response.edit_message(view=self)
		self.stop()

	async def _resolve_stand(self, interaction: discord.Interaction) -> None:
		while blackjack_score(self.dealer_hand) < 17:
			self.dealer_hand.append(self.deck.pop())
		p_score = blackjack_score(self.player_hand)
		d_score = blackjack_score(self.dealer_hand)
		if d_score > 21 or p_score > d_score:
			await self._finish(interaction, "games.blackjack.win", self.bet * 2)
		elif p_score == d_score:
			await self._finish(interaction, "games.blackjack.push", self.bet)
		else:
			await self._finish(interaction, "games.blackjack.lose", 0)

	async def _hit(self, interaction: discord.Interaction) -> None:
		with api_actor(interaction.user.id):
			async with self._lock:
				if self.finished:
					return
				self.player_hand.append(self.deck.pop())
				score = blackjack_score(self.player_hand)
				if score > 21:
					await self._finish(interaction, "games.blackjack.bust", 0)
					return
				if score == 21:
					await self._resolve_stand(interaction)
					return
				payload = await render_embed_payload(
					self.bot,
					bet_key("games.blackjack.turn", self.bet),
					interaction,
					player_hand=format_hand(self.player_hand),
					player_score=score,
					dealer_hand=format_hand(self.dealer_hand, hide_second=True),
					bet=self.bet,
				)
				self.render(payload)
				await interaction.response.edit_message(view=self)

	async def _stand(self, interaction: discord.Interaction) -> None:
		with api_actor(interaction.user.id):
			async with self._lock:
				if self.finished:
					return
				await self._resolve_stand(interaction)

	async def on_timeout(self) -> None:
		with api_actor(None):
			async with self._lock:
				if self.finished:
					return
				self.finished = True
				self._disable_all()
				if self.bet > 0 and self.ctx.guild is not None:
					# Auto-stand on timeout so a losing hand cannot stall for a free refund.
					while blackjack_score(self.dealer_hand) < 17:
						self.dealer_hand.append(self.deck.pop())
					p_score = blackjack_score(self.player_hand)
					d_score = blackjack_score(self.dealer_hand)
					if d_score > 21 or p_score > d_score:
						await self.bot.api.economy.add_money(self.ctx.guild.id, self.ctx.author.id, self.bet * 2)
					elif p_score == d_score:
						await self.bot.api.economy.add_money(self.ctx.guild.id, self.ctx.author.id, self.bet)
