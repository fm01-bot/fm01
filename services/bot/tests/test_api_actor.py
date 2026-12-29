from __future__ import annotations

import asyncio
import datetime
import json
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from cogs.bear_trap import BearTrap
from cogs.games.blackjack import BlackjackView
from cogs.games.rps import RpsChallengeView
from cogs.games.tictactoe import TicTacToeView
from cogs.giveaway import Giveaway, GiveawayJoinButton, GiveawayLeaveButton
from cogs.reaction_roles import ReactionRoles
from cogs.starboard import Starboards
from cogs.suggestions import Suggestions, SuggestionVoteButton
from cogs.ticket import ActiveTicketControlsView, ArchivedTicketControlsView, Ticket, TicketModal
from core.api import ACTOR_HEADER, ORIGIN_HEADER, ApiClient, api_actor, current_api_actor
from core.bot import Bot, _ActorCommandTree
from core.config import Config
from core.settings import GuildSettings
from discord.ext import commands
from helpers.custom_response import CustomResponse
from helpers.scheduler import ExpiryScheduler

from api import (
	Balance,
	BearTrapState,
	GiveawayEntry,
	GiveawayRecord,
	Prefix,
	StarboardEntry,
	StarredMessage,
	TicketConfig,
	Vote,
)
from api import Ticket as TicketRecord

BIG = 1234567890123456789
GUILD_ID = 1001
CHANNEL_ID = 2002
USER_ID = 3003
OTHER_USER_ID = 4004


class _StandIn:
	def __init__(self) -> None:
		self.requests: list[dict[str, Any]] = []
		self.status = 200
		self.body: Any = {}

	async def handle(self, request: web.Request) -> web.Response:
		self.requests.append(
			{
				"method": request.method,
				"path": request.path,
				"headers": dict(request.headers),
			}
		)
		if request.path == "/health":
			return web.Response(status=200, text="ok")
		if self.status == 204:
			return web.Response(status=204)
		return web.Response(status=self.status, text=json.dumps(self.body), content_type="application/json")


@pytest.fixture
async def stand_in() -> AsyncIterator[tuple[_StandIn, ApiClient]]:
	fake = _StandIn()
	app = web.Application()
	app.router.add_route("*", "/{tail:.*}", fake.handle)
	server = TestServer(app)
	await server.start_server()
	client = ApiClient(str(server.make_url("")), "secret", "instance-a")
	try:
		yield fake, client
	finally:
		await client.close()
		await server.close()


def _make_config() -> Config:
	return Config(
		debug=False,
		owner_ids=[1],
		modules=[],
		log_channel_id=0,
		allowed_contexts={"guild": True, "dm_channel": True, "private_channel": True},
		allowed_installs={"guild": True, "user": True},
		allowed_mentions={"everyone": False, "roles": False, "users": False},
		emojis={},
	)


@pytest.fixture
async def bot_with_api(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[Bot, _StandIn]]:
	fake = _StandIn()
	app = web.Application()
	app.router.add_route("*", "/{tail:.*}", fake.handle)
	server = TestServer(app)
	await server.start_server()
	monkeypatch.setenv("API_URL", str(server.make_url("")))
	monkeypatch.setenv("API_INTERNAL_TOKEN", "secret")
	with patch("core.bot.update_slash_localizations"):
		bot = Bot(config=_make_config())
	bot.loop = asyncio.get_running_loop()
	bot.blacklist.loaded = True
	bot._connection.user = MagicMock(spec=discord.ClientUser, id=999999)
	try:
		yield bot, fake
	finally:
		await bot.api.close()
		await bot.event_bus.close()
		await bot.state_store.close()
		await bot.health.close()
		await bot.cooldowns.close()
		await server.close()


def _make_member(user_id: int, *, name: str = "tester") -> MagicMock:
	member = MagicMock(spec=discord.Member)
	member.id = user_id
	member.bot = False
	member.name = member.global_name = member.display_name = name
	member.discriminator = "0"
	member.accent_color = None
	member.display_avatar.url = "https://cdn.example.com/avatar.png"
	member.avatar_decoration = None
	member.banner = None
	member.created_at = None
	member.mention = f"<@{user_id}>"
	member.roles = []
	member.guild_permissions = discord.Permissions.all()
	return member


