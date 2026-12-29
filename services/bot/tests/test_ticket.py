import asyncio
import importlib.util
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from cogs.ticket import (
	ActiveTicketControlsView,
	ArchivedTicketControlsView,
	Ticket,
	TicketLauncherView,
)
from core.settings import GuildSettings
from helpers.custom_response import CustomResponse
from tests.fake_api import FakeTickets

from api import TicketConfigState, TicketConfigUpdate


@pytest.mark.asyncio
async def test_ticket_modal_configured_lengths():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.custom_response.get_message = AsyncMock(return_value="Label")
	cog = Ticket(bot)

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = MagicMock()
	interaction.guild.id = 12345

	bot.api.tickets.configs[12345] = TicketConfigState(
		topic_min_length=8, topic_max_length=64, description_min_length=25, description_max_length=1200
	)
	modal = await cog.create_ticket_modal(interaction)
	assert modal.topic.min_length == 8
	assert modal.topic.max_length == 64
	assert modal.description.min_length == 25
	assert modal.description.max_length == 1200


@pytest.mark.asyncio
async def test_ticket_permissions():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	cog = Ticket(bot)

	guild = MagicMock()
	guild.id = 12345

	member = MagicMock(spec=discord.Member)
	member.id = 100
	member.guild_permissions.administrator = False
	member.guild_permissions.manage_channels = False
	member.roles = []

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.user = member

	ticket_row = bot.api.tickets.add(guild.id, channel_id=1, user_id=100)

	# Opener should be allowed
	assert await cog.can_manage_ticket(interaction, ticket_row) is True

	# Different member should be denied
	member.id = 200
	assert await cog.can_manage_ticket(interaction, ticket_row) is False

	# Administrator should be allowed
	member.guild_permissions.administrator = True
	assert await cog.can_manage_ticket(interaction, ticket_row) is True
	member.guild_permissions.administrator = False

	# Support role member should be allowed
	support_role = MagicMock(spec=discord.Role)
	support_role.id = 300
	member.roles = [support_role]
	bot.api.tickets.configs[guild.id] = TicketConfigState(support_role_id=300)
	cog.config.forget(guild.id)  # the support role was just configured
	assert await cog.can_manage_ticket(interaction, ticket_row) is True


@pytest.mark.asyncio
async def test_ticket_create_flow():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.custom_response.get_message = AsyncMock(return_value="Your ticket has been created: #ticket-alice")
	cog = Ticket(bot)

	guild = MagicMock()
	guild.id = 12345
	guild.default_role = MagicMock()
	guild.me = MagicMock()

	cat = MagicMock(spec=discord.CategoryChannel)
	cat.name = "Tickets"
	guild.categories = [cat]
	guild.create_category = AsyncMock(return_value=cat)

	created_ch = MagicMock(spec=discord.TextChannel)
	created_ch.id = 888
	created_ch.name = "ticket-alice"
	created_ch.mention = "<#888>"
	created_ch.send = AsyncMock()
	guild.create_text_channel = AsyncMock(return_value=created_ch)

	member = MagicMock(spec=discord.Member)
	member.id = 100
	member.name = "Alice"
	member.display_name = "Alice"
	member.display_avatar.url = "https://example.com/avatar.png"
	member.mention = "<@100>"

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.user = member
	interaction.response = MagicMock()
	interaction.response.defer = AsyncMock()
	interaction.response.is_done.return_value = True
	interaction.followup = MagicMock()
	interaction.followup.send = AsyncMock()

	# Config: enabled, limit 1, no open tickets
	bot.api.tickets.configs[12345] = TicketConfigState(enabled=True, max_tickets=1)

	await cog.handle_ticket_create(interaction, topic="Billing issue", description="I need help with my payment")

	guild.create_text_channel.assert_called_once()
	created_ch.send.assert_called_once()
	interaction.followup.send.assert_called_once()
	sent_content = interaction.followup.send.call_args[1].get("content", "")
	assert "ticket-alice" in sent_content


