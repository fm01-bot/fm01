"""AutoMod routes for the Internal API and Dashboard API."""

from __future__ import annotations

from api import (
	AutoModActionsPatch,
	AutoModBypassesPatch,
	AutoModCaseAction,
	AutoModConfig,
	AutoModConfigPatch,
	AutoModFeature,
	AutoModFeatureUpdate,
	ErrorCode,
	InviteRuleUpdate,
	LinesRuleUpdate,
	LinkRuleUpdate,
	MentionRuleUpdate,
	PhraseRuleUpdate,
	Snowflake,
	SpamRuleUpdate,
)
from fastapi import APIRouter
from pydantic import BaseModel, ValidationError

from app.auth import CurrentSession, ManagedGuildId, Origin, State
from app.dashboard.access import BAN_MEMBERS, KICK_MEMBERS, MODERATE_MEMBERS
from app.dashboard.resources import require_guild_channel, require_guild_roles
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(prefix="/guilds/{guild_id}/settings/automod", tags=["automod"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/settings/automod", tags=["automod"])

_FEATURE_MODELS: dict[AutoModFeature, type[BaseModel]] = {
	"phrase": PhraseRuleUpdate,
	"link": LinkRuleUpdate,
	"invite": InviteRuleUpdate,
	"spam": SpamRuleUpdate,
	"mention": MentionRuleUpdate,
	"lines": LinesRuleUpdate,
}
_CASE_ACTION_PERMISSIONS: dict[AutoModCaseAction, int] = {
	"mute": MODERATE_MEMBERS,
	"kick": KICK_MEMBERS,
	"ban": BAN_MEMBERS,
	"softban": BAN_MEMBERS,
}


@internal.get("")
async def internal_automod(guild_id: Snowflake, state: State) -> AutoModConfig:
	"""Get a guild's AutoMod configuration. Off with no settings if the guild never configured AutoMod.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The configuration.
	"""
	return await state.automod.get(guild_id)


@internal.put("")
async def internal_set_automod(
	guild_id: Snowflake, body: AutoModConfig, state: State, origin: Origin = None
) -> AutoModConfig:
	"""Replace a guild's AutoMod configuration.

	\f
	Args:
		guild_id: The guild.
		body: The configuration.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored configuration.
	"""
	return await state.automod.set(guild_id, body, origin)


@dashboard.get("/config")
async def automod_config(guild_id: ManagedGuildId, state: State) -> AutoModConfig:
	"""Get a guild's normalized AutoMod configuration."""
	return await state.automod.get_normalized(guild_id)


@dashboard.patch("/config")
async def patch_automod_config(guild_id: ManagedGuildId, body: AutoModConfigPatch, state: State) -> AutoModConfig:
	"""Toggle AutoMod globally for a guild."""
	return await state.automod.patch_enabled(guild_id, body.enabled, origin=None)


@dashboard.patch("/features/{feature}")
async def patch_automod_feature(
	guild_id: ManagedGuildId, feature: AutoModFeature, body: AutoModFeatureUpdate, state: State
) -> AutoModConfig:
	"""Update one AutoMod filter rule."""
	model = _FEATURE_MODELS[feature]
	try:
		validated = model.model_validate(body.model_dump(exclude_unset=True))
	except ValidationError as exc:
		details = "; ".join(f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in exc.errors())
		raise ApiError(ErrorCode.INVALID_REQUEST, details or f"invalid settings for feature {feature}") from exc
	return await state.automod.patch_feature(guild_id, feature, validated, origin=None)


@dashboard.patch("/bypasses")
async def patch_automod_bypasses(guild_id: ManagedGuildId, body: AutoModBypassesPatch, state: State) -> AutoModConfig:
	"""Update global or per-feature AutoMod bypasses."""
	if body.channels is not None:
		for channel_id in dict.fromkeys(body.channels):
			await require_guild_channel(state.discord, guild_id, channel_id)
	if body.categories is not None:
		for category_id in dict.fromkeys(body.categories):
			await require_guild_channel(state.discord, guild_id, category_id, allowed_types={4})
	if body.roles is not None:
		await require_guild_roles(state.discord, guild_id, dict.fromkeys(body.roles))
	return await state.automod.patch_bypasses(guild_id, body, origin=None)


@dashboard.patch("/actions")
async def patch_automod_actions(
	guild_id: ManagedGuildId, body: AutoModActionsPatch, state: State, session: CurrentSession
) -> AutoModConfig:
	"""Update default or per-feature AutoMod violation actions.

	Actions that mute, kick, ban, or softban require the matching Discord moderation permission.
	"""
	if body.case is not None and (permission := _CASE_ACTION_PERMISSIONS.get(body.case.type)):
		await state.access.require_manager(session, guild_id, permission)
	return await state.automod.patch_actions(guild_id, body, origin=None)
