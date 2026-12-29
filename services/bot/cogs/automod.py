"""Auto Moderation Cog for managing and enforcing server automod rules."""

from __future__ import annotations

import collections
import datetime
import logging
import re
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import discord
from cogs.ticket import ticket_config_setting
from core.api import ApiUnavailable, api_actor
from discord.ext import commands
from helpers.regex import DISCORD_INVITE, URL_REGEX

from api import (
	AUTOMOD_SETTING,
	AutoModCaseAction,
	AutoModCaseConfig,
	normalize_automod_action,
	parse_automod_case,
)
from api import AutoModConfig as StoredAutoModConfig

if TYPE_CHECKING:
	from core import Bot
	from core.settings import GuildSetting

logger = logging.getLogger(__name__)

SUPPORTED_FEATURES = ("phrase", "link", "invite", "spam", "mention", "lines")


class AutoModConfig:
	"""Encapsulates guild auto-moderation settings."""

	def __init__(self, guild_id: int, is_on: bool = True, settings: dict[str, Any] | None = None) -> None:
		self.guild_id = guild_id
		self.is_on = is_on
		self.settings: dict[str, Any] = settings if isinstance(settings, dict) else {}
		self._normalize()

	def _normalize(self) -> None:
		rules = self.settings.setdefault("rules", {})
		rules.setdefault("phrase", {"enabled": False, "phrases": []})
		rules.setdefault("link", {"enabled": False, "allowlist": []})
		rules.setdefault("invite", {"enabled": False, "allowlist": []})
		rules.setdefault("spam", {"enabled": False, "max_messages": 5, "window_seconds": 6.0})
		rules.setdefault("mention", {"enabled": False, "limit": 5})
		rules.setdefault("lines", {"enabled": False, "limit": 15})

		bypasses = self.settings.setdefault("bypasses", {})
		bypasses.setdefault("global", {"channels": [], "categories": [], "users": [], "roles": []})
		features_bypasses = bypasses.setdefault("features", {})
		for feat in SUPPORTED_FEATURES:
			features_bypasses.setdefault(feat, {"channels": [], "categories": [], "users": [], "roles": []})

		actions = self.settings.setdefault("actions", {})
		raw_default = actions.get("default")
		legacy_default_mute = raw_default.get("mute_duration") if isinstance(raw_default, dict) else None
		legacy_default_case = raw_default.get("case") if isinstance(raw_default, dict) else None
		actions["default"] = normalize_automod_action(raw_default, is_default=True)

		raw_features = actions.get("features")
		normalized_features: dict[str, dict[str, Any]] = {}
		if isinstance(raw_features, dict):
			for feat, raw_feat in raw_features.items():
				normalized = normalize_automod_action(
					raw_feat,
					is_default=False,
					fallback_mute_duration=legacy_default_mute,
					default_raw_case=legacy_default_case,
				)
				if normalized:
					normalized_features[feat] = normalized
		actions["features"] = normalized_features

	def is_feature_enabled(self, feature: str) -> bool:
		if not self.is_on:
			return False
		rule = self.settings.get("rules", {}).get(feature, {})
		return bool(rule.get("enabled", False))

	def get_action(self, feature: str) -> dict[str, Any]:
		actions = self.settings.get("actions", {})
		default_action = dict(actions.get("default", {}))
		feature_action = actions.get("features", {}).get(feature)
		if isinstance(feature_action, dict):
			default_action.update(feature_action)
		return default_action


def automod_setting(bot: Bot) -> GuildSetting[AutoModConfig]:
	"""Register the guild's AutoMod configuration, stored behind the API.

	Args:
		bot: The bot, whose settings registry and API client it uses.

	Returns:
		The setting. Disabled defaults for guilds that never configured AutoMod.
	"""

	async def load(guild_id: int) -> AutoModConfig:
		stored = await bot.api.automod.get(guild_id)
		return AutoModConfig(guild_id=guild_id, is_on=stored.enabled, settings=stored.settings)

	async def save(guild_id: int, config: AutoModConfig) -> None:
		await bot.api.automod.set(guild_id, StoredAutoModConfig(enabled=config.is_on, settings=config.settings))

	return bot.settings.add_remote(AUTOMOD_SETTING, load, save)