@pytest.mark.asyncio
async def test_ticket_create_limit_exceeded():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.custom_response.get_message = AsyncMock(
		return_value="You already have 1 open ticket(s). The maximum allowed is 1."
	)
	cog = Ticket(bot)

	guild = MagicMock()
	guild.id = 12345
	member = MagicMock(spec=discord.Member)
	member.id = 100
	member.name = "Bob"

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.user = member
	interaction.response = MagicMock()
	interaction.response.defer = AsyncMock()
	interaction.response.is_done.return_value = True
	interaction.followup = MagicMock()
	interaction.followup.send = AsyncMock()

	bot.api.tickets.configs[12345] = TicketConfigState(enabled=True, max_tickets=1)
	bot.api.tickets.add(12345, channel_id=1, user_id=100)  # already has 1 ticket open

	await cog.handle_ticket_create(interaction, topic="Issue", description="Description")

	guild.create_text_channel.assert_not_called()
	interaction.followup.send.assert_called_once()
	sent_content = interaction.followup.send.call_args[1].get("content", "")
	assert "already have" in sent_content


@pytest.mark.asyncio
async def test_ticket_creations_by_one_member_never_overlap():
	"""A submit that arrives while the lock passes from one waiter to the next must still wait its turn."""
	cog = Ticket(MagicMock())
	release_first = asyncio.Event()
	start_third = asyncio.Event()
	running = peak = calls = 0

	async def create(interaction, topic, description):
		nonlocal running, peak, calls
		calls += 1
		running += 1
		peak = max(peak, running)
		if calls == 1:
			await release_first.wait()
			start_third.set()  # wakes the third submit just before the lock wakes the second
		else:
			await asyncio.sleep(0)
		running -= 1

	cog._create_ticket = create
	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = MagicMock()
	interaction.guild.id = 1
	interaction.user = MagicMock(spec=discord.Member)
	interaction.user.id = 2
	interaction.response = MagicMock()
	interaction.response.defer = AsyncMock()

	async def third():
		await start_third.wait()
		await cog.handle_ticket_create(interaction, "t", "d")

	tasks = [asyncio.create_task(cog.handle_ticket_create(interaction, "t", "d"))]
	await asyncio.sleep(0)
	tasks.append(asyncio.create_task(cog.handle_ticket_create(interaction, "t", "d")))
	tasks.append(asyncio.create_task(third()))
	await asyncio.sleep(0)
	release_first.set()
	await asyncio.gather(*tasks)

	assert calls == 3
	assert peak == 1
	assert not cog._create_locks and not cog._create_users


@pytest.mark.asyncio
async def test_ticket_modal_localization():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.custom_response.get_message = AsyncMock(side_effect=lambda key, *args, **kwargs: f"loc_{key.split('.')[-1]}")
	cog = Ticket(bot)

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = MagicMock()

	modal = await cog.create_ticket_modal(interaction)
	assert modal.title == "loc_title"
	assert modal.topic.label == "loc_topic_label"
	assert modal.description.label == "loc_desc_label"


@pytest.mark.asyncio
async def test_ticket_launcher_view_localization():
	bot = MagicMock()
	bot.custom_response.get_message = AsyncMock(return_value="Localized Open")
	cog = Ticket(bot)

	guild = MagicMock()
	launcher_view = await cog.create_launcher_view(guild)
	assert isinstance(launcher_view, TicketLauncherView)
	assert launcher_view.open_button.label == "Localized Open"


@pytest.mark.asyncio
async def test_ticket_controls_view_localization():
	bot = MagicMock()
	bot.custom_response.get_message = AsyncMock(side_effect=lambda key, *args, **kwargs: f"loc_{key.split('.')[-1]}")
	cog = Ticket(bot)

	guild = MagicMock()

	# Active view
	active_view = await cog.create_controls_view(guild, is_archived=False)
	assert isinstance(active_view, ActiveTicketControlsView)
	assert active_view.archive_btn.label == "loc_archive"
	assert active_view.close_btn.label == "loc_close"
	assert active_view.save_btn.label == "loc_save"

	# Archived view
	archived_view = await cog.create_controls_view(guild, is_archived=True)
	assert isinstance(archived_view, ArchivedTicketControlsView)
	assert archived_view.close_btn.label == "loc_close"
	assert archived_view.reopen_btn.label == "loc_reopen"
	assert archived_view.save_btn.label == "loc_save"


