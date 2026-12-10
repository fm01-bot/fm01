"""Pure evaluation of the six guild security and verification setup criteria."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from api import GuildSetupStatus

__all__ = (
	"ADMINISTRATOR",
	"BAN_MEMBERS",
	"DEAFEN_MEMBERS",
	"EVERYONE_FORBIDDEN_MOD_PERMS",
	"KICK_MEMBERS",
	"MANAGE_CHANNELS",
	"MANAGE_EVENTS",
	"MANAGE_GUILD",
	"MANAGE_GUILD_EXPRESSIONS",
	"MANAGE_MESSAGES",
	"MANAGE_NICKNAMES",
	"MANAGE_ROLES",
	"MANAGE_THREADS",
	"MANAGE_WEBHOOKS",
	"MENTION_EVERYONE",
	"MODERATE_MEMBERS",
	"MOVE_MEMBERS",
	"MUTE_MEMBERS",
	"PIN_MESSAGES",
	"READ_MESSAGE_HISTORY",
	"USE_EXTERNAL_APPS",
	"decode_state_sync",
	"evaluate_guild_setup",
)

KICK_MEMBERS = 1 << 1
BAN_MEMBERS = 1 << 2
ADMINISTRATOR = 1 << 3
MANAGE_CHANNELS = 1 << 4
MANAGE_GUILD = 1 << 5
MANAGE_MESSAGES = 1 << 13
READ_MESSAGE_HISTORY = 1 << 16
MENTION_EVERYONE = 1 << 17
MUTE_MEMBERS = 1 << 22
DEAFEN_MEMBERS = 1 << 23
MOVE_MEMBERS = 1 << 24
MANAGE_NICKNAMES = 1 << 27
MANAGE_ROLES = 1 << 28
MANAGE_WEBHOOKS = 1 << 29
MANAGE_GUILD_EXPRESSIONS = 1 << 30
MANAGE_EVENTS = 1 << 33
MANAGE_THREADS = 1 << 34
MODERATE_MEMBERS = 1 << 40
USE_EXTERNAL_APPS = 1 << 50
PIN_MESSAGES = 1 << 51

EVERYONE_FORBIDDEN_MOD_PERMS = (
	KICK_MEMBERS
	| BAN_MEMBERS
	| ADMINISTRATOR
	| MANAGE_CHANNELS
	| MANAGE_GUILD
	| MANAGE_MESSAGES
	| MENTION_EVERYONE
	| MUTE_MEMBERS
	| DEAFEN_MEMBERS
	| MOVE_MEMBERS
	| MANAGE_NICKNAMES
	| MANAGE_ROLES
	| MANAGE_WEBHOOKS
	| MANAGE_GUILD_EXPRESSIONS
	| MANAGE_EVENTS
	| MANAGE_THREADS
	| MODERATE_MEMBERS
	| PIN_MESSAGES
)


def decode_state_sync(
	guild_raw: bytes | str | None,
	roles_raw: bytes | str | None,
) -> tuple[int | None, list[dict[str, Any]] | None]:
	"""Decode ``mfa_level`` and ``roles`` from Redis StateSync payloads."""
	guild_state = json.loads(guild_raw) if guild_raw is not None else None
	roles = json.loads(roles_raw) if roles_raw is not None else None
	raw_mfa = guild_state.get("mfa_level") if isinstance(guild_state, dict) else None
	mfa_level = int(raw_mfa) if raw_mfa is not None else None
	return mfa_level, roles


def evaluate_guild_setup(
	guild_id: int,
	mfa_level: int | None,
	roles: Sequence[Mapping[str, Any]] | None,
	verification_ready: bool,
) -> GuildSetupStatus:
	"""Evaluate whether a guild meets all six security and verification setup criteria."""
	everyone: Mapping[str, Any] | None = None
	admin_count = 0
	if roles is not None:
		for role in roles:
			if int(role["id"]) == guild_id:
				everyone = role
			if not bool(role.get("managed")) and bool(int(role.get("permissions") or 0) & ADMINISTRATOR):
				admin_count += 1

	everyone_perms = int(everyone.get("permissions") or 0) if everyone is not None else 0
	everyone_no_mod_perms = everyone is not None and (everyone_perms & EVERYONE_FORBIDDEN_MOD_PERMS) == 0
	everyone_read_history = everyone is not None and bool(everyone_perms & READ_MESSAGE_HISTORY)
	everyone_no_external_apps = everyone is not None and (everyone_perms & USE_EXTERNAL_APPS) == 0
	mfa_required = mfa_level == 1
	single_admin_role = admin_count == 1
	verification_enabled = bool(verification_ready)
	is_setup = (
		everyone_no_mod_perms
		and mfa_required
		and single_admin_role
		and everyone_read_history
		and verification_enabled
		and everyone_no_external_apps
	)
	return GuildSetupStatus(
		is_setup=is_setup,
		everyone_no_mod_perms=everyone_no_mod_perms,
		mfa_required=mfa_required,
		single_admin_role=single_admin_role,
		everyone_read_history=everyone_read_history,
		verification_enabled=verification_enabled,
		everyone_no_external_apps=everyone_no_external_apps,
	)
