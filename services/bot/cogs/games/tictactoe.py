"""Tic-tac-toe: the win check and the board view."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any, Literal

import discord
from cogs.games.layout import apply_layout, bet_key, render_embed_payload, send_ephemeral_payload
from core import Bot
from core.api import InsufficientFunds, api_actor


def check_ttt_winner(board: Sequence[str | None]) -> str | None:
	"""Return ``'X'`` or ``'O'`` if someone won the 3x3 board, ``'draw'`` if full, else ``None``."""
	lines = (
		(0, 1, 2),
		(3, 4, 5),
		(6, 7, 8),
		(0, 3, 6),
		(1, 4, 7),
		(2, 5, 8),
		(0, 4, 8),
		(2, 4, 6),
	)
	for a, b, c in lines:
		if board[a] is not None and board[a] == board[b] == board[c]:
			return board[a]
	if all(cell is not None for cell in board):
		return "draw"
	return None


class TicTacToeView(discord.ui.LayoutView):
	def __init__(
		self,
		bot: Bot,
		guild_id: int,
		player_x: discord.Member,
		player_o: discord.Member,
		bet: int,
	) -> None:
		super().__init__(timeout=120.0)
		self.bot = bot
		self.guild_id = guild_id
		self.player_x = player_x
		self.player_o = player_o
		self.bet = bet
		self.o_staked = False
		self.board: list[str | None] = [None] * 9
		self.turn: Literal["X", "O"] = "X"
		self.finished = False
		self._lock = asyncio.Lock()

		self._buttons: list[discord.ui.Button[Any]] = []
		for idx in range(9):
			btn = discord.ui.Button(label="\u200b", style=discord.ButtonStyle.secondary)
			btn.callback = self._make_move_cb(idx, btn)
			self._buttons.append(btn)
		self._rows = [discord.ui.ActionRow(*self._buttons[r * 3 : r * 3 + 3]) for r in range(3)]
		for row in self._rows:
			self.add_item(row)

	def render(self, payload: dict[str, Any]) -> None:
		apply_layout(self, payload, *self._rows)

	def _current_player(self) -> discord.Member:
		return self.player_x if self.turn == "X" else self.player_o

	def _disable_all(self) -> None:
		for btn in self._buttons:
			btn.disabled = True

	def _make_move_cb(self, idx: int, btn: discord.ui.Button[Any]):
		async def _cb(interaction: discord.Interaction) -> None:
			with api_actor(interaction.user.id):
				async with self._lock:
					if self.finished or self.board[idx] is not None:
						return
					if interaction.user.id != self._current_player().id:
						payload = await render_embed_payload(self.bot, "games.tictactoe.not_your_turn", interaction)
						await send_ephemeral_payload(interaction, payload)
						return

					if self.turn == "O" and self.bet > 0 and not self.o_staked:
						try:
							await self.bot.api.economy.remove_money(self.guild_id, self.player_o.id, self.bet)
						except InsufficientFunds:
							payload = await render_embed_payload(
								self.bot, "games.errors.insufficient_funds", interaction, amount=self.bet
							)
							await send_ephemeral_payload(interaction, payload)
							return
						self.o_staked = True

					mark = self.turn
					self.board[idx] = mark
					btn.label = mark
					btn.style = discord.ButtonStyle.danger if mark == "X" else discord.ButtonStyle.primary
					btn.disabled = True

					winner_mark = check_ttt_winner(self.board)
					if winner_mark is not None:
						self.finished = True
						self._disable_all()
						if winner_mark == "draw":
							if self.bet > 0:
								await self.bot.api.economy.add_money(self.guild_id, self.player_x.id, self.bet)
								if self.o_staked:
									await self.bot.api.economy.add_money(self.guild_id, self.player_o.id, self.bet)
							payload = await render_embed_payload(
								self.bot,
								bet_key("games.tictactoe.draw", self.bet),
								interaction,
								player_x=self.player_x,
								player_o=self.player_o,
							)
						else:
							winner = self.player_x if winner_mark == "X" else self.player_o
							pot = self.bet * (2 if self.o_staked else 1)
							if pot > 0:
								await self.bot.api.economy.add_money(self.guild_id, winner.id, pot)
							payload = await render_embed_payload(
								self.bot,
								bet_key("games.tictactoe.win", pot),
								interaction,
								winner=winner,
								mark=winner_mark,
								payout=pot,
							)
						self.render(payload)
						await interaction.response.edit_message(view=self)
						self.stop()
						return

					self.turn = "O" if self.turn == "X" else "X"
					payload = await render_embed_payload(
						self.bot,
						bet_key("games.tictactoe.turn", self.bet),
						interaction,
						player=self._current_player(),
						mark=self.turn,
						bet=self.bet,
					)
					self.render(payload)
					await interaction.response.edit_message(view=self)

		return _cb

	async def on_timeout(self) -> None:
		with api_actor(None):
			async with self._lock:
				if self.finished:
					return
				self.finished = True
				self._disable_all()
				if self.bet > 0:
					if self.o_staked:
						# Stalling on your turn forfeits the pot to the opponent.
						winner = self.player_o if self.turn == "X" else self.player_x
						await self.bot.api.economy.add_money(self.guild_id, winner.id, self.bet * 2)
					else:
						await self.bot.api.economy.add_money(self.guild_id, self.player_x.id, self.bet)