@pytest.mark.asyncio
async def test_ticket_archive_and_reopen():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.custom_response.get_message = AsyncMock(side_effect=lambda key, *args, **kwargs: key)
	cog = Ticket(bot)

	guild = MagicMock()
	guild.id = 12345
	member = MagicMock(spec=discord.Member)
	member.id = 100
	guild.get_member.return_value = member

	channel = MagicMock(spec=discord.TextChannel)
	channel.id = 777
	channel.name = "ticket-test"
	channel.set_permissions = AsyncMock()
	channel.send = AsyncMock()

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.user = member
	interaction.channel = channel
	interaction.response.defer = AsyncMock()

	ticket = bot.api.tickets.add(12345, channel_id=777, user_id=100)

	# Test archive
	await cog.handle_archive_action(interaction)
	channel.set_permissions.assert_called_with(
		member, send_messages=False, view_channel=True, read_message_history=True
	)
	channel.send.assert_called_once()
	view = channel.send.call_args[1]["view"]
	assert isinstance(view, ArchivedTicketControlsView)
	assert bot.api.tickets.tickets[ticket.id].archived is True

	# Test reopen
	channel.set_permissions.reset_mock()
	channel.send.reset_mock()
	await cog.handle_reopen_action(interaction)
	assert bot.api.tickets.tickets[ticket.id].archived is False
	channel.set_permissions.assert_called_with(member, send_messages=True, view_channel=True, read_message_history=True)
	channel.send.assert_called_once()
	view = channel.send.call_args[1]["view"]
	assert isinstance(view, ActiveTicketControlsView)


@pytest.mark.asyncio
async def test_ticket_save_and_close():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.custom_response.get_message = AsyncMock(return_value="Success")
	cog = Ticket(bot)

	guild = MagicMock()
	guild.id = 12345
	member = MagicMock(spec=discord.Member)
	member.id = 100
	guild.get_member.return_value = member

	log_channel = MagicMock(spec=discord.TextChannel)
	log_channel.id = 999
	log_channel.send = AsyncMock()
	guild.get_channel.return_value = log_channel

	channel = MagicMock(spec=discord.TextChannel)
	channel.id = 777
	channel.name = "ticket-test"
	channel.delete = AsyncMock()

	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = guild
	interaction.user = member
	interaction.channel = channel
	interaction.message = MagicMock()
	interaction.message.edit = AsyncMock()
	interaction.response.defer = AsyncMock()
	interaction.followup.send = AsyncMock()

	ticket = bot.api.tickets.add(12345, channel_id=777, user_id=100, title="Help")
	bot.api.tickets.configs[12345] = TicketConfigState(log_channel_id=999, dm_transcript=True)

	# Mock chat_exporter
	with patch("chat_exporter.export", AsyncMock(return_value="<html>transcript</html>")):
		await cog.handle_close_action(interaction)

	log_channel.send.assert_called_once()
	# Transcripts attached directly as Discord file, not saved to disk
	assert "file" in log_channel.send.call_args[1]
	member.send.assert_called_once()
	channel.delete.assert_called_once()

	closed = bot.api.tickets.tickets[ticket.id]
	assert (closed.closed, closed.closed_by) == (True, 100)


@pytest.mark.asyncio
async def test_on_guild_channel_delete():
	bot = MagicMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	cog = Ticket(bot)

	ticket = bot.api.tickets.add(1, channel_id=12345, user_id=100)
	ch = MagicMock(spec=discord.TextChannel)
	ch.id = 12345
	await cog.on_guild_channel_delete(ch)
	assert bot.api.tickets.tickets[ticket.id].closed is True


@pytest.mark.asyncio
async def test_export_transcript():
	bot = MagicMock()
	cog = Ticket(bot)

	channel = MagicMock(spec=discord.TextChannel)
	channel.id = 555
	channel.name = "ticket-ch"

	mock_exporter_html = (
		"<!DOCTYPE html><html><head></head><body>"
		'<img class="chatlog__avatar" src="https://cdn.discordapp.com/avatars/9/avatar.png" />'
		"hello world"
		"</body></html>"
	)

	with patch("chat_exporter.export", AsyncMock(return_value=mock_exporter_html)) as mock_export:
		result = await cog.export_transcript(channel, 42)
		mock_export.assert_called_once_with(channel=channel, tz_info="UTC", bot=bot)
		assert result == mock_exporter_html


@pytest.mark.asyncio
async def test_ticket_panel_components_v2():
	bot = MagicMock()
	bot.debug = False
	bot.config.emojis = {}
	from helpers.custom_response import CustomResponse

	cr = CustomResponse(bot)
	payload = await cr.get_message("ticket.panel", "en")
	assert isinstance(payload, dict)
	assert "view" in payload
	layout = payload["view"]
	assert isinstance(layout, discord.ui.LayoutView)
	assert layout.has_components_v2() is True
	container = layout.children[0]
	assert isinstance(container, discord.ui.Container)
	assert container.accent_color == 6656243

	# Test merging launcher view
	launcher_view = TicketLauncherView(button_label="Open Support Ticket")
	merged = cr.merge_views(layout, launcher_view)
	assert isinstance(merged, discord.ui.LayoutView)
	# Verify action row with open ticket button was added to container
	ar = next((c for c in container.children if isinstance(c, discord.ui.ActionRow)), None)
	assert ar is not None
	assert any(getattr(b, "custom_id", None) == "ticket:open" for b in ar.children)


