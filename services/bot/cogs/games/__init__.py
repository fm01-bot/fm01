"""Economy-integrated minigames and standalone fun commands, fully localized and overrideable."""

from __future__ import annotations

import asyncio
import random
from typing import Literal

import discord
from cogs.games.blackjack import CARD_RANKS, CARD_SUITS, BlackjackView, blackjack_score, format_hand
from cogs.games.hangman import HANGMAN_STAGES, load_hangman_words, normalize_guess
from cogs.games.layout import bet_key, extract_edit_parts, render_embed_payload
from cogs.games.rps import RpsChallengeView, rps_outcome
from cogs.games.tictactoe import TicTacToeView
from core import Bot, Context, command
from core.api import InsufficientFunds
from core.cooldowns import shared_cooldown
from core.locale import DEFAULT_LOCALE, resolve_locale
from discord import app_commands
from discord.ext import commands
from helpers.custom_response import RESPONSES_PATH

__all__ = ("Games",)


class Games(commands.GroupCog, name="games"):
	def __init__(self, client: Bot) -> None:
		self.client = client
		self._preload_task: asyncio.Task[None] | None = None

	async def _preload_wordlists(self) -> None:
		locales = sorted({p.name.removesuffix(".l10n.json") for p in RESPONSES_PATH.glob("*.l10n.json")})
		for locale in locales or [DEFAULT_LOCALE]:
			await load_hangman_words(locale, self.client.session)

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
			await ctx.send(bet_key("games.coinflip.win", bet), result=result_label, bet=bet, payout=payout)
		else:
			await ctx.send(bet_key("games.coinflip.lose", bet), result=result_label, bet=bet)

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
			payload = await render_embed_payload(
				self.client,
				bet_key("games.rps.challenge", bet),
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
			await ctx.send(bet_key("games.rps.win", bet), choice=p_label, bot_choice=b_label, payout=payout)
		elif outcome == "draw":
			await self._payout(ctx, bet)
			await ctx.send(bet_key("games.rps.draw", bet), choice=p_label, bot_choice=b_label)
		else:
			await ctx.send(bet_key("games.rps.lose", bet), choice=p_label, bot_choice=b_label, bet=bet)

	@command(user=False, l10n_key="tictactoe", aliases=["ttt", "amoba"])
	async def tictactoe(self, ctx: Context, opponent: discord.Member, bet: commands.Range[int, 0] = 0):
		assert ctx.guild is not None and isinstance(ctx.author, discord.Member)
		if opponent.bot or opponent.id == ctx.author.id:
			await ctx.send("games.errors.invalid_opponent")
			return
		if not await self._stake(ctx, bet):
			return
		view = TicTacToeView(self.client, ctx.guild.id, ctx.author, opponent, bet)
		payload = await render_embed_payload(
			self.client, bet_key("games.tictactoe.turn", bet), ctx, player=ctx.author, mark="X", bet=bet
		)
		view.render(payload)
		await ctx.send(view=view)

	@command(l10n_key="blackjack", aliases=["bj"])
	async def blackjack(self, ctx: Context, bet: commands.Range[int, 0] = 0):
		if not await self._stake(ctx, bet):
			return
		deck = [(r, s) for r in CARD_RANKS for s in CARD_SUITS]
		random.shuffle(deck)
		player_hand = [deck.pop(), deck.pop()]
		dealer_hand = [deck.pop(), deck.pop()]

		if blackjack_score(player_hand) == 21:
			payout = int(bet * 2.5)
			await self._payout(ctx, payout)
			await ctx.send(
				bet_key("games.blackjack.natural", bet),
				player_hand=format_hand(player_hand),
				player_score=21,
				dealer_hand=format_hand(dealer_hand),
				dealer_score=blackjack_score(dealer_hand),
				payout=payout,
			)
			return

		hit_label = await self._label("games.blackjack.hit_button", ctx, "Hit")
		stand_label = await self._label("games.blackjack.stand_button", ctx, "Stand")
		view = BlackjackView(self.client, ctx, deck, player_hand, dealer_hand, bet, hit_label, stand_label)
		payload = await render_embed_payload(
			self.client,
			bet_key("games.blackjack.turn", bet),
			ctx,
			player_hand=format_hand(player_hand),
			player_score=blackjack_score(player_hand),
			dealer_hand=format_hand(dealer_hand, hide_second=True),
			bet=bet,
		)
		view.render(payload)
		await ctx.send(view=view)

	@command(l10n_key="hangman")
	async def hangman(self, ctx: Context, bet: commands.Range[int, 0] = 0, multiplayer: bool = False):
		locale = resolve_locale(ctx, getattr(self.client, "locale_cache", None))
		words = await load_hangman_words(locale, self.client.session)
		if not words:
			await ctx.send("games.hangman.unavailable")
			return
		if not await self._stake(ctx, bet):
			return
		word = random.choice(words)

		guessed: set[str] = set()
		wrong: list[str] = []
		max_wrong = len(HANGMAN_STAGES) - 1

		def render_word() -> str:
			return " ".join(ch if (not ch.isalpha() or ch in guessed) else "\\_" for ch in word)

		board_msg = await ctx.send(
			"games.hangman.turn",
			word=render_word(),
			stage=HANGMAN_STAGES[0],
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
				payload = await render_embed_payload(
					self.client,
					"games.hangman.turn",
					ctx,
					word=render_word(),
					stage=HANGMAN_STAGES[len(wrong)],
					wrong=", ".join(wrong) or "—",
				)
				content, embeds = extract_edit_parts(payload)
				try:
					await board_msg.edit(content=content, embeds=embeds)
				except discord.HTTPException:
					pass

		if all(not ch.isalpha() or ch in guessed for ch in word):
			payout = bet * 2
			await self._payout(ctx, payout)
			await ctx.send(
				bet_key("games.hangman.win", bet),
				word=word,
				stage=HANGMAN_STAGES[len(wrong)],
				payout=payout,
			)
		else:
			await ctx.send(
				bet_key("games.hangman.lose", bet),
				word=word,
				stage=HANGMAN_STAGES[max_wrong],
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
			bet_key("games.guessmovie.win", payout), winner=winner_msg.author, movie=str(title), payout=payout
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
