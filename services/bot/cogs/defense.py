"""Server defense: antialt, whitelist, CAPTCHA verification (code/image/audio), and role-based auto-nicknames."""

from __future__ import annotations

import asyncio
import datetime
import io
import logging
import pathlib
import random
import re
import secrets
import shutil
import subprocess
import tempfile
import time
import wave
from collections import defaultdict
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any, Literal

import discord
from core.api import api_actor
from discord.ext import commands
from helpers.formatting import format_member_template
from helpers.scheduler import is_guild_on_shard
from PIL import Image, ImageDraw, ImageFont

from api import AUTONICK_SETTING, DEFENSE_SETTING, AutoNickConfig, ServerDefenseConfig, VerificationConfig

if TYPE_CHECKING:
	from core import Bot
	from core.api import ApiClient
	from core.settings import GuildSetting, GuildSettings

__all__ = (
	"Defense",
	"VerifyPanelButton",
	"autonick_setting",
	"defense_setting",
	"generate_code",
	"needs_verification_reconcile",
	"render_audio_captcha",
	"render_image_captcha",
)

logger = logging.getLogger(__name__)

_CAPTCHA_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CHALLENGE_TTL_SECONDS = 300.0
_LINUX_FONT = pathlib.Path("/usr/share/fonts/truetype/open-sans/OpenSans-VariableFont_wdth,wght.ttf")
_LOCAL_FONT = pathlib.Path("assets/fonts/OpenSans-VariableFont_wdth,wght.ttf")


def needs_verification_reconcile(cfg: ServerDefenseConfig) -> bool:
	"""Check whether the guild's verification panel message needs to be posted, moved, or deleted."""
	v = cfg.verification
	wanted = v.channel_id if v.enabled and v.channel_id is not None and v.role_id is not None else None
	if v.message_id is not None and (wanted is None or v.message_channel_id != wanted):
		return True
	return wanted is not None and v.message_id is None


def defense_setting(
	settings: GuildSettings, api: ApiClient, bot: Bot | None = None
) -> GuildSetting[ServerDefenseConfig]:
	"""Register a guild's server defense setting behind the API, preloaded so verification panels reconcile."""

	async def save(guild_id: int, value: ServerDefenseConfig) -> None:
		await api.defense.set(guild_id, value)

	async def load_all() -> dict[int, ServerDefenseConfig]:
		return {
			entry.guild_id: ServerDefenseConfig(
				antialt=entry.antialt,
				whitelist=entry.whitelist,
				verification=entry.verification,
			)
			for entry in await api.defense.all()
		}

	def on_change(guild_id: int, value: ServerDefenseConfig | None) -> None:
		if bot is None:
			return
		cog = bot.get_cog("Defense")
		if isinstance(cog, Defense) and value is not None and needs_verification_reconcile(value):
			cog.schedule_reconcile(guild_id)

	return settings.add_remote(DEFENSE_SETTING, api.defense.get, save, load_all=load_all, on_change=on_change)


def autonick_setting(settings: GuildSettings, api: ApiClient) -> GuildSetting[AutoNickConfig]:
	"""Register a guild's role-based auto-nickname setting behind the API."""

	async def save(guild_id: int, value: AutoNickConfig) -> None:
		await api.defense.set_autonick(guild_id, value)

	return settings.add_remote(AUTONICK_SETTING, api.defense.get_autonick, save)


def generate_code(length: int = 6) -> str:
	"""Generate an unambiguous alphanumeric CAPTCHA code."""
	return "".join(secrets.choice(_CAPTCHA_ALPHABET) for _ in range(length))


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
	path = _LINUX_FONT if _LINUX_FONT.exists() else _LOCAL_FONT
	if path.exists():
		try:
			return ImageFont.truetype(str(path), size)
		except OSError:
			pass
	return ImageFont.load_default()