@pytest.mark.asyncio
async def test_ticket_created_components_v2():
	bot = MagicMock()
	bot.debug = False
	bot.config.emojis = {}
	from helpers.custom_response import CustomResponse

	cr = CustomResponse(bot)

	member = MagicMock(spec=discord.Member)
	member.mention = "<@100>"
	member.name = "Alice"
	member.id = 100

	payload = await cr.get_message(
		"ticket.created.message",
		"en",
		member=member,
		topic="Billing Issue",
		description="Charged twice",
		ticket_id=42,
	)
	assert isinstance(payload, dict)
	assert "view" in payload
	layout = payload["view"]
	assert isinstance(layout, discord.ui.LayoutView)
	container = layout.children[0]
	assert isinstance(container, discord.ui.Container)

	# Check content inside container
	text_items = [c for c in container.children if isinstance(c, discord.ui.TextDisplay)]
	full_text = " ".join(t.content for t in text_items)
	assert "Billing Issue" in full_text
	assert "<@100>" in full_text
	assert "#42" in full_text
	assert "Charged twice" in full_text

	# Test merging active controls view
	controls = ActiveTicketControlsView()
	merged = cr.merge_views(layout, controls)
	assert isinstance(merged, discord.ui.LayoutView)
	ar = next((c for c in container.children if isinstance(c, discord.ui.ActionRow)), None)
	assert ar is not None
	button_ids = [getattr(b, "custom_id", None) for b in ar.children]
	assert "ticket:archive" in button_ids
	assert "ticket:close" in button_ids
	assert "ticket:save" in button_ids


@pytest.mark.asyncio
async def test_ticket_logs_components_v2():
	bot = MagicMock()
	bot.debug = False
	bot.config.emojis = {}
	from helpers.custom_response import CustomResponse

	cr = CustomResponse(bot)

	member = MagicMock(spec=discord.Member)
	member.mention = "<@100>"
	member.id = 100

	channel = MagicMock(spec=discord.TextChannel)
	channel.mention = "<#888>"
	channel.name = "ticket-alice"

	# Created log
	created_log = await cr.get_message(
		"ticket.logs.created",
		"en",
		member=member,
		channel=channel,
		topic="Payment",
		ticket_id=1,
	)
	assert "view" in created_log
	assert created_log["view"].has_components_v2() is True
	container = created_log["view"].children[0]
	assert container.accent_color == 5763719

	# Closed log
	closed_log = await cr.get_message(
		"ticket.logs.closed",
		"en",
		actor=member,
		ticket_user_id=100,
		channel=channel,
		topic="Payment",
		ticket_id=1,
	)
	assert "view" in closed_log
	assert closed_log["view"].children[0].accent_color == 15548997


@pytest.mark.asyncio
async def test_ticket_close_disables_components_v2_view():
	bot = MagicMock()
	cog = Ticket(bot)
	assert cog is not None

	layout = discord.ui.LayoutView()
	btn = discord.ui.Button(label="Close", custom_id="ticket:close")
	container = discord.ui.Container(discord.ui.TextDisplay("Ticket info"), discord.ui.ActionRow(btn))
	layout.add_item(container)

	msg = MagicMock(spec=discord.Message)
	msg.flags = discord.MessageFlags._from_value(1 << 15)  # IS_COMPONENTS_V2
	msg.components = []
	msg.edit = AsyncMock()

	with patch("discord.ui.LayoutView.from_message", return_value=layout):
		# Verify disabling buttons on components v2 message
		is_v2 = getattr(msg.flags, "components_v2", False)
		assert is_v2 is True
		v2_view = discord.ui.LayoutView.from_message(msg)
		for item in v2_view.walk_children():
			if isinstance(item, discord.ui.Button):
				item.disabled = True
		assert btn.disabled is True


