"""Economy-integrated minigames and standalone fun commands, fully localized and overrideable."""

from __future__ import annotations

import asyncio
import logging
import random
import re
from collections.abc import Sequence
from typing import Any, Literal

import aiohttp
import discord
from core import Bot, Context, command
from core.api import InsufficientFunds, api_actor
from core.cooldowns import shared_cooldown
from core.locale import DEFAULT_LOCALE, resolve_locale
from discord import app_commands
from discord.ext import commands
from helpers.custom_response import RESPONSES_PATH

log = logging.getLogger(__name__)

__all__ = (
	"Games",
	"blackjack_score",
	"check_ttt_winner",
	"normalize_guess",
	"rps_outcome",
)

_CARD_RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
_CARD_SUITS = ("♠", "♥", "♦", "♣")

_HANGMAN_STAGES = (
	"```\n  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========\n```",
)

_RPS_BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
_RPS_EMOJIS = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}

_NON_WORD_RE = re.compile(r"[^\w]", re.UNICODE)
_HANGMAN_WORDLIST_URL = (
	"https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/{lang}/{lang}_50k.txt"
)
_HANGMAN_LOCALE_ALIASES = {"zh": "zh_cn"}
_HANGMAN_WORDLIST_LIMIT = 10_000
_HANGMAN_WORDS: dict[str, list[str]] = {}
_HANGMAN_WORDS_LOCK = asyncio.Lock()


def _bet_key(base: str, amount: int) -> str:
	return f"{base}_bet" if amount > 0 else base


async def _fetch_hangman_words(client: aiohttp.ClientSession, lang: str) -> list[str] | None:
	try:
		async with client.get(_HANGMAN_WORDLIST_URL.format(lang=lang)) as resp:
			if resp.status == 404:
				return []
			if resp.status != 200:
				log.warning("Remote hangman wordlist for %r returned HTTP %s", lang, resp.status)
				return None
			lines = (await resp.text()).splitlines()[:_HANGMAN_WORDLIST_LIMIT]
	except (aiohttp.ClientError, TimeoutError):
		log.warning("Failed to fetch remote hangman wordlist for locale %r", lang)
		return None
	return list(
		dict.fromkeys(w for line in lines if line and 4 <= len(w := line.split()[0].casefold()) <= 12 and w.isalpha())
	)


async def _load_hangman_words(locale: str = DEFAULT_LOCALE, session: aiohttp.ClientSession | None = None) -> list[str]:
	"""Fetch and cache the hangman word list for ``locale`` once per process."""
	lang = _HANGMAN_LOCALE_ALIASES.get(locale, locale)
	if lang in _HANGMAN_WORDS:
		return _HANGMAN_WORDS[lang]
	async with _HANGMAN_WORDS_LOCK:
		if lang in _HANGMAN_WORDS:
			return _HANGMAN_WORDS[lang]
		own_session = session is None or session.closed
		client = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) if own_session else session
		assert client is not None
		try:
			words = await _fetch_hangman_words(client, lang)
			if words:
				_HANGMAN_WORDS[lang] = words
				return words
			if words == [] and lang != DEFAULT_LOCALE:
				fallback = _HANGMAN_WORDS.get(DEFAULT_LOCALE)
				if fallback is None:
					fallback = await _fetch_hangman_words(client, DEFAULT_LOCALE) or []
					if fallback:
						_HANGMAN_WORDS[DEFAULT_LOCALE] = fallback
				if fallback:
					_HANGMAN_WORDS[lang] = fallback
					return fallback
			return []
		finally:
			if own_session:
				await client.close()


def normalize_guess(text: str) -> str:
	"""Normalize a player guess for accent/case/punctuation-tolerant comparison."""
	return _NON_WORD_RE.sub("", text).casefold()


def rps_outcome(first: str, second: str) -> Literal["win", "lose", "draw"]:
	"""Return the outcome of rock-paper-scissors from ``first``'s perspective."""
	if first == second:
		return "draw"
	return "win" if _RPS_BEATS.get(first) == second else "lose"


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


def _format_hand(hand: Sequence[tuple[str, str]], *, hide_second: bool = False) -> str:
	if hide_second and len(hand) >= 2:
		return f"`{hand[0][0]}{hand[0][1]}` `??`"
	return " ".join(f"`{r}{s}`" for r, s in hand)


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


async def _render_embed_payload(bot: Bot, key: str, target: Any, **kwargs: Any) -> dict[str, Any]:
	msg = await bot.custom_response.get_message(key, target, convert_embeds=True, **kwargs)
	return msg if isinstance(msg, dict) else {"content": str(msg)}