def render_image_captcha(code: str) -> io.BytesIO:
	"""Render a distorted Pillow PNG image CAPTCHA."""
	width, height = 320, 110
	rng = random.Random(secrets.randbits(64))
	bg = (rng.randint(230, 248), rng.randint(230, 248), rng.randint(235, 250))
	image = Image.new("RGB", (width, height), bg)
	draw = ImageDraw.Draw(image)

	for _ in range(8):
		color = (rng.randint(120, 190), rng.randint(120, 190), rng.randint(120, 190))
		draw.line(
			(rng.randint(0, width), rng.randint(0, height), rng.randint(0, width), rng.randint(0, height)),
			fill=color,
			width=rng.randint(1, 3),
		)

	font = _load_font(44)
	step = (width - 40) // max(len(code), 1)
	for idx, ch in enumerate(code):
		char_img = Image.new("RGBA", (60, 70), (0, 0, 0, 0))
		char_draw = ImageDraw.Draw(char_img)
		fg = (rng.randint(20, 95), rng.randint(20, 95), rng.randint(20, 95), 255)
		char_draw.text((30, 35), ch, font=font, fill=fg, anchor="mm")
		rotated = char_img.rotate(rng.randint(-22, 22), expand=True, resample=Image.Resampling.BICUBIC)
		x = 18 + idx * step + rng.randint(-4, 4)
		y = 18 + rng.randint(-8, 12)
		image.paste(rotated, (x, y), rotated)

	for _ in range(180):
		draw.point(
			(rng.randint(0, width - 1), rng.randint(0, height - 1)),
			fill=(rng.randint(80, 180), rng.randint(80, 180), rng.randint(80, 180)),
		)

	buf = io.BytesIO()
	image.save(buf, format="PNG")
	buf.seek(0)
	return buf


def render_audio_captcha(code: str) -> io.BytesIO | None:
	"""Synthesize an offline WAV audio CAPTCHA with ``espeak-ng`` and light background noise.

	Returns ``None`` if ``espeak-ng`` is not installed in the current environment.
	"""
	binary = shutil.which("espeak-ng")
	if not binary:
		return None
	spoken = " . ".join(code)
	with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
		try:
			subprocess.run(
				[binary, "-s", "115", "-w", tmp.name, spoken],
				check=True,
				stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL,
				timeout=10,
			)
			with wave.open(tmp.name, "rb") as reader:
				params = reader.getparams()
				raw = bytearray(reader.readframes(reader.getnframes()))
		except (OSError, subprocess.SubprocessError, wave.Error):
			return None

	if params.sampwidth == 2:
		rng = random.Random(secrets.randbits(64))
		for i in range(0, len(raw) - 1, 2):
			sample = int.from_bytes(raw[i : i + 2], "little", signed=True)
			noisy = max(-32768, min(32767, sample + rng.randint(-260, 260)))
			raw[i : i + 2] = noisy.to_bytes(2, "little", signed=True)

	out = io.BytesIO()
	with wave.open(out, "wb") as writer:
		writer.setparams(params)
		writer.writeframes(bytes(raw))
	out.seek(0)
	return out


class VerifyCodeModal(discord.ui.Modal):
	"""Modal accepting the member's verification answer."""

	def __init__(self, cog: Defense, title: str, input_label: str, placeholder: str) -> None:
		super().__init__(title=title)
		self.cog = cog
		self.answer = discord.ui.TextInput(label=input_label, placeholder=placeholder, min_length=1, max_length=16)
		self.add_item(self.answer)

	async def on_submit(self, interaction: discord.Interaction) -> None:
		await self.cog.handle_verification_answer(interaction, str(self.answer.value))


class VerifySubmitView(discord.ui.LayoutView):
	"""Ephemeral Components V2 verification challenge with a button to open the answer modal."""

	def __init__(
		self,
		cog: Defense,
		prompt: str,
		button_label: str,
		*,
		media: discord.ui.MediaGallery | discord.ui.File | None = None,
	) -> None:
		super().__init__(timeout=_CHALLENGE_TTL_SECONDS)
		self.cog = cog
		btn = discord.ui.Button(label=button_label, style=discord.ButtonStyle.success)
		btn.callback = self._open_modal
		items: list[discord.ui.Item[Any]] = [discord.ui.TextDisplay(prompt)]
		if media is not None:
			items.append(media)
		items.append(discord.ui.ActionRow(btn))
		self.add_item(discord.ui.Container(*items))

	async def _open_modal(self, interaction: discord.Interaction) -> None:
		title = await self.cog._text("defense.verify.modal.title", interaction, "Verification")
		label = await self.cog._text("defense.verify.modal.label", interaction, "Verification code")
		placeholder = await self.cog._text("defense.verify.modal.placeholder", interaction, "Enter the code")
		await interaction.response.send_modal(VerifyCodeModal(self.cog, title, label, placeholder))