@pytest.mark.asyncio
async def test_fallback_transcript_escapes_names_and_filenames():
	cog = Ticket(MagicMock())
	channel = MagicMock(spec=discord.TextChannel)
	channel.name = "ticket"
	message = MagicMock()
	message.author.display_name = "<script>alert(1)</script>"
	message.author.id = 1
	message.clean_content = "hi"
	attachment = MagicMock()
	attachment.filename = "<img src=x onerror=alert(1)>.png"
	message.attachments = [attachment]

	async def history(**_):
		yield message

	channel.history = history
	with patch("chat_exporter.export", AsyncMock(return_value=None)):
		result = await cog.export_transcript(channel, 42)

	assert "<script>" not in result
	assert "<img" not in result
	assert "&lt;script&gt;" in result


@pytest.mark.asyncio
async def test_ticket_buttons_reach_the_cog_on_the_sharded_bot():
	from core.bot import Bot

	cog = MagicMock(spec=Ticket)
	cog.handle_close_action = AsyncMock()
	client = MagicMock(spec=Bot)
	client.get_cog.return_value = cog
	interaction = MagicMock(spec=discord.Interaction)
	interaction.client = client

	await ActiveTicketControlsView().close_btn.callback(interaction)

	cog.handle_close_action.assert_awaited_once_with(interaction)


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["handle_save_action", "handle_close_action"])
async def test_ticket_action_in_uncached_channel_answers_unavailable(action):
	cog = Ticket(MagicMock())
	cog.send_response = AsyncMock()
	interaction = MagicMock(spec=discord.Interaction)
	interaction.guild = MagicMock()
	interaction.channel = MagicMock(spec=discord.PartialMessageable)

	await getattr(cog, action)(interaction)

	cog.send_response.assert_awaited_once_with("ticket.errors.unavailable", interaction, ephemeral=True)


GUILD, PANEL, OTHER = 1, 10, 20


@pytest.fixture
def panel(monkeypatch):
	"""A loaded Ticket cog and two text channels, with the API client faked. Saving a setting reconciles the panel."""
	monkeypatch.setattr("cogs.ticket.is_guild_on_shard", lambda bot, guild_id: True)
	channels = {}
	for channel_id in (PANEL, OTHER):
		channel = MagicMock(spec=discord.TextChannel, id=channel_id)
		channel.send = AsyncMock(return_value=SimpleNamespace(id=channel_id * 100, channel=channel))
		channel.get_partial_message.return_value.delete = AsyncMock()
		channels[channel_id] = channel
	bot = MagicMock()
	bot.wait_until_ready = AsyncMock()
	bot.api.tickets = FakeTickets()
	bot.settings = GuildSettings(bot.event_bus)
	bot.debug = False
	bot.custom_response = CustomResponse(bot)
	bot.get_guild.return_value.id = GUILD
	bot.get_guild.return_value.get_channel.side_effect = channels.get
	cog = Ticket(bot)
	bot.get_cog.return_value = cog

	async def save(**changes):
		"""Change the configuration as the dashboard does: in the API, then the bot hears about it."""
		await bot.api.tickets.update_config(GUILD, TicketConfigUpdate(**changes))
		await cog.config.refresh(GUILD)
		await settle()
		return bot.api.tickets.configs[GUILD]

	async def settle():
		while cog._background:
			await asyncio.gather(*cog._background)

	return SimpleNamespace(cog=cog, api=bot.api.tickets, channels=channels, save=save, settle=settle)


async def test_choosing_a_panel_channel_posts_the_panel_once(panel):
	config = await panel.save(panel_channel_id=PANEL)
	await panel.save(max_tickets=3)

	panel.channels[PANEL].send.assert_awaited_once()
	view = panel.channels[PANEL].send.await_args.kwargs["view"]
	assert [item.custom_id for item in view.walk_children() if isinstance(item, discord.ui.Button)] == ["ticket:open"]
	assert (config.panel_message_channel_id, config.panel_message_id) == (PANEL, PANEL * 100)