def _make_interaction(client: Any, user_id: int, guild: Any = None, channel: Any = None) -> MagicMock:
	interaction = MagicMock(spec=discord.Interaction)
	interaction.client = client
	interaction.user = _make_member(user_id)
	interaction.guild = guild
	interaction.guild_id = guild.id if guild is not None else GUILD_ID
	interaction.channel = channel
	interaction.locale = discord.Locale.american_english
	interaction.type = discord.InteractionType.application_command
	interaction.command_failed = False
	interaction.extras = {}
	interaction.permissions = discord.Permissions.all()
	interaction.app_permissions = discord.Permissions.all()
	interaction.response = MagicMock()
	interaction.response.is_done.return_value = False
	interaction.response.defer = AsyncMock()
	interaction.response.send_message = AsyncMock()
	interaction.response.edit_message = AsyncMock()
	interaction.followup = MagicMock()
	interaction.followup.send = AsyncMock()
	interaction.message = None
	return interaction


async def test_api_client_sends_actor_header_only_within_scope(stand_in: tuple[_StandIn, ApiClient]) -> None:
	fake, client = stand_in
	assert current_api_actor() is None

	fake.body = {"cash": 10, "bank": 0}
	await client.economy.balance(GUILD_ID, USER_ID)
	assert ACTOR_HEADER not in fake.requests[-1]["headers"]
	assert fake.requests[-1]["headers"]["Authorization"] == "Bearer secret"
	assert fake.requests[-1]["headers"][ORIGIN_HEADER] == "instance-a"

	fake.status = 204
	await client.settings.set_prefix(GUILD_ID, Prefix(prefix="!", mention=False))
	assert ACTOR_HEADER not in fake.requests[-1]["headers"]

	fake.status = 200
	fake.body = {"cash": 50, "bank": 0}
	with api_actor(BIG):
		assert current_api_actor() == BIG
		await client.economy.add_money(GUILD_ID, USER_ID, 40)
		headers = fake.requests[-1]["headers"]
		assert headers[ACTOR_HEADER] == str(BIG)
		assert headers["Authorization"] == "Bearer secret"
		assert headers[ORIGIN_HEADER] == "instance-a"

		fake.status = 204
		await client.economy.transfer(GUILD_ID, USER_ID, OTHER_USER_ID, 5)
		assert fake.requests[-1]["headers"][ACTOR_HEADER] == str(BIG)

		await client.ping()
		assert fake.requests[-1]["path"] == "/health"
		assert ACTOR_HEADER not in fake.requests[-1]["headers"]

	assert current_api_actor() is None
	fake.status = 200
	fake.body = {"cash": 50, "bank": 0}
	await client.economy.balance(GUILD_ID, USER_ID)
	assert ACTOR_HEADER not in fake.requests[-1]["headers"]


async def test_api_actor_nested_clear_and_exception_reset(stand_in: tuple[_StandIn, ApiClient]) -> None:
	fake, client = stand_in
	fake.body = {"cash": 1, "bank": 0}

	with api_actor(1):
		assert current_api_actor() == 1
		with api_actor(None):
			assert current_api_actor() is None
			await client.economy.balance(GUILD_ID, USER_ID)
			assert ACTOR_HEADER not in fake.requests[-1]["headers"]

		assert current_api_actor() == 1
		await client.economy.balance(GUILD_ID, USER_ID)
		assert fake.requests[-1]["headers"][ACTOR_HEADER] == "1"

		with pytest.raises(RuntimeError), api_actor(2):
			assert current_api_actor() == 2
			raise RuntimeError("boom")

		assert current_api_actor() == 1

	assert current_api_actor() is None