class AutoMod(commands.Cog, name="AutoMod"):
	"""Auto-moderation system managing filters, spam detection, and bypasses."""

	def __init__(self, client: Bot) -> None:
		self.client = client
		self.config: GuildSetting[AutoModConfig] = automod_setting(client)
		self._ticket_config = ticket_config_setting(client.settings, client.api, client)
		self._ticket_channel_cache: dict[int, tuple[float, bool]] = {}
		self._spam_tracker: dict[tuple[int, int], collections.deque[float]] = {}
		self._last_prune: float = time.monotonic()

	async def _is_ticket_channel(self, guild_id: int, channel_id: int) -> bool:
		"""Return whether ``channel_id`` hosts an open support ticket (cached briefly to avoid per-message API calls)."""
		ticket_cfg = await self._ticket_config.get(guild_id)
		if not ticket_cfg or not ticket_cfg.enabled:
			return False
		now = time.monotonic()
		cached = self._ticket_channel_cache.get(channel_id)
		if cached is not None and cached[0] > now:
			return cached[1]
		try:
			is_ticket = (await self.client.api.tickets.in_channel(channel_id)) is not None
		except ApiUnavailable:
			return False
		if len(self._ticket_channel_cache) >= 256:
			self._ticket_channel_cache = {k: v for k, v in self._ticket_channel_cache.items() if v[0] > now}
		self._ticket_channel_cache[channel_id] = (now + 30.0, is_ticket)
		return is_ticket

	async def get_config(self, guild_id: int) -> AutoModConfig:
		"""The guild's AutoMod configuration (disabled defaults if it has none)."""
		return await self.config.get(guild_id)

	async def save_config(self, config: AutoModConfig) -> None:
		"""Persist the configuration and tell other instances about it."""
		await self.config.set(config.guild_id, config)

	def is_bypassed(
		self,
		member: discord.Member,
		channel: discord.abc.GuildChannel | discord.Thread,
		feature: str | None = None,
		config: AutoModConfig | None = None,
	) -> bool:
		"""Check if a member or channel is bypassed from automod globally or for a specific feature."""
		guild = member.guild
		if guild.owner_id == member.id:
			return True
		if member.guild_permissions.administrator:
			return True

		if not config:
			return False

		bypasses = config.settings.get("bypasses", {})
		member_role_ids = {r.id for r in member.roles}
		category_id = getattr(channel, "category_id", None)

		def matches(scope: dict[str, Any]) -> bool:
			return (
				member.id in scope.get("users", [])
				or bool(member_role_ids.intersection(scope.get("roles", [])))
				or channel.id in scope.get("channels", [])
				or bool(category_id and category_id in scope.get("categories", []))
			)

		if matches(bypasses.get("global", {})):
			return True
		return bool(feature) and matches(bypasses.get("features", {}).get(feature, {}))

	def check_phrases(self, content: str, phrases: list[str]) -> bool:
		"""Return True if content contains any forbidden phrases."""
		if not phrases or not content:
			return False

		lower_content = content.lower()
		for phrase in phrases:
			p = phrase.strip().lower()
			if not p:
				continue
			if " " in p:
				if p in lower_content:
					return True
			else:
				pattern = rf"\b{re.escape(p)}\b"
				if re.search(pattern, lower_content):
					return True
		return False

	def check_links(self, content: str, allowlist: list[str]) -> bool:
		"""Return True if content contains URLs that are not in the allowlist."""
		if not content:
			return False

		matches = URL_REGEX.findall(content)
		if not matches:
			return False

		normalized_allowlist = [item.strip().lower() for item in allowlist if item.strip()]

		for match in matches:
			raw_url = match.strip()
			if not raw_url.startswith(("http://", "https://")):
				test_url = f"http://{raw_url}"
			else:
				test_url = raw_url

			try:
				parsed = urlparse(test_url)
				hostname = (parsed.hostname or "").lower()
			except (ValueError, AttributeError):
				hostname = raw_url.lower().split("/")[0]

			if not hostname:
				continue

			if not any(hostname == domain or hostname.endswith(f".{domain}") for domain in normalized_allowlist):
				return True

		return False

	def check_invites(self, content: str, allowlist: list[str], guild: discord.Guild) -> bool:
		"""Return True if content contains Discord invites not permitted for this guild."""
		if not content:
			return False

		matches = DISCORD_INVITE.findall(content)
		if not matches:
			return False

		normalized_allowlist = {item.strip().lower() for item in allowlist if item.strip()}
		guild_vanity = (guild.vanity_url_code or "").lower()

		for invite_str in matches:
			code = invite_str.rstrip("/").split("/")[-1].lower()
			if code in normalized_allowlist:
				continue
			if guild_vanity and code == guild_vanity:
				continue
			return True

		return False

	def check_spam(self, guild_id: int, user_id: int, max_messages: int, window_seconds: float) -> bool:
		"""Check if user has exceeded the message window rate limit."""
		now = time.monotonic()

		if now - self._last_prune > 60:
			self._prune_spam_tracker(now)
			self._last_prune = now

		key = (guild_id, user_id)
		dq = self._spam_tracker.setdefault(key, collections.deque())

		cutoff = now - max(window_seconds, 1.0)
		while dq and dq[0] <= cutoff:
			dq.popleft()

		dq.append(now)
		return len(dq) > max_messages

	def _prune_spam_tracker(self, now: float) -> None:
		stale_keys = [k for k, dq in self._spam_tracker.items() if not dq or dq[-1] < now - 30]
		for k in stale_keys:
			self._spam_tracker.pop(k, None)

	def check_mentions(self, message: discord.Message, limit: int) -> bool:
		"""Return True if message exceeds the mention threshold."""
		mention_count = len(message.mentions) + len(message.role_mentions)
		if message.mention_everyone:
			mention_count += 1
		return mention_count > limit

	def check_lines(self, content: str, limit: int) -> bool:
		"""Return True if message exceeds the newline threshold."""
		if not content:
			return False
		line_count = len(content.splitlines())
		return line_count > limit

	async def handle_violation(
		self,
		message: discord.Message,
		feature: str,
		config: AutoModConfig,
	) -> None:
		"""Execute enforcement actions: message deletion and moderation case."""
		action = config.get_action(feature)
		guild = message.guild
		if not guild:
			return

		if action.get("delete", True):
			try:
				await message.delete()
			except (discord.NotFound, discord.Forbidden):
				pass
			except Exception as e:
				logger.warning(f"Failed to delete automod violating message {message.id}: {e}")

		case_cfg = parse_automod_case(action.get("case"), legacy_mute_duration=action.get("mute_duration"))
		if case_cfg is not None:
			await self._open_case(message, guild, feature, case_cfg)

	async def _open_case(
		self,
		message: discord.Message,
		guild: discord.Guild,
		feature: str,
		case_cfg: AutoModCaseConfig,
	) -> None:
		if not isinstance(message.author, (discord.Member, discord.User)):
			return
		moderator: discord.Member | discord.User | None = guild.me
		if moderator is None and self.client.user is not None:
			moderator = self.client.get_user(self.client.user.id)
		if moderator is None:
			return
		from cogs.mod import Moderation
		from cogs.mod.cases import CASE_CLASSES, CaseType

		case_types: dict[AutoModCaseAction, CaseType] = {
			"warn": CaseType.WARN,
			"mute": CaseType.MUTE,
			"kick": CaseType.KICK,
			"ban": CaseType.BAN,
			"softban": CaseType.SOFTBAN,
		}
		case_type = case_types[case_cfg.type]

		# Kick and ban cases DM the member before acting, so without the permission the DM would be false.
		if case_type != CaseType.WARN and guild.me is not None:
			needed = {CaseType.MUTE: "moderate_members", CaseType.KICK: "kick_members"}.get(case_type, "ban_members")
			if not getattr(guild.me.guild_permissions, needed):
				logger.warning(f"AutoMod could not open a {case_cfg.type} case in {guild.id}: missing {needed}")
				return

		if case_type != CaseType.WARN and isinstance(message.author, discord.Member):
			if guild.me is not None and message.author.top_role >= guild.me.top_role:
				return
			if case_type == CaseType.MUTE and message.author.guild_permissions.administrator:
				return

		mod_cog = self.client.get_cog("Moderation")
		if not isinstance(mod_cog, Moderation):
			logger.warning("AutoMod could not open a case: the Moderation cog is not loaded")
			return

		if case_cfg.reason:
			reason: str | None = case_cfg.reason[:500]
		else:
			localized = await self.client.custom_response.get_message(f"automod.reasons.{feature}", guild)
			reason = localized if isinstance(localized, str) else None

		expires = (
			datetime.datetime.now(tz=datetime.UTC) + datetime.timedelta(seconds=case_cfg.duration_seconds)
			if case_cfg.duration_seconds is not None and case_type in (CaseType.WARN, CaseType.MUTE, CaseType.BAN)
			else None
		)
		try:
			case = CASE_CLASSES[case_type](
				_id=message.id,
				bot=self.client,
				guild=guild,
				user=message.author,
				moderator=moderator,
				reason=reason,
				expires=expires,
				message=message.content[:500] if message.content else None,
			)
			with api_actor(None):
				await mod_cog.cases.open(case)
		except Exception:
			logger.exception(f"Failed to create automod case for {message.author.id}")

	async def inspect_message(self, message: discord.Message, *, skip_spam: bool = False) -> None:
		"""Inspect a message and apply active automod rules in priority sequence."""
		if message.author.bot or message.webhook_id is not None or not message.guild:
			return
		if not isinstance(message.author, discord.Member):
			return
		if not isinstance(message.channel, (discord.abc.GuildChannel, discord.Thread)):
			return

		config = await self.get_config(message.guild.id)
		if not config.is_on:
			return

		if self.is_bypassed(message.author, message.channel, None, config):
			return

		if await self._is_ticket_channel(message.guild.id, message.channel.id):
			return

		content = message.content or ""
		rules = config.settings.get("rules", {})

		if config.is_feature_enabled("invite") and not self.is_bypassed(
			message.author, message.channel, "invite", config
		):
			allowlist = rules.get("invite", {}).get("allowlist", [])
			if self.check_invites(content, allowlist, message.guild):
				await self.handle_violation(message, "invite", config)
				return

		if config.is_feature_enabled("link") and not self.is_bypassed(message.author, message.channel, "link", config):
			allowlist = rules.get("link", {}).get("allowlist", [])
			if self.check_links(content, allowlist):
				await self.handle_violation(message, "link", config)
				return

		if config.is_feature_enabled("phrase") and not self.is_bypassed(
			message.author, message.channel, "phrase", config
		):
			phrases = rules.get("phrase", {}).get("phrases", [])
			if self.check_phrases(content, phrases):
				await self.handle_violation(message, "phrase", config)
				return

		if config.is_feature_enabled("mention") and not self.is_bypassed(
			message.author, message.channel, "mention", config
		):
			limit = int(rules.get("mention", {}).get("limit", 5))
			if self.check_mentions(message, limit):
				await self.handle_violation(message, "mention", config)
				return

		if config.is_feature_enabled("lines") and not self.is_bypassed(
			message.author, message.channel, "lines", config
		):
			limit = int(rules.get("lines", {}).get("limit", 15))
			if self.check_lines(content, limit):
				await self.handle_violation(message, "lines", config)
				return

		if (
			not skip_spam
			and config.is_feature_enabled("spam")
			and not self.is_bypassed(message.author, message.channel, "spam", config)
		):
			max_msgs = int(rules.get("spam", {}).get("max_messages", 5))
			window_sec = float(rules.get("spam", {}).get("window_seconds", 6.0))
			if self.check_spam(message.guild.id, message.author.id, max_msgs, window_sec):
				await self.handle_violation(message, "spam", config)
				return

	@commands.Cog.listener()
	async def on_message(self, message: discord.Message) -> None:
		"""Process incoming messages through auto-moderation."""
		await self.inspect_message(message, skip_spam=False)

	@commands.Cog.listener()
	async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent) -> None:
		"""Process edited messages through auto-moderation (raw event, since max_messages=None)."""
		if not payload.guild_id or payload.data.get("content") is None:
			return
		await self.inspect_message(payload.message, skip_spam=True)


async def setup(client: Bot) -> None:
	await client.add_cog(AutoMod(client))