class VerifyPanelButton(
	discord.ui.DynamicItem[discord.ui.Button],
	template=r"verify:start",
):
	"""Persistent verification panel button surviving bot restarts."""

	def __init__(self, label: str = "Verify") -> None:
		super().__init__(discord.ui.Button(label=label, style=discord.ButtonStyle.success, custom_id="verify:start"))

	@classmethod
	async def from_custom_id(
		cls, interaction: discord.Interaction, item: discord.ui.Item[Any], match: re.Match[str]
	) -> VerifyPanelButton:
		label = item.label if isinstance(item, discord.ui.Button) and item.label else "Verify"
		return cls(label=label)

	async def callback(self, interaction: discord.Interaction) -> None:
		if isinstance(interaction.client, commands.Bot):
			cog = interaction.client.get_cog("Defense")
			if isinstance(cog, Defense):
				await cog.start_verification(interaction)


class Defense(commands.Cog, name="Defense"):
	"""Server defense (antialt, whitelist, verification) and role-based auto-nicknames."""

	def __init__(self, client: Bot) -> None:
		self.client = client
		self.defense: GuildSetting[ServerDefenseConfig] = defense_setting(client.settings, client.api, client)
		self.autonick: GuildSetting[AutoNickConfig] = autonick_setting(client.settings, client.api)
		self._challenges: dict[tuple[int, int], tuple[str, int, float]] = {}
		self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
		self._background: set[asyncio.Task[Any]] = set()

	async def cog_load(self) -> None:
		self.client.add_dynamic_items(VerifyPanelButton)
		for guild_id, cfg in self.defense.cache.items():
			if needs_verification_reconcile(cfg):
				self.schedule_reconcile(guild_id)

	async def cog_unload(self) -> None:
		self.client.remove_dynamic_items(VerifyPanelButton)
		for task in self._background:
			task.cancel()

	def _spawn(self, coro: Awaitable[Any]) -> None:
		async def runner() -> None:
			try:
				await coro
			except Exception:
				logger.exception("Defense background task failed")

		task = asyncio.create_task(runner())
		self._background.add(task)
		task.add_done_callback(self._background.discard)

	def schedule_reconcile(self, guild_id: int) -> None:
		"""Reconcile a guild's verification panel in the background if this instance handles its shard."""
		if is_guild_on_shard(self.client, guild_id):
			self._spawn(self.reconcile_verification(guild_id))

	async def reconcile_verification(self, guild_id: int, *, verify: bool = False) -> bool:
		"""Make the verification panel message match the guild's verification config."""
		await self.client.wait_until_ready()
		if not is_guild_on_shard(self.client, guild_id):
			return False
		guild = self.client.get_guild(guild_id)
		if guild is None:
			return False
		async with self._locks[guild_id]:
			cfg = await self.defense.get(guild_id)
			v = cfg.verification
			wanted = v.channel_id if v.enabled and v.channel_id is not None and v.role_id is not None else None
			if v.message_id is not None and (
				wanted is None
				or v.message_channel_id != wanted
				or (verify and not await self._message_exists(guild, v))
			):
				# Recorded before deleting, so `on_raw_message_delete` doesn't take it for a panel deleted by hand.
				cfg = await self.client.api.defense.set_verification_message(guild_id, None, None)
				self.defense.remember(guild_id, cfg)
				await self._delete_panel_message(guild, v)
				v = cfg.verification
			if wanted is None or v.message_id is not None:
				return True
			channel = guild.get_channel(wanted)
			if not isinstance(channel, discord.TextChannel):
				logger.warning(f"Disabling verification in {guild_id}: channel {wanted} is not a text channel")
				await self._disable_verification(guild_id, cfg)
				return False
			perms = channel.permissions_for(guild.me)
			if not (perms.view_channel and perms.send_messages):
				logger.warning(f"Disabling verification in {guild_id}: missing permissions in channel {wanted}")
				await self._disable_verification(guild_id, cfg)
				return False
			try:
				await self.post_verification_panel(guild, channel)
			except discord.HTTPException:
				logger.warning(f"Disabling verification in {guild_id}: failed to post panel in {wanted}", exc_info=True)
				await self._disable_verification(guild_id, cfg)
				return False
			return True

	async def _message_deleted(self, guild_id: int | None, message_ids: set[int]) -> None:
		"""Post the verification panel again if someone deleted it: without it, new members can't get in."""
		if guild_id is None:
			return
		async with self._locks[guild_id]:
			cfg = self.defense.cache.get(guild_id)
			message_id = cfg.verification.message_id if cfg else None
			if message_id is None or message_id not in message_ids:
				return
			if discord.utils.snowflake_time(message_id) > discord.utils.utcnow() - datetime.timedelta(minutes=1):
				# Another bot probably cleans the channel, and reposting would never end.
				logger.warning(
					f"The verification panel in {guild_id} was deleted right after it was posted; not reposting it"
				)
				return
			with api_actor(None):
				# The change hook posts a new one.
				self.defense.remember(
					guild_id, await self.client.api.defense.set_verification_message(guild_id, None, None)
				)

	@commands.Cog.listener()
	async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
		await self._message_deleted(payload.guild_id, {payload.message_id})

	@commands.Cog.listener()
	async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent) -> None:
		await self._message_deleted(payload.guild_id, payload.message_ids)

	async def _message_exists(self, guild: discord.Guild, vcfg: VerificationConfig) -> bool:
		channel = guild.get_channel(vcfg.message_channel_id or vcfg.channel_id or 0)
		if not isinstance(channel, discord.TextChannel) or vcfg.message_id is None:
			return False
		try:
			await channel.fetch_message(vcfg.message_id)
		except discord.NotFound:
			return False
		except discord.HTTPException:
			return True
		return True

	async def _delete_panel_message(self, guild: discord.Guild, vcfg: VerificationConfig) -> None:
		channel = guild.get_channel(vcfg.message_channel_id or vcfg.channel_id or 0)
		if isinstance(channel, discord.TextChannel) and vcfg.message_id is not None:
			try:
				await channel.get_partial_message(vcfg.message_id).delete()
			except discord.HTTPException:
				pass

	async def _disable_verification(self, guild_id: int, cfg: ServerDefenseConfig) -> None:
		disabled = cfg.model_copy(
			update={
				"verification": cfg.verification.model_copy(
					update={"enabled": False, "message_channel_id": None, "message_id": None}
				)
			}
		)
		await self.defense.set(guild_id, disabled)

	async def _text(self, key: str, target: Any, fallback: str, **kwargs: Any) -> str:
		raw = await self.client.custom_response.get_message(key, target, **kwargs)
		if isinstance(raw, dict):
			return str(raw.get("content") or fallback)
		return raw if isinstance(raw, str) else fallback

	async def _send_ephemeral(self, interaction: discord.Interaction, key: str, **kwargs: Any) -> None:
		msg = await self.client.custom_response.get_message(key, interaction, convert_embeds=True, **kwargs)
		content: str | None = None
		embeds: list[discord.Embed] = []
		if isinstance(msg, dict):
			raw_content = msg.get("content")
			content = str(raw_content) if raw_content is not None else None
			raw_embeds = msg.get("embeds")
			if isinstance(raw_embeds, list):
				embeds = raw_embeds
			elif isinstance(msg.get("embed"), discord.Embed):
				embeds = [msg["embed"]]
		else:
			content = str(msg)
		if interaction.response.is_done():
			await interaction.followup.send(content=content or "", embeds=embeds, ephemeral=True)
		else:
			await interaction.response.send_message(content=content, embeds=embeds, ephemeral=True)

	async def _apply_autonick(self, member: discord.Member) -> None:
		"""Apply the highest-position matching role auto-nickname rule to ``member``."""
		guild = member.guild
		if member.id == guild.owner_id or member.top_role >= guild.me.top_role:
			return
		cfg = await self.autonick.get(guild.id)
		if not cfg.rules:
			return
		rule_by_role = {rule.role_id: rule.template for rule in cfg.rules}
		matching_roles = [r for r in member.roles if r.id in rule_by_role]
		if not matching_roles:
			return
		highest = max(matching_roles, key=lambda r: r.position)
		template = rule_by_role[highest.id]
		formatted = format_member_template(template, member, role=highest, ignore_nickname=True)[:32]
		if not formatted or formatted == member.nick:
			return
		reason = await self._text("defense.autonick.reason", guild, "Auto-nickname rule")
		try:
			await member.edit(nick=formatted, reason=reason)
		except discord.HTTPException:
			logger.debug(f"Failed to update auto-nickname for {member.id} in guild {guild.id}")

	async def post_verification_panel(self, guild: discord.Guild, channel: discord.TextChannel) -> discord.Message:
		"""Post a localized Components V2 verification panel with a persistent Verify button and save its message ID."""
		button_label = await self._text("defense.verify.button", guild, "Verify")
		action_row = discord.ui.ActionRow(
			discord.ui.Button(label=button_label, style=discord.ButtonStyle.success, custom_id="verify:start")
		)
		payload = await self.client.custom_response.get_message("defense.verify.panel", guild, guild=guild)
		if isinstance(payload, dict) and isinstance(view := payload.get("view"), discord.ui.LayoutView):
			container = next((c for c in view.children if isinstance(c, discord.ui.Container)), None)
			(container or view).add_item(action_row)
		else:
			text = payload["content"] if isinstance(payload, dict) and "content" in payload else str(payload)
			view = discord.ui.LayoutView(timeout=None)
			view.add_item(discord.ui.Container(discord.ui.TextDisplay(text), action_row))
		sent = await channel.send(view=view)
		# VerifyPanelButton is a DynamicItem, so keeping the LayoutView alive would only leak memory.
		view.stop()
		updated = await self.client.api.defense.set_verification_message(guild.id, channel.id, sent.id)
		self.defense.remember(guild.id, updated)
		return sent

	async def start_verification(self, interaction: discord.Interaction) -> None:
		"""Start a verification challenge for the member who clicked Verify."""
		guild = interaction.guild
		if guild is None or not isinstance(interaction.user, discord.Member):
			return
		cfg = await self.defense.get(guild.id)
		vcfg = cfg.verification
		if not vcfg.enabled or vcfg.role_id is None:
			await self._send_ephemeral(interaction, "defense.verify.errors.disabled")
			return
		role = guild.get_role(vcfg.role_id)
		if role is None:
			await self._send_ephemeral(interaction, "defense.verify.errors.role_missing")
			return
		if role in interaction.user.roles:
			await self._send_ephemeral(interaction, "defense.verify.errors.already_verified")
			return

		now = time.monotonic()
		if len(self._challenges) >= 128:
			self._challenges = {k: v for k, v in self._challenges.items() if v[2] >= now}
		code = generate_code()
		self._challenges[(guild.id, interaction.user.id)] = (
			code,
			vcfg.max_attempts,
			now + _CHALLENGE_TTL_SECONDS,
		)
		submit_label = await self._text("defense.verify.submit_button", interaction, "Enter Code")

		if vcfg.mode == "image":
			buf = await asyncio.to_thread(render_image_captcha, code)
			prompt = await self._text(
				"defense.verify.prompt.image",
				interaction,
				"Enter the code shown in the image.",
				attempts=vcfg.max_attempts,
			)
			view = VerifySubmitView(
				self,
				prompt,
				submit_label,
				media=discord.ui.MediaGallery(discord.MediaGalleryItem("attachment://verification.png")),
			)
			await interaction.response.send_message(
				file=discord.File(buf, filename="verification.png"), view=view, ephemeral=True
			)
		elif vcfg.mode == "audio":
			buf = await asyncio.to_thread(render_audio_captcha, code)
			if buf is None:
				self._challenges.pop((guild.id, interaction.user.id), None)
				await self._send_ephemeral(interaction, "defense.verify.errors.audio_unavailable")
				return
			prompt = await self._text(
				"defense.verify.prompt.audio",
				interaction,
				"Listen to the audio and enter the code.",
				attempts=vcfg.max_attempts,
			)
			view = VerifySubmitView(
				self,
				prompt,
				submit_label,
				media=discord.ui.File("attachment://verification.wav"),
			)
			await interaction.response.send_message(
				file=discord.File(buf, filename="verification.wav"), view=view, ephemeral=True
			)
		else:
			prompt = await self._text(
				"defense.verify.prompt.code",
				interaction,
				f"Enter the code `{code}` to verify.",
				code=code,
				attempts=vcfg.max_attempts,
			)
			view = VerifySubmitView(self, prompt, submit_label)
			await interaction.response.send_message(view=view, ephemeral=True)

	async def handle_verification_answer(self, interaction: discord.Interaction, submitted: str) -> None:
		"""Validate a member's submitted verification code and grant the verified role on success."""
		guild = interaction.guild
		if guild is None or not isinstance(interaction.user, discord.Member):
			return
		key = (guild.id, interaction.user.id)
		challenge = self._challenges.get(key)
		if challenge is None or challenge[2] < time.monotonic():
			self._challenges.pop(key, None)
			await self._send_ephemeral(interaction, "defense.verify.errors.expired")
			return

		expected, remaining, expires_at = challenge
		normalized = re.sub(r"\s+", "", submitted).upper()
		if normalized == expected:
			self._challenges.pop(key, None)
			cfg = await self.defense.get(guild.id)
			role = guild.get_role(cfg.verification.role_id) if cfg.verification.role_id else None
			if role is None:
				await self._send_ephemeral(interaction, "defense.verify.errors.role_missing")
				return
			reason = await self._text("defense.verify.reason", guild, "Completed verification")
			try:
				await interaction.user.add_roles(role, reason=reason)
			except discord.HTTPException:
				await self._send_ephemeral(interaction, "defense.verify.errors.role_failed")
				return
			await self._send_ephemeral(interaction, "defense.verify.success", role=role)
			return

		remaining -= 1
		if remaining <= 0:
			self._challenges.pop(key, None)
			await self._send_ephemeral(interaction, "defense.verify.failed")
			return

		self._challenges[key] = (expected, remaining, expires_at)
		await self._send_ephemeral(interaction, "defense.verify.wrong", attempts=remaining)

	async def rejection(self, member: discord.Member) -> Literal["whitelist", "antialt"] | None:
		"""Which rule kicks ``member`` on join, if any. Other join handlers use it to skip rejected members."""
		if member.bot:
			return None
		cfg = await self.defense.get(member.guild.id)
		if member.id in cfg.whitelist.user_ids:
			return None
		if cfg.whitelist.enabled:
			return "whitelist"
		age_days = (datetime.datetime.now(tz=datetime.UTC) - member.created_at).days
		if cfg.antialt.enabled and age_days < cfg.antialt.min_account_age_days:
			return "antialt"
		return None

	@commands.Cog.listener()
	async def on_member_join(self, member: discord.Member) -> None:
		rule = await self.rejection(member)
		if rule is None:
			if not member.bot:
				await self._apply_autonick(member)
			return
		guild = member.guild
		min_days = (await self.defense.get(guild.id)).antialt.min_account_age_days
		dm = await self.client.custom_response.get_message(f"defense.{rule}.dm", guild, guild=guild, min_days=min_days)
		if isinstance(dm, dict):
			try:
				await member.send(**dm)
			except discord.HTTPException:
				pass
		fallback = "Not on server whitelist" if rule == "whitelist" else f"Account younger than {min_days} days"
		reason = await self._text(f"defense.{rule}.reason", guild, fallback, min_days=min_days)
		try:
			await member.kick(reason=reason)
		except discord.HTTPException:
			logger.debug(f"Failed to kick member {member.id} ({rule}) in guild {guild.id}")

	@commands.Cog.listener()
	async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
		if after.bot or before.roles == after.roles:
			return
		await self._apply_autonick(after)


async def setup(client: Bot) -> None:
	await client.add_cog(Defense(client))