async def test_bot_invoke_sets_actor_and_fetch_prefix_stays_none(
	bot_with_api: tuple[Bot, _StandIn],
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	bot, fake = bot_with_api
	observed: list[int | None] = []

	@bot.command(name="actortest")
	async def actortest(ctx: commands.Context[Any]) -> None:
		observed.append(current_api_actor())
		fake.body = {"cash": 100, "bank": 0}
		await bot.api.economy.add_money(GUILD_ID, ctx.author.id, 10)

	@bot.command(name="actorfail")
	async def actorfail(ctx: commands.Context[Any]) -> None:
		observed.append(current_api_actor())
		raise RuntimeError("boom")

	fake.body = {"prefix": "?!", "mention": False}
	msg = MagicMock(spec=discord.Message)
	msg.author = _make_member(USER_ID)
	msg.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	msg.channel = MagicMock(spec=discord.TextChannel, id=CHANNEL_ID)
	msg.content = "?!actortest"
	msg.webhook_id = None

	prefix = await bot.fetch_prefix(msg)
	assert prefix == "?!"
	assert fake.requests[0]["path"] == f"/internal/guilds/{GUILD_ID}/settings/prefix"
	assert ACTOR_HEADER not in fake.requests[0]["headers"]

	ctx = await bot.get_context(msg)
	await bot.invoke(ctx)

	assert observed == [USER_ID]
	assert fake.requests[-1]["headers"][ACTOR_HEADER] == str(USER_ID)
	assert current_api_actor() is None

	observed.clear()
	handle_error = AsyncMock()
	monkeypatch.setattr("core.bot.handle_error", handle_error)
	msg.content = "?!actorfail"
	fail_ctx = await bot.get_context(msg)
	await bot.invoke(fail_ctx)
	await asyncio.sleep(0)  # let scheduled on_command_error task settle
	assert observed == [USER_ID]
	assert current_api_actor() is None
	handle_error.assert_awaited_once()


async def test_actor_command_tree_propagates_actor_for_slash_and_hybrid_commands(
	bot_with_api: tuple[Bot, _StandIn],
) -> None:
	bot, fake = bot_with_api
	assert isinstance(bot.tree, _ActorCommandTree)
	observed: list[int | None] = []

	@bot.hybrid_command(name="hybridactor")
	async def hybridactor(ctx: commands.Context[Any]) -> None:
		observed.append(current_api_actor())
		fake.body = {"cash": 25, "bank": 0}
		await bot.api.economy.add_money(GUILD_ID, ctx.author.id, 25)

	@bot.tree.command(name="slashfail")
	async def slashfail(interaction: discord.Interaction) -> None:
		observed.append(current_api_actor())
		raise RuntimeError("command failed")

	interaction = _make_interaction(bot, BIG, guild=None, channel=MagicMock(spec=discord.DMChannel))
	interaction.data = {"name": "hybridactor", "type": 1, "options": []}
	await bot.tree._call(interaction)

	assert observed == [BIG]
	assert fake.requests[-1]["headers"][ACTOR_HEADER] == str(BIG)
	assert current_api_actor() is None

	observed.clear()
	fail_interaction = _make_interaction(bot, OTHER_USER_ID, guild=None, channel=MagicMock(spec=discord.DMChannel))
	fail_interaction.data = {"name": "slashfail", "type": 1, "options": []}
	await bot.tree._call(fail_interaction)
	assert observed == [OTHER_USER_ID]
	assert current_api_actor() is None


async def test_expiry_scheduler_clears_inherited_actor() -> None:
	seen: list[tuple[str, int | None]] = []
	done = asyncio.Event()

	class ProbeScheduler(ExpiryScheduler[int]):
		async def fetch_pending(self) -> list[tuple[int, int, datetime.datetime]]:
			seen.append(("fetch", current_api_actor()))
			overdue = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(seconds=5)
			return [(1, GUILD_ID, overdue)]

		async def process_expired(self, key: int, guild_id: int) -> None:
			seen.append((f"process:{key}", current_api_actor()))
			if key == 2:
				done.set()

	bot = MagicMock()
	bot.wait_until_ready = AsyncMock()
	bot.shard_count = 1
	bot.shard_ids = None
	bot.shards = {}

	scheduler = ProbeScheduler(bot)
	with api_actor(USER_ID):
		scheduler.start()
		scheduler.schedule_at(2, GUILD_ID, datetime.datetime.now(tz=datetime.UTC))
		await asyncio.wait_for(done.wait(), timeout=2.0)
		assert current_api_actor() == USER_ID
	scheduler.stop()

	assert ("fetch", None) in seen
	assert ("process:1", None) in seen
	assert ("process:2", None) in seen
	assert current_api_actor() is None


async def test_background_reconcile_and_spawn_runners_clear_actor(monkeypatch: pytest.MonkeyPatch) -> None:
	observed: list[tuple[str, int | None]] = []

	bt_bot = MagicMock()
	bt_bot.wait_until_ready = AsyncMock()
	bt_bot.shard_count = 1
	bt_bot.shard_ids = None
	bt_bot.shards = {}
	bt_bot.settings = GuildSettings(bt_bot.event_bus)
	bt_bot.api.bear_trap.get = AsyncMock(return_value=BearTrapState())
	bt_bot.api.bear_trap.all = AsyncMock(return_value={})
	bt_cog = BearTrap(bt_bot)

	async def fake_bt_reconcile(guild_id: int, *, verify: bool = False) -> bool:
		observed.append(("bear_trap", current_api_actor()))
		return True

	monkeypatch.setattr(bt_cog, "reconcile", fake_bt_reconcile)

	rr_bot = MagicMock()
	rr_bot.wait_until_ready = AsyncMock()
	rr_bot.shard_count = 1
	rr_bot.shard_ids = None
	rr_bot.shards = {}
	rr_bot.settings = GuildSettings(rr_bot.event_bus)
	rr_cog = ReactionRoles(rr_bot)

	async def fake_rr_reconcile(guild_id: int) -> None:
		observed.append(("reaction_roles", current_api_actor()))

	monkeypatch.setattr(rr_cog, "reconcile", fake_rr_reconcile)

	sb_bot = MagicMock()
	sb_bot.settings = GuildSettings(sb_bot.event_bus)
	sb_cog = Starboards(sb_bot)

	async def fake_sb_edit(key: tuple[int, int, str]) -> None:
		observed.append(("starboard", current_api_actor()))

	monkeypatch.setattr(sb_cog, "_edit_later", fake_sb_edit)

	gw_bot = MagicMock()
	gw_cog = Giveaway(gw_bot)

	async def gw_work() -> None:
		observed.append(("giveaway", current_api_actor()))

	with api_actor(USER_ID):
		bt_cog.schedule_reconcile(GUILD_ID)
		rr_cog._schedule_reconcile(GUILD_ID)
		sb_cog._schedule_edit(
			GUILD_ID,
			StarredMessage(
				message_id=10,
				channel_id=CHANNEL_ID,
				author_id=1,
				emoji="⭐",
				count=3,
				entries=[StarboardEntry(board="star", message_id=10)],
			),
		)
		gw_cog._spawn(gw_work())
		await asyncio.gather(*bt_cog._background, *rr_cog._background, *sb_cog._background, *gw_cog._background)
		assert current_api_actor() == USER_ID

	assert observed == [
		("bear_trap", None),
		("reaction_roles", None),
		("starboard", None),
		("giveaway", None),
	]
	assert current_api_actor() is None


async def test_games_on_timeout_clears_inherited_actor() -> None:
	seen: list[int | None] = []

	async def record_add_money(*args: Any, **kwargs: Any) -> Balance:
		seen.append(current_api_actor())
		return Balance(cash=100)

	bot = MagicMock()
	bot.api.economy.add_money = AsyncMock(side_effect=record_add_money)

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.author = _make_member(USER_ID)
	opponent = _make_member(OTHER_USER_ID)

	bj = BlackjackView(bot, ctx, [], [("10", "♠"), ("9", "♥")], [("7", "♦"), ("J", "♣")], 50, "Hit", "Stand")
	rps = RpsChallengeView(
		bot, GUILD_ID, ctx.author, opponent, 50, {"rock": "R", "paper": "P", "scissors": "S", "decline": "D"}
	)
	ttt = TicTacToeView(bot, GUILD_ID, ctx.author, opponent, 50)

	with api_actor(USER_ID):
		await asyncio.gather(
			asyncio.create_task(bj.on_timeout()),
			asyncio.create_task(rps.on_timeout()),
			asyncio.create_task(ttt.on_timeout()),
		)
		assert current_api_actor() == USER_ID

	assert seen == [None, None, None]
	assert current_api_actor() is None


async def test_suggestion_vote_button_sets_actor() -> None:
	seen: list[int | None] = []
	bot = MagicMock(spec=Bot)
	bot.debug = False
	bot.locale_cache = None
	bot.config = MagicMock()
	bot.config.emojis = {}
	bot.settings = GuildSettings(MagicMock())
	bot.custom_response = CustomResponse(bot)

	async def fake_vote(*args: Any) -> Any:
		seen.append(current_api_actor())
		return None

	bot.api = MagicMock()
	bot.api.suggestions.vote = AsyncMock(side_effect=fake_vote)
	cog = Suggestions(bot)
	bot.get_cog.return_value = cog

	interaction = _make_interaction(bot, USER_ID)
	await SuggestionVoteButton(1, Vote.UP).callback(interaction)

	assert seen == [USER_ID]
	assert current_api_actor() is None


async def test_giveaway_buttons_set_actor() -> None:
	seen: list[tuple[str, int | None]] = []
	bot = MagicMock(spec=Bot)
	bot.debug = False
	bot.locale_cache = None
	bot.custom_response = CustomResponse(bot)

	now = datetime.datetime.now(tz=datetime.UTC)
	record = GiveawayRecord(
		id=7,
		guild_id=GUILD_ID,
		channel_id=CHANNEL_ID,
		message_id=999,
		host_id=1,
		prize="Nitro",
		winner_count=1,
		created_at=now,
		ends_at=now + datetime.timedelta(hours=1),
		status="active",
	)

	async def fake_enter(*args: Any) -> bool:
		seen.append(("enter", current_api_actor()))
		return True

	async def fake_leave(*args: Any) -> bool:
		seen.append(("leave", current_api_actor()))
		return True

	bot.api = MagicMock()
	bot.api.giveaways.get = AsyncMock(return_value=record)
	bot.api.giveaways.entry = AsyncMock(return_value=GiveawayEntry(entered=False, messages=0))
	bot.api.giveaways.enter = AsyncMock(side_effect=fake_enter)
	bot.api.giveaways.leave = AsyncMock(side_effect=fake_leave)

	cog = Giveaway(bot)
	bot.get_cog.return_value = cog

	guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	guild.preferred_locale = discord.Locale.american_english
	join_ix = _make_interaction(bot, USER_ID, guild=guild)
	leave_ix = _make_interaction(bot, OTHER_USER_ID, guild=guild)

	await GiveawayJoinButton(7).callback(join_ix)
	await GiveawayLeaveButton(7).callback(leave_ix)

	assert seen == [("enter", USER_ID), ("leave", OTHER_USER_ID)]
	assert current_api_actor() is None


async def test_ticket_modal_and_buttons_set_actor_and_channel_delete_stays_none() -> None:
	seen: list[tuple[str, int | None]] = []
	bot = MagicMock(spec=Bot)
	bot.settings = GuildSettings(MagicMock())
	bot.custom_response = MagicMock()
	bot.custom_response.get_message = AsyncMock(return_value="ok")
	bot.custom_response.merge_views = CustomResponse.merge_views
	bot.fetch_user = AsyncMock(return_value=None)

	ticket_row = TicketRecord(
		id=12,
		guild_id=GUILD_ID,
		channel_id=CHANNEL_ID,
		user_id=USER_ID,
		title="Help",
		description="Details",
		created_at=datetime.datetime.now(tz=datetime.UTC),
	)

	async def fake_open(*args: Any) -> TicketRecord:
		seen.append(("open", current_api_actor()))
		return ticket_row

	async def fake_archive(*args: Any) -> None:
		seen.append(("archive", current_api_actor()))

	async def fake_reopen(*args: Any) -> None:
		seen.append(("reopen", current_api_actor()))

	async def fake_close(*args: Any) -> None:
		seen.append(("close", current_api_actor()))

	async def fake_channel_deleted(*args: Any) -> None:
		seen.append(("channel_deleted", current_api_actor()))

	async def fake_in_channel(*args: Any) -> TicketRecord:
		seen.append(("in_channel", current_api_actor()))
		return ticket_row

	bot.api = MagicMock()
	bot.api.tickets.config = AsyncMock(return_value=TicketConfig(enabled=True, category_id=55, dm_transcript=False))
	bot.api.tickets.open_count = AsyncMock(return_value=0)
	bot.api.tickets.open = AsyncMock(side_effect=fake_open)
	bot.api.tickets.in_channel = AsyncMock(side_effect=fake_in_channel)
	bot.api.tickets.archive = AsyncMock(side_effect=fake_archive)
	bot.api.tickets.reopen = AsyncMock(side_effect=fake_reopen)
	bot.api.tickets.close = AsyncMock(side_effect=fake_close)
	bot.api.tickets.channel_deleted = AsyncMock(side_effect=fake_channel_deleted)

	cog = Ticket(bot)
	bot.get_cog.return_value = cog

	guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	guild.default_role = MagicMock(spec=discord.Role)
	guild.me = _make_member(999999)
	category = MagicMock(spec=discord.CategoryChannel, id=55)
	channel = MagicMock(spec=discord.TextChannel, id=CHANNEL_ID)
	channel.name = "ticket-tester"
	channel.send = AsyncMock()
	channel.set_permissions = AsyncMock()
	channel.delete = AsyncMock()
	guild.get_channel.return_value = category
	guild.create_text_channel = AsyncMock(return_value=channel)
	guild.get_member.return_value = _make_member(USER_ID)

	modal = TicketModal(cog)
	modal.topic._value = "Billing"
	modal.description._value = "Need assistance with billing."
	await modal.on_submit(_make_interaction(bot, USER_ID, guild=guild, channel=channel))

	active_view = ActiveTicketControlsView()
	archived_view = ArchivedTicketControlsView()
	await active_view.archive_btn.callback(_make_interaction(bot, OTHER_USER_ID, guild=guild, channel=channel))
	await archived_view.reopen_btn.callback(_make_interaction(bot, USER_ID, guild=guild, channel=channel))
	with patch("chat_exporter.export", AsyncMock(return_value="<html>t</html>")):
		await active_view.save_btn.callback(_make_interaction(bot, USER_ID, guild=guild, channel=channel))
		await archived_view.save_btn.callback(_make_interaction(bot, OTHER_USER_ID, guild=guild, channel=channel))
		await active_view.close_btn.callback(_make_interaction(bot, OTHER_USER_ID, guild=guild, channel=channel))
		await archived_view.close_btn.callback(_make_interaction(bot, USER_ID, guild=guild, channel=channel))

	await cog.on_guild_channel_delete(channel)

	assert seen == [
		("open", USER_ID),
		("in_channel", OTHER_USER_ID),
		("archive", OTHER_USER_ID),
		("in_channel", USER_ID),
		("reopen", USER_ID),
		("in_channel", USER_ID),
		("in_channel", OTHER_USER_ID),
		("in_channel", OTHER_USER_ID),
		("close", OTHER_USER_ID),
		("in_channel", USER_ID),
		("close", USER_ID),
		("channel_deleted", None),
	]
	assert current_api_actor() is None


async def test_games_button_callbacks_set_actor() -> None:
	seen: list[tuple[str, int | None]] = []

	async def record_add(guild_id: int, user_id: int, amount: int) -> Balance:
		seen.append(("add", current_api_actor()))
		return Balance(cash=amount)

	async def record_remove(guild_id: int, user_id: int, amount: int) -> Balance:
		seen.append(("remove", current_api_actor()))
		return Balance(cash=0)

	bot = MagicMock()
	bot.api.economy.add_money = AsyncMock(side_effect=record_add)
	bot.api.economy.remove_money = AsyncMock(side_effect=record_remove)
	bot.custom_response.get_message = AsyncMock(return_value="ok")

	p1 = _make_member(USER_ID, name="p1")
	p2 = _make_member(OTHER_USER_ID, name="p2")

	ctx = MagicMock()
	ctx.guild = MagicMock(spec=discord.Guild, id=GUILD_ID)
	ctx.author = p1

	bj = BlackjackView(bot, ctx, [], [("10", "♠"), ("K", "♥")], [("9", "♦"), ("8", "♣")], 50, "Hit", "Stand")
	await bj._stand(_make_interaction(bot, USER_ID))

	bj_hit = BlackjackView(
		bot, ctx, [("Q", "♣")], [("10", "♠"), ("5", "♥")], [("9", "♦"), ("8", "♣")], 50, "Hit", "Stand"
	)
	await bj_hit._hit(_make_interaction(bot, USER_ID))

	rps = RpsChallengeView(
		bot, GUILD_ID, p1, p2, 25, {"rock": "Rock", "paper": "Paper", "scissors": "Scissors", "decline": "Decline"}
	)
	rock_btn = next(b for b in rps.walk_children() if isinstance(b, discord.ui.Button) and b.label == "Rock")
	paper_btn = next(b for b in rps.walk_children() if isinstance(b, discord.ui.Button) and b.label == "Paper")
	await rock_btn.callback(_make_interaction(bot, p1.id))
	await paper_btn.callback(_make_interaction(bot, p2.id))

	rps_decline = RpsChallengeView(
		bot, GUILD_ID, p1, p2, 25, {"rock": "Rock", "paper": "Paper", "scissors": "Scissors", "decline": "Decline"}
	)
	await rps_decline._decline(_make_interaction(bot, p2.id))

	ttt = TicTacToeView(bot, GUILD_ID, p1, p2, 30)
	ttt.board = ["X", "O", "X", "O", "O", None, "X", None, None]
	ttt.turn = "O"
	move_btn = ttt._buttons[7]
	await move_btn.callback(_make_interaction(bot, p2.id))

	assert seen == [
		("add", USER_ID),
		("remove", OTHER_USER_ID),
		("add", OTHER_USER_ID),
		("add", OTHER_USER_ID),
		("remove", OTHER_USER_ID),
		("add", OTHER_USER_ID),
	]
	assert current_api_actor() is None