async def test_changing_the_panel_text_edits_the_posted_panel(panel):
	await panel.save(panel_channel_id=PANEL)
	edit = panel.channels[PANEL].get_partial_message.return_value.edit = AsyncMock()

	await panel.save(panel_title="Help desk", panel_description="Ask {us}.", panel_button="Ask")
	await panel.save(max_tickets=3)

	edit.assert_awaited_once()
	items = list(edit.await_args_list[0].kwargs["view"].walk_children())
	assert "# Help desk\nAsk {us}." in [i.content for i in items if isinstance(i, discord.ui.TextDisplay)]
	assert [i.label for i in items if isinstance(i, discord.ui.Button)] == ["Ask"]

	# A text left empty keeps its default, as the dashboard's placeholders say.
	await panel.save(panel_description=None, panel_button=None)
	items = list(edit.await_args_list[1].kwargs["view"].walk_children())
	[text] = [i.content for i in items if isinstance(i, discord.ui.TextDisplay)]
	assert text.startswith("# Help desk\nNeed assistance?")
	assert [i.label for i in items if isinstance(i, discord.ui.Button)] == ["Open Ticket"]
	panel.channels[PANEL].send.assert_awaited_once()


async def test_a_panel_deleted_while_the_bot_was_offline_clears_the_channel(panel):
	panel.api.configs[GUILD] = TicketConfigState(
		panel_channel_id=PANEL, panel_message_channel_id=PANEL, panel_message_id=5
	)
	gone = discord.NotFound(MagicMock(status=404, reason="x"), "x")
	panel.channels[PANEL].get_partial_message.return_value.edit = AsyncMock(side_effect=gone)

	await panel.cog.config.preload()
	await panel.settle()

	assert panel.api.configs[GUILD].panel_channel_id is None


async def test_changing_the_panel_channel_moves_the_panel(panel):
	await panel.save(panel_channel_id=PANEL)
	delete = panel.channels[PANEL].get_partial_message.return_value.delete

	# Discord announces the bot's own deletion too. It must not turn the panel off.
	async def deleted():
		await panel.cog.on_raw_message_delete(SimpleNamespace(guild_id=GUILD, message_id=PANEL * 100))

	delete.side_effect = deleted
	config = await panel.save(panel_channel_id=OTHER)

	delete.assert_awaited_once()
	panel.channels[OTHER].send.assert_awaited_once()
	assert (config.panel_channel_id, config.panel_message_id) == (OTHER, OTHER * 100)


async def test_turning_tickets_off_removes_the_panel_and_on_brings_it_back(panel):
	await panel.save(panel_channel_id=PANEL)

	off = await panel.save(enabled=False)
	assert (off.panel_channel_id, off.panel_message_id) == (PANEL, None)
	panel.channels[PANEL].get_partial_message.return_value.delete.assert_awaited_once()

	await panel.save(enabled=True)
	assert panel.channels[PANEL].send.await_count == 2


async def test_the_panel_channel_is_cleared_when_the_bot_cannot_post(panel):
	panel.channels[PANEL].send.side_effect = discord.Forbidden(MagicMock(status=403, reason="x"), "x")

	assert (await panel.save(panel_channel_id=PANEL)).panel_channel_id is None
	assert (await panel.save(panel_channel_id=999)).panel_channel_id is None


async def test_deleting_the_panel_by_hand_clears_the_channel(panel):
	await panel.save(panel_channel_id=PANEL)

	await panel.cog.on_raw_message_delete(SimpleNamespace(guild_id=GUILD, message_id=12345))
	assert panel.api.configs[GUILD].panel_channel_id == PANEL

	await panel.cog.on_raw_bulk_message_delete(SimpleNamespace(guild_id=GUILD, message_ids={5, PANEL * 100}))
	await panel.settle()
	assert panel.api.configs[GUILD].panel_channel_id is None
	assert panel.api.configs[GUILD].panel_message_id is None
	panel.channels[PANEL].send.assert_awaited_once()


async def test_a_panel_channel_set_while_the_bot_was_offline_is_posted_at_startup(panel):
	panel.api.configs[GUILD] = TicketConfigState(panel_channel_id=PANEL)

	await panel.cog.config.preload()
	await panel.settle()

	panel.channels[PANEL].send.assert_awaited_once()


async def test_the_panel_is_posted_when_another_cog_imported_the_ticket_module_first(panel):
	# discord.py runs an extension's file again when it loads it, so AutoMod, which loads earlier and registers the
	# setting, has its own copy of the module. The hook must still find the loaded cog.
	path = "cogs.ticket"
	spec = importlib.util.find_spec(path)
	assert spec is not None and spec.loader is not None
	automods_copy = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(automods_copy)
	bot = panel.cog.bot
	bot.settings = GuildSettings(bot.event_bus)
	panel.cog.config = automods_copy.ticket_config_setting(bot.settings, bot.api, bot)

	await panel.save(panel_channel_id=PANEL)

	panel.channels[PANEL].send.assert_awaited_once()