def _extract_edit_parts(payload: dict[str, Any]) -> tuple[str | None, list[discord.Embed]]:
	raw_content = payload.get("content")
	content = str(raw_content) if raw_content is not None else None
	raw_embeds = payload.get("embeds")
	if isinstance(raw_embeds, list):
		embeds = [e for e in raw_embeds if isinstance(e, discord.Embed)]
	elif isinstance(payload.get("embed"), discord.Embed):
		embeds = [payload["embed"]]
	else:
		embeds = []
	return content, embeds


async def _send_ephemeral_payload(interaction: discord.Interaction, payload: dict[str, Any]) -> None:
	content, embeds = _extract_edit_parts(payload)
	await interaction.response.send_message(content=content, embeds=embeds, ephemeral=True)


def _apply_layout(view: discord.ui.LayoutView, payload: dict[str, Any], *action_rows: discord.ui.ActionRow) -> None:
	"""Populate ``view`` with localized Components V2 content followed by ``action_rows``."""
	view.clear_items()
	if isinstance(rendered := payload.get("view"), discord.ui.LayoutView):
		container = next((c for c in rendered.children if isinstance(c, discord.ui.Container)), None)
		target = container if container is not None else rendered
		for row in action_rows:
			target.add_item(row)
		for child in list(rendered.children):
			view.add_item(child)
		rendered.stop()
	else:
		text = payload["content"] if "content" in payload else str(payload)
		view.add_item(discord.ui.Container(discord.ui.TextDisplay(str(text)), *action_rows))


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
		_apply_layout(self, payload, self._action_row)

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
		payload = await _render_embed_payload(
			self.bot,
			_bet_key(result_key, self.bet),
			interaction,
			player_hand=_format_hand(self.player_hand),
			player_score=blackjack_score(self.player_hand),
			dealer_hand=_format_hand(self.dealer_hand),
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
				payload = await _render_embed_payload(
					self.bot,
					_bet_key("games.blackjack.turn", self.bet),
					interaction,
					player_hand=_format_hand(self.player_hand),
					player_score=score,
					dealer_hand=_format_hand(self.dealer_hand, hide_second=True),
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
			btn = discord.ui.Button(label=labels[choice], emoji=_RPS_EMOJIS[choice], style=discord.ButtonStyle.primary)
			btn.callback = self._make_cb(choice)
			self._buttons.append(btn)
		decline_btn = discord.ui.Button(label=labels["decline"], style=discord.ButtonStyle.danger)
		decline_btn.callback = self._decline
		self._buttons.append(decline_btn)
		self._action_row = discord.ui.ActionRow(*self._buttons)
		self.add_item(self._action_row)

	def render(self, payload: dict[str, Any]) -> None:
		_apply_layout(self, payload, self._action_row)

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
							payload = await _render_embed_payload(
								self.bot, "games.errors.insufficient_funds", interaction, amount=self.bet
							)
							await _send_ephemeral_payload(interaction, payload)
							return
					self.picks[user_id] = choice
					if len(self.picks) < 2:
						payload = await _render_embed_payload(
							self.bot, "games.rps.picked", interaction, choice=self.labels[choice]
						)
						await _send_ephemeral_payload(interaction, payload)
						return

					self.resolved = True
					self._disable_all()
					c1, c2 = self.picks[self.challenger.id], self.picks[self.opponent.id]
					outcome = rps_outcome(c1, c2)
					labels = {"choice1": self.labels[c1], "choice2": self.labels[c2]}
					if outcome == "draw":
						await self._refund()
						payload = await _render_embed_payload(
							self.bot,
							_bet_key("games.rps.pvp_draw", self.bet),
							interaction,
							player1=self.challenger,
							player2=self.opponent,
							**labels,
						)
					else:
						winner = self.challenger if outcome == "win" else self.opponent
						if self.bet > 0:
							await self.bot.api.economy.add_money(self.guild_id, winner.id, self.bet * 2)
						payload = await _render_embed_payload(
							self.bot,
							_bet_key("games.rps.pvp_win", self.bet),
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
				payload = await _render_embed_payload(
					self.bot, _bet_key("games.rps.declined", self.bet), interaction, opponent=self.opponent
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
		_apply_layout(self, payload, *self._rows)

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
						payload = await _render_embed_payload(self.bot, "games.tictactoe.not_your_turn", interaction)
						await _send_ephemeral_payload(interaction, payload)
						return

					if self.turn == "O" and self.bet > 0 and not self.o_staked:
						try:
							await self.bot.api.economy.remove_money(self.guild_id, self.player_o.id, self.bet)
						except InsufficientFunds:
							payload = await _render_embed_payload(
								self.bot, "games.errors.insufficient_funds", interaction, amount=self.bet
							)
							await _send_ephemeral_payload(interaction, payload)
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
							payload = await _render_embed_payload(
								self.bot,
								_bet_key("games.tictactoe.draw", self.bet),
								interaction,
								player_x=self.player_x,
								player_o=self.player_o,
							)
						else:
							winner = self.player_x if winner_mark == "X" else self.player_o
							pot = self.bet * (2 if self.o_staked else 1)
							if pot > 0:
								await self.bot.api.economy.add_money(self.guild_id, winner.id, pot)
							payload = await _render_embed_payload(
								self.bot,
								_bet_key("games.tictactoe.win", pot),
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
					payload = await _render_embed_payload(
						self.bot,
						_bet_key("games.tictactoe.turn", self.bet),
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


class Games(commands.GroupCog, name="games"):
	def __init__(self, client: Bot) -> None:
		self.client = client
		self._preload_task: asyncio.Task[None] | None = None

	async def _preload_wordlists(self) -> None:
		locales = sorted({p.name.removesuffix(".l10n.json") for p in RESPONSES_PATH.glob("*.l10n.json")})
		for locale in locales or [DEFAULT_LOCALE]:
			await _load_hangman_words(locale, self.client.session)

	async def cog_load(self) -> None:
		self._preload_task = asyncio.create_task(self._preload_wordlists())

	async def cog_unload(self) -> None:
		if self._preload_task is not None and not self._preload_task.done():
			self._preload_task.cancel()

	async def _stake(self, ctx: Context, bet: int) -> bool:
		if bet <= 0:
			return True
		if ctx.guild is None:
			await ctx.send("games.errors.guild_only_bet")
			return False
		try:
			await self.client.api.economy.remove_money(ctx.guild.id, ctx.author.id, bet)
		except InsufficientFunds:
			await ctx.send("games.errors.insufficient_funds", amount=bet)
			return False
		return True

	async def _payout(self, ctx: Context, amount: int) -> None:
		if amount > 0 and ctx.guild is not None:
			await self.client.api.economy.add_money(ctx.guild.id, ctx.author.id, amount)

	async def _label(self, key: str, ctx: Context, fallback: str) -> str:
		raw = await self.client.custom_response.get_message(key, ctx)
		return raw if isinstance(raw, str) else fallback

	@command(l10n_key="coinflip", aliases=["cf"])
	@app_commands.choices(
		choice=[
			app_commands.Choice(name="coinflip-args-choice-heads", value="heads"),
			app_commands.Choice(name="coinflip-args-choice-tails", value="tails"),
		]
	)
	async def coinflip(self, ctx: Context, choice: Literal["heads", "tails"], bet: commands.Range[int, 0] = 0):
		if not await self._stake(ctx, bet):
			return
		result = random.choice(("heads", "tails"))
		result_label = await self._label(f"games.coinflip.sides.{result}", ctx, result)
		if result == choice:
			payout = bet * 2
			await self._payout(ctx, payout)
			await ctx.send(_bet_key("games.coinflip.win", bet), result=result_label, bet=bet, payout=payout)
		else:
			await ctx.send(_bet_key("games.coinflip.lose", bet), result=result_label, bet=bet)

	@command(l10n_key="rps")
	@app_commands.choices(
		choice=[
			app_commands.Choice(name="rps-args-choice-rock", value="rock"),
			app_commands.Choice(name="rps-args-choice-paper", value="paper"),
			app_commands.Choice(name="rps-args-choice-scissors", value="scissors"),
		]
	)
	async def rps(
		self,
		ctx: Context,
		choice: Literal["rock", "paper", "scissors"] | None = None,
		opponent: discord.Member | None = None,
		bet: commands.Range[int, 0] = 0,
	):
		if opponent is not None:
			if ctx.guild is None or not isinstance(ctx.author, discord.Member):
				await ctx.send("games.errors.guild_only_pvp")
				return
			if opponent.bot or opponent.id == ctx.author.id:
				await ctx.send("games.errors.invalid_opponent")
				return
			if not await self._stake(ctx, bet):
				return
			labels = {
				"rock": await self._label("games.rps.choices.rock", ctx, "Rock"),
				"paper": await self._label("games.rps.choices.paper", ctx, "Paper"),
				"scissors": await self._label("games.rps.choices.scissors", ctx, "Scissors"),
				"decline": await self._label("games.rps.decline_button", ctx, "Decline"),
			}
			# A move typed in the command would be public, so PvP ignores it and both players pick on the buttons.
			view = RpsChallengeView(self.client, ctx.guild.id, ctx.author, opponent, bet, labels)
			payload = await _render_embed_payload(
				self.client,
				_bet_key("games.rps.challenge", bet),
				ctx,
				challenger=ctx.author,
				opponent=opponent,
				bet=bet,
			)
			view.render(payload)
			await ctx.send(view=view)
			return

		if choice is None:
			raise commands.BadArgument("choice")
		if not await self._stake(ctx, bet):
			return
		bot_choice = random.choice(("rock", "paper", "scissors"))
		outcome = rps_outcome(choice, bot_choice)
		p_label = await self._label(f"games.rps.choices.{choice}", ctx, choice)
		b_label = await self._label(f"games.rps.choices.{bot_choice}", ctx, bot_choice)
		if outcome == "win":
			payout = bet * 2
			await self._payout(ctx, payout)
			await ctx.send(_bet_key("games.rps.win", bet), choice=p_label, bot_choice=b_label, payout=payout)
		elif outcome == "draw":
			await self._payout(ctx, bet)
			await ctx.send(_bet_key("games.rps.draw", bet), choice=p_label, bot_choice=b_label)
		else:
			await ctx.send(_bet_key("games.rps.lose", bet), choice=p_label, bot_choice=b_label, bet=bet)

	@command(user=False, l10n_key="tictactoe", aliases=["ttt", "amoba"])
	async def tictactoe(self, ctx: Context, opponent: discord.Member, bet: commands.Range[int, 0] = 0):
		assert ctx.guild is not None and isinstance(ctx.author, discord.Member)
		if opponent.bot or opponent.id == ctx.author.id:
			await ctx.send("games.errors.invalid_opponent")
			return
		if not await self._stake(ctx, bet):
			return
		view = TicTacToeView(self.client, ctx.guild.id, ctx.author, opponent, bet)
		payload = await _render_embed_payload(
			self.client, _bet_key("games.tictactoe.turn", bet), ctx, player=ctx.author, mark="X", bet=bet
		)
		view.render(payload)
		await ctx.send(view=view)

	@command(l10n_key="blackjack", aliases=["bj"])
	async def blackjack(self, ctx: Context, bet: commands.Range[int, 0] = 0):
		if not await self._stake(ctx, bet):
			return
		deck = [(r, s) for r in _CARD_RANKS for s in _CARD_SUITS]
		random.shuffle(deck)
		player_hand = [deck.pop(), deck.pop()]
		dealer_hand = [deck.pop(), deck.pop()]

		if blackjack_score(player_hand) == 21:
			payout = int(bet * 2.5)
			await self._payout(ctx, payout)
			await ctx.send(
				_bet_key("games.blackjack.natural", bet),
				player_hand=_format_hand(player_hand),
				player_score=21,
				dealer_hand=_format_hand(dealer_hand),
				dealer_score=blackjack_score(dealer_hand),
				payout=payout,
			)
			return

		hit_label = await self._label("games.blackjack.hit_button", ctx, "Hit")
		stand_label = await self._label("games.blackjack.stand_button", ctx, "Stand")
		view = BlackjackView(self.client, ctx, deck, player_hand, dealer_hand, bet, hit_label, stand_label)
		payload = await _render_embed_payload(
			self.client,
			_bet_key("games.blackjack.turn", bet),
			ctx,
			player_hand=_format_hand(player_hand),
			player_score=blackjack_score(player_hand),
			dealer_hand=_format_hand(dealer_hand, hide_second=True),
			bet=bet,
		)
		view.render(payload)
		await ctx.send(view=view)

	@command(l10n_key="hangman")
	async def hangman(self, ctx: Context, bet: commands.Range[int, 0] = 0, multiplayer: bool = False):
		locale = resolve_locale(ctx, getattr(self.client, "locale_cache", None))
		words = await _load_hangman_words(locale, self.client.session)
		if not words:
			await ctx.send("games.hangman.unavailable")
			return
		if not await self._stake(ctx, bet):
			return
		word = random.choice(words)

		guessed: set[str] = set()
		wrong: list[str] = []
		max_wrong = len(_HANGMAN_STAGES) - 1

		def render_word() -> str:
			return " ".join(ch if (not ch.isalpha() or ch in guessed) else "\\_" for ch in word)

		board_msg = await ctx.send(
			"games.hangman.turn",
			word=render_word(),
			stage=_HANGMAN_STAGES[0],
			wrong="—",
		)

		def check(msg: discord.Message) -> bool:
			if msg.author.bot or msg.channel.id != ctx.channel.id:
				return False
			if not multiplayer and msg.author.id != ctx.author.id:
				return False
			text = msg.content.strip()
			return bool(text) and (text.isalpha() or normalize_guess(text) == normalize_guess(word))

		while len(wrong) < max_wrong and any(ch.isalpha() and ch not in guessed for ch in word):
			try:
				guess_msg = await self.client.wait_for("message", timeout=60.0, check=check)
			except TimeoutError:
				await ctx.send("games.hangman.timeout", word=word)
				return

			text = guess_msg.content.strip().casefold()
			if len(text) > 1:
				if normalize_guess(text) == normalize_guess(word):
					guessed.update(ch for ch in word if ch.isalpha())
					break
				if text not in wrong:
					wrong.append(text)
			else:
				letter = text
				if letter in guessed or letter in wrong:
					continue
				if letter in word:
					guessed.add(letter)
				else:
					wrong.append(letter)

			try:
				await guess_msg.delete()
			except discord.HTTPException:
				pass  # dm's, missing perms, somehow got deleted already

			if (
				board_msg is not None
				and any(ch.isalpha() and ch not in guessed for ch in word)
				and len(wrong) < max_wrong
			):
				payload = await _render_embed_payload(
					self.client,
					"games.hangman.turn",
					ctx,
					word=render_word(),
					stage=_HANGMAN_STAGES[len(wrong)],
					wrong=", ".join(wrong) or "—",
				)
				content, embeds = _extract_edit_parts(payload)
				try:
					await board_msg.edit(content=content, embeds=embeds)
				except discord.HTTPException:
					pass

		if all(not ch.isalpha() or ch in guessed for ch in word):
			payout = bet * 2
			await self._payout(ctx, payout)
			await ctx.send(
				_bet_key("games.hangman.win", bet),
				word=word,
				stage=_HANGMAN_STAGES[len(wrong)],
				payout=payout,
			)
		else:
			await ctx.send(
				_bet_key("games.hangman.lose", bet),
				word=word,
				stage=_HANGMAN_STAGES[max_wrong],
				bet=bet,
			)

	@command(l10n_key="guessmovie", aliases=["movie"])
	@shared_cooldown(15)
	async def guessmovie(self, ctx: Context, bet: commands.Range[int, 0] = 0):
		if not await self._stake(ctx, bet):
			return
		raw_movies = await self.client.custom_response.get_message("games.guessmovie.movies", ctx)
		if isinstance(raw_movies, dict) and raw_movies:
			clues, title = random.choice(list(raw_movies.items()))
		else:
			clues, title = "🦁 👑", "The Lion King"

		await ctx.send("games.guessmovie.prompt", clues=str(clues))
		target_norm = normalize_guess(str(title))

		def check(msg: discord.Message) -> bool:
			return (
				not msg.author.bot and msg.channel.id == ctx.channel.id and normalize_guess(msg.content) == target_norm
			)

		try:
			winner_msg = await self.client.wait_for("message", timeout=30.0, check=check)
		except TimeoutError:
			await ctx.send("games.guessmovie.timeout", movie=str(title))
			return

		# we only pay the author to avoid cash farms (alt accounts answering)
		payout = bet * 2 if winner_msg.author.id == ctx.author.id else 0
		await self._payout(ctx, payout)
		await ctx.send(
			_bet_key("games.guessmovie.win", payout), winner=winner_msg.author, movie=str(title), payout=payout
		)

	@command(l10n_key="dice", aliases=["roll", "dobokocka"])
	async def dice(self, ctx: Context, sides: commands.Range[int, 2, 1000] = 6):
		result = random.randint(1, sides)
		await ctx.send("games.dice.response", result=result, sides=sides)

	@command(l10n_key="eightball", aliases=["8ball", "kerdes"])
	async def eightball(self, ctx: Context, *, question: commands.Range[str, 1, 300] | None = None):
		await ctx.send("games.eightball.response", question=question)

	@command(l10n_key="dailymessage", aliases=["napiuzi"])
	@shared_cooldown(86400)
	async def dailymessage(self, ctx: Context):
		await ctx.send("games.dailymessage.response")


async def setup(client: Bot) -> None:
	await client.add_cog(Games(client))
