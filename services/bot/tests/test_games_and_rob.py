"""Tests for PR 6: economy rob and localized minigames."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import discord
from cogs.economy import Economy
from cogs.games import Games
from cogs.games.blackjack import BlackjackView, blackjack_score
from cogs.games.hangman import normalize_guess
from cogs.games.rps import rps_outcome
from cogs.games.tictactoe import TicTacToeView, check_ttt_winner

from api import Balance

GUILD_ID = 900


def test_pure_game_helpers():
	assert rps_outcome("rock", "scissors") == "win"
	assert rps_outcome("rock", "paper") == "lose"
	assert rps_outcome("paper", "paper") == "draw"

	assert blackjack_score([("A", "♠"), ("K", "♥")]) == 21
	assert blackjack_score([("A", "♠"), ("9", "♥"), ("5", "♦")]) == 15
	assert blackjack_score([("A", "♠"), ("A", "♥"), ("9", "♦")]) == 21

	assert check_ttt_winner(["X", "X", "X", None, None, None, None, None, None]) == "X"
	assert check_ttt_winner(["X", "O", "X", "X", "O", "O", "O", "X", "X"]) == "draw"
	assert check_ttt_winner([None] * 9) is None

	assert normalize_guess("Spider-Man!") == "spiderman"


async def test_economy_rob_win_and_lose():
	bot = MagicMock()
	bot.api.economy.balance = AsyncMock(side_effect=[Balance(cash=500, bank=0), Balance(cash=400, bank=0)])
	bot.api.economy.transfer = AsyncMock()
	bot.api.economy.remove_money = AsyncMock()
	cog = Economy(bot)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.author = MagicMock(spec=discord.Member, id=1, bot=False)
	ctx.send = AsyncMock()
	target = MagicMock(spec=discord.Member, id=2, bot=False)

	with patch("cogs.economy.random_helper.randbool", return_value=True):
		await cog.rob.callback(cog, ctx, target)

	bot.api.economy.transfer.assert_awaited_once()
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "rob.win"

	bot.api.economy.balance = AsyncMock(side_effect=[Balance(cash=500, bank=0), Balance(cash=400, bank=0)])
	with patch("cogs.economy.random_helper.randbool", return_value=False):
		await cog.rob.callback(cog, ctx, target)

	bot.api.economy.remove_money.assert_awaited_once()
	assert ctx.send.await_args.args[0] == "rob.lose"


async def test_coinflip_wager_payout():
	bot = MagicMock()
	bot.api.economy.remove_money = AsyncMock()
	bot.api.economy.add_money = AsyncMock()
	bot.custom_response.get_message = AsyncMock(return_value="Heads")
	cog = Games(bot)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.author = MagicMock(spec=discord.Member, id=1)
	ctx.send = AsyncMock()

	with patch("cogs.games.random.choice", return_value="heads"):
		await cog.coinflip.callback(cog, ctx, "heads", bet=100)

	bot.api.economy.remove_money.assert_awaited_once_with(GUILD_ID, 1, 100)
	bot.api.economy.add_money.assert_awaited_once_with(GUILD_ID, 1, 200)
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "games.coinflip.win_bet"

	bot.api.economy.remove_money.reset_mock()
	bot.api.economy.add_money.reset_mock()
	with patch("cogs.games.random.choice", return_value="heads"):
		await cog.coinflip.callback(cog, ctx, "heads", bet=0)

	bot.api.economy.remove_money.assert_not_awaited()
	bot.api.economy.add_money.assert_not_awaited()
	assert ctx.send.await_args.args[0] == "games.coinflip.win"


async def test_hangman_and_guessmovie_use_localized_data_and_pay_winner():
	bot = MagicMock()
	bot.api.economy.remove_money = AsyncMock()
	bot.api.economy.add_money = AsyncMock()
	cog = Games(bot)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.channel = MagicMock(spec=discord.TextChannel, id=10)
	ctx.author = MagicMock(spec=discord.Member, id=1)
	ctx.send = AsyncMock(return_value=MagicMock(edit=AsyncMock()))

	guess = MagicMock(spec=discord.Message)
	guess.author = ctx.author
	guess.channel = ctx.channel
	guess.content = "cat"
	bot.wait_for = AsyncMock(return_value=guess)

	with patch("cogs.games.load_hangman_words", AsyncMock(return_value=["cat"])):
		await cog.hangman.callback(cog, ctx, bet=50, multiplayer=False)
	bot.api.economy.add_money.assert_awaited_once_with(GUILD_ID, 1, 100)
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "games.hangman.win_bet"

	bot.api.economy.add_money.reset_mock()
	bot.custom_response.get_message = AsyncMock(return_value={"🦁 👑": "The Lion King"})
	movie_guess = MagicMock(spec=discord.Message)
	movie_guess.author = ctx.author
	movie_guess.channel = ctx.channel
	movie_guess.content = "the lion king"
	bot.wait_for = AsyncMock(return_value=movie_guess)

	await cog.guessmovie.callback(cog, ctx, bet=25)
	bot.api.economy.add_money.assert_awaited_once_with(GUILD_ID, 1, 50)
	assert ctx.send.await_args.args[0] == "games.guessmovie.win_bet"


async def test_standalone_dice_eightball_and_dailymessage():
	bot = MagicMock()
	cog = Games(bot)
	ctx = MagicMock()
	ctx.send = AsyncMock()

	await cog.dice.callback(cog, ctx, sides=6)
	assert ctx.send.await_args is not None
	assert ctx.send.await_args.args[0] == "games.dice.response"
	assert 1 <= ctx.send.await_args.kwargs["result"] <= 6

	await cog.eightball.callback(cog, ctx, question="Will tests pass?")
	assert ctx.send.await_args.args[0] == "games.eightball.response"

	await cog.dailymessage.callback(cog, ctx)
	assert ctx.send.await_args.args[0] == "games.dailymessage.response"


async def test_blackjack_and_tictactoe_timeout_prevent_free_refund_exploit():

	bot = MagicMock()
	bot.api.economy.add_money = AsyncMock()
	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.author = MagicMock(spec=discord.Member, id=1)

	# Player has 12, dealer already has 20 -> timeout auto-stands and loses (no free refund)
	bj = BlackjackView(bot, ctx, [], [("7", "♠"), ("5", "♥")], [("K", "♦"), ("Q", "♣")], 100, "Hit", "Stand")
	assert bj.has_components_v2()
	await bj.on_timeout()
	bot.api.economy.add_money.assert_not_awaited()

	# TicTacToe: O already staked, X stalls on X's turn -> O wins the 2x pot
	px = MagicMock(spec=discord.Member, id=1)
	po = MagicMock(spec=discord.Member, id=2)
	ttt = TicTacToeView(bot, GUILD_ID, px, po, 50)
	assert ttt.has_components_v2()
	ttt.o_staked = True
	ttt.turn = "X"
	await ttt.on_timeout()
	bot.api.economy.add_money.assert_awaited_once_with(GUILD_ID, 2, 100)


async def test_guessmovie_answered_by_someone_else_pays_nobody():
	bot = MagicMock()
	bot.api.economy.remove_money = AsyncMock()
	bot.api.economy.add_money = AsyncMock()
	bot.custom_response.get_message = AsyncMock(return_value={"🦁 👑": "The Lion King"})
	cog = Games(bot)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.channel = MagicMock(spec=discord.TextChannel, id=10)
	ctx.author = MagicMock(spec=discord.Member, id=1)
	ctx.send = AsyncMock()
	alt_answer = MagicMock(spec=discord.Message)
	alt_answer.author = MagicMock(spec=discord.Member, id=2)
	alt_answer.channel = ctx.channel
	alt_answer.content = "the lion king"
	bot.wait_for = AsyncMock(return_value=alt_answer)

	await cog.guessmovie.callback(cog, ctx, bet=1000)

	# The stake is lost; paying the answerer would mint money (stake 1000 on a main, answer with an alt).
	bot.api.economy.remove_money.assert_awaited_once_with(GUILD_ID, 1, 1000)
	bot.api.economy.add_money.assert_not_awaited()


async def _click(view: discord.ui.LayoutView, user: discord.Member, label: str) -> MagicMock:
	"""Dispatch a button click the way discord.py does: interaction_check first, then the callback."""
	interaction = MagicMock()
	interaction.user = user
	interaction.response.send_message = AsyncMock()
	interaction.response.edit_message = AsyncMock()
	button = next(b for b in view.walk_children() if isinstance(b, discord.ui.Button) and b.label == label)
	if await view.interaction_check(interaction):
		await button.callback(interaction)
	return interaction


async def test_rps_pvp_both_players_pick_with_buttons_so_no_choice_is_public():
	bot = MagicMock()
	bot.api.economy.remove_money = AsyncMock()
	bot.api.economy.add_money = AsyncMock()
	bot.custom_response.get_message = AsyncMock(side_effect=lambda key, *a, **k: key.rsplit(".", 1)[-1].title())
	cog = Games(bot)

	challenger = MagicMock(spec=discord.Member, id=1, bot=False)
	opponent = MagicMock(spec=discord.Member, id=2, bot=False)
	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.author = challenger
	ctx.send = AsyncMock()

	# No move in the command: anything typed there is visible to the opponent.
	await cog.rps.callback(cog, ctx, opponent=opponent, bet=10)
	assert ctx.send.await_args is not None
	view = ctx.send.await_args.kwargs["view"]
	assert view.has_components_v2()

	choice_emojis = {
		b.label: str(b.emoji) for b in view.walk_children() if isinstance(b, discord.ui.Button) and b.emoji is not None
	}
	assert choice_emojis == {"Rock": "🪨", "Paper": "📄", "Scissors": "✂️"}

	first = await _click(view, challenger, "Paper")
	first.response.edit_message.assert_not_awaited()  # the opponent still has to pick
	await _click(view, opponent, "Rock")

	bot.api.economy.add_money.assert_awaited_once_with(GUILD_ID, challenger.id, 20)


async def test_load_hangman_words_fetches_per_locale_and_falls_back_to_english_on_404():
	from cogs.games import hangman

	def make_cm(status: int, body: str = "") -> MagicMock:
		resp = MagicMock(status=status)
		resp.text = AsyncMock(return_value=body)
		cm = MagicMock()
		cm.__aenter__ = AsyncMock(return_value=resp)
		cm.__aexit__ = AsyncMock(return_value=False)
		return cm

	def fake_get(url: str) -> MagicMock:
		if "/hu/" in url:
			return make_cm(200, "a 999\nmiért 500\n1234 400\nszendvicset 300\nverylongwordexceedingtwelve 10\n")
		if "/en/" in url:
			return make_cm(200, "python 500\nadventure 300\n")
		return make_cm(404)

	session = MagicMock(closed=False)
	session.get = MagicMock(side_effect=fake_get)

	with patch.dict(hangman._HANGMAN_WORDS, {}, clear=True):
		hu_first = await hangman.load_hangman_words("hu", session)
		hu_second = await hangman.load_hangman_words("hu", session)
		missing = await hangman.load_hangman_words("xx", session)

	assert hu_first == ["miért", "szendvicset"]
	assert hu_second is hu_first
	assert missing == ["python", "adventure"]
	# One call for hu, one 404 for xx, one fallback call for en.
	assert session.get.call_count == 3


async def test_hangman_unavailable_does_not_stake_bet():
	bot = MagicMock()
	bot.locale_cache = {}
	bot.api.economy.remove_money = AsyncMock()
	cog = Games(bot)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID, preferred_locale=discord.Locale.american_english)
	ctx.interaction = None
	ctx.author = MagicMock(spec=discord.Member, id=1)
	ctx.send = AsyncMock()

	with patch("cogs.games.load_hangman_words", AsyncMock(return_value=[])):
		await cog.hangman.callback(cog, ctx, bet=50, multiplayer=False)

	bot.api.economy.remove_money.assert_not_awaited()
	ctx.send.assert_awaited_once_with("games.hangman.unavailable")
