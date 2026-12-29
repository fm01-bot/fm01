"""Who did it and what changed: audit log lookups and permission overwrite diffs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import discord
from args import Member, User


class UnknownActor:
	"""Fallback actor for when an audit log entry does not resolve to a user."""

	__slots__ = ("avatar", "display_name", "id", "mention", "name")

	def __init__(self, text: str = "Unknown"):
		self.name: str = text
		self.display_name: str = text
		self.mention: str = text
		self.id: int = 0
		self.avatar: str = ""

	def __str__(self) -> str:
		return self.name


async def find_audit_entry(
	guild: discord.Guild,
	action: discord.AuditLogAction,
	target: Any = None,
	*,
	channel: Any = None,
	within: float = 5.0,
) -> discord.AuditLogEntry | None:
	"""Search recent audit log for a matching entry."""
	now = discord.utils.utcnow()
	try:
		async for entry in guild.audit_logs(limit=5, action=action):
			if (now - entry.created_at).total_seconds() > within:
				break
			if target and entry.target and entry.target.id != target.id:
				continue
			extra_channel = getattr(entry.extra, "channel", None)
			if channel and extra_channel is not None and getattr(extra_channel, "id", None) != channel.id:
				continue
			return entry
	except discord.HTTPException:
		pass
	return None


async def find_overwrite_audit_entry(
	guild: discord.Guild,
	channel: discord.abc.GuildChannel,
	before: Mapping[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite],
	after: Mapping[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite],
) -> discord.AuditLogEntry | None:
	"""Search recent overwrite audit log entries for a channel permission change."""
	actions: list[discord.AuditLogAction] = []
	if any(target not in before for target in after):
		actions.append(discord.AuditLogAction.overwrite_create)
	if any(target not in after for target in before):
		actions.append(discord.AuditLogAction.overwrite_delete)
	if any(target in after and before[target].pair() != after[target].pair() for target in before):
		actions.append(discord.AuditLogAction.overwrite_update)
	for fallback in (
		discord.AuditLogAction.overwrite_update,
		discord.AuditLogAction.overwrite_create,
		discord.AuditLogAction.overwrite_delete,
	):
		if fallback not in actions:
			actions.append(fallback)

	for action in actions:
		entry = await find_audit_entry(guild, action, channel)
		if entry and entry.user:
			return entry
	return None


def user_arg(user: discord.User | discord.Member | None) -> Member | User | UnknownActor:
	"""Convert a discord user/member to the appropriate args dataclass."""
	if isinstance(user, discord.Member):
		return Member.from_member(user)
	if isinstance(user, discord.User):
		return User.from_user(user)
	return UnknownActor()


def format_overwrite_diff(
	before: dict[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite],
	after: dict[discord.Role | discord.Member | discord.Object, discord.PermissionOverwrite],
) -> str:
	"""Build a human-readable diff of permission overwrite changes."""
	lines: list[str] = []

	all_targets = set(before.keys()) | set(after.keys())
	for target in all_targets:
		old = before.get(target)
		new = after.get(target)
		name = target.mention if isinstance(target, (discord.Role, discord.Member)) else str(target)

		if old is None and new is not None:
			lines.append(f"**+** {name}")
		elif old is not None and new is None:
			lines.append(f"**-** {name}")
		elif old is not None and new is not None:
			old_pair = old.pair()
			new_pair = new.pair()
			if old_pair != new_pair:
				lines.append(f"**~** {name}")

	return "\n".join(lines[:15])
