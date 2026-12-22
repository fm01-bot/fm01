"""Moderation case and case retention routes for the Internal API and the Dashboard API."""

from __future__ import annotations

from typing import Annotated

from api import (
	CaseClosed,
	CaseCreate,
	CaseEscalationConfig,
	CaseFilter,
	CasePatch,
	CaseRecord,
	CaseRetention,
	CaseUpdate,
	ErrorCode,
	PendingCase,
	Snowflake,
	TempRole,
	TempRoleCreate,
)
from fastapi import APIRouter, Query, Response

from app.auth import CurrentSession, ManagedGuildId, Origin, State
from app.dashboard.access import BAN_MEMBERS, KICK_MEMBERS, MODERATE_MEMBERS
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["moderation"])
dashboard = APIRouter(prefix="/guilds/{guild_id}", tags=["moderation"])

_ESCALATION_ACTION_PERMISSIONS: dict[int, int] = {
	2: MODERATE_MEMBERS,
	3: KICK_MEMBERS,
	4: BAN_MEMBERS,
	5: BAN_MEMBERS,
}


@internal.get("/guilds/{guild_id}/settings/case-retention")
async def internal_case_retention(guild_id: Snowflake, state: State) -> CaseRetention:
	"""Get a guild's case retention. `keep` if the guild never set one.

	\f
	Args:
		guild_id: The guild.
		state: The app state.

	Returns:
		The retention.
	"""
	return CaseRetention(retention=await state.cases.retention(guild_id))


@internal.put("/guilds/{guild_id}/settings/case-retention")
async def internal_set_case_retention(
	guild_id: Snowflake, body: CaseRetention, state: State, origin: Origin = None
) -> CaseRetention:
	"""Set a guild's case retention.

	\f
	Args:
		guild_id: The guild.
		body: The retention.
		state: The app state.
		origin: The calling bot instance.

	Returns:
		The stored retention.
	"""
	await state.cases.set_retention(guild_id, body.retention, origin)
	return body


@internal.get("/guilds/{guild_id}/settings/case-escalation")
async def internal_case_escalation(guild_id: Snowflake, state: State) -> CaseEscalationConfig:
	"""Get a guild's automatic case escalation settings."""
	return await state.cases.escalation(guild_id)


@internal.put("/guilds/{guild_id}/settings/case-escalation")
async def internal_set_case_escalation(
	guild_id: Snowflake, body: CaseEscalationConfig, state: State, origin: Origin = None
) -> CaseEscalationConfig:
	"""Replace a guild's automatic case escalation settings."""
	return await state.cases.set_escalation(guild_id, body, origin)


@internal.get("/cases/pending")
async def internal_pending_cases(state: State) -> list[PendingCase]:
	"""List every open case that expires.

	\f
	Args:
		state: The app state.

	Returns:
		The cases, with their guild and expiry.
	"""
	return await state.cases.pending()


@internal.get("/cases/{case_id}")
async def internal_case_anywhere(case_id: Snowflake, state: State) -> CaseRecord:
	"""Get a case in any guild, e.g. to expire it.

	\f
	Args:
		case_id: The case.
		state: The app state.

	Returns:
		The case.

	Raises:
		ApiError: ``not_found`` if there is no such case.
	"""
	case = await state.cases.get(case_id)
	if case is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such case")
	return case


@internal.get("/guilds/{guild_id}/cases")
async def internal_user_cases(
	guild_id: Snowflake,
	state: State,
	user_id: Annotated[Snowflake, Query()],
	which: CaseFilter = "all",
	type: Annotated[int | None, Query(ge=1, le=5)] = None,
) -> list[CaseRecord]:
	"""List a user's cases in a guild, oldest first.

	\f
	Args:
		guild_id: The guild.
		state: The app state.
		user_id: The user the cases are about.
		which: Which cases. See `CaseFilter`.
		type: Only cases of this type.

	Returns:
		The cases.
	"""
	return await state.cases.for_user(guild_id, user_id, which, type)


@internal.post("/guilds/{guild_id}/cases", status_code=201)
async def internal_create_case(guild_id: Snowflake, body: CaseCreate, state: State) -> CaseRecord:
	"""Record a new case. The bot performs its Discord effect and deletes the case again if that fails.

	\f
	Args:
		guild_id: The guild.
		body: The case.
		state: The app state.

	Returns:
		The stored case.
	"""
	return await state.cases.create(guild_id, body)


@internal.get("/guilds/{guild_id}/cases/{case_id}")
async def internal_case(guild_id: Snowflake, case_id: Snowflake, state: State) -> CaseRecord:
	"""Get a case in a guild.

	\f
	Args:
		guild_id: The guild.
		case_id: The case.
		state: The app state.

	Returns:
		The case.

	Raises:
		ApiError: ``not_found`` if the guild has no such case.
	"""
	case = await state.cases.get(case_id, guild_id)
	if case is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such case")
	return case


@internal.put("/guilds/{guild_id}/cases/{case_id}")
async def internal_update_case(guild_id: Snowflake, case_id: Snowflake, body: CaseUpdate, state: State) -> CaseRecord:
	"""Set a case's reason, expiry and message.

	\f
	Args:
		guild_id: The guild.
		case_id: The case.
		body: The new values.
		state: The app state.

	Returns:
		The stored case.
	"""
	return await state.cases.update(guild_id, case_id, body)


@internal.post("/guilds/{guild_id}/cases/{case_id}/close")
async def internal_close_case(guild_id: Snowflake, case_id: Snowflake, state: State) -> CaseClosed:
	"""Close a case following the guild's retention: delete it or mark it inactive.

	\f
	Args:
		guild_id: The guild.
		case_id: The case.
		state: The app state.

	Returns:
		What closing did.
	"""
	return await state.cases.close(guild_id, case_id)


@internal.delete("/guilds/{guild_id}/cases/{case_id}", status_code=204)
async def internal_delete_case(guild_id: Snowflake, case_id: Snowflake, state: State) -> Response:
	"""Delete a case regardless of retention. Deleting a case that doesn't exist does nothing.

	\f
	Args:
		guild_id: The guild.
		case_id: The case.
		state: The app state.

	Returns:
		An empty response.
	"""
	await state.cases.delete(guild_id, case_id)
	return Response(status_code=204)


@internal.get("/temp-roles/pending")
async def internal_pending_temp_roles(state: State) -> list[TempRole]:
	"""List every active temporary role assignment."""
	return await state.cases.pending_temp_roles()


@internal.get("/temp-roles/{temp_role_id}")
async def internal_get_temp_role(temp_role_id: int, state: State) -> TempRole:
	"""Get a temporary role assignment by ID."""
	record = await state.cases.get_temp_role(temp_role_id)
	if record is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such temp role")
	return record


@internal.put("/guilds/{guild_id}/temp-roles")
async def internal_upsert_temp_role(guild_id: Snowflake, body: TempRoleCreate, state: State) -> TempRole:
	"""Record or update a temporary role assignment."""
	return await state.cases.upsert_temp_role(guild_id, body)


@internal.delete("/guilds/{guild_id}/temp-roles/{temp_role_id}", status_code=204)
async def internal_delete_temp_role(guild_id: Snowflake, temp_role_id: int, state: State) -> Response:
	"""Delete a temporary role assignment."""
	await state.cases.delete_temp_role(guild_id, temp_role_id)
	return Response(status_code=204)


@dashboard.get("/settings/case-retention/config")
async def case_retention(guild_id: ManagedGuildId, state: State) -> CaseRetention:
	"""Get a guild's case retention. `keep` if the guild never set one.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The retention.
	"""
	return CaseRetention(retention=await state.cases.retention(guild_id))


@dashboard.put("/settings/case-retention/config")
async def set_case_retention(guild_id: ManagedGuildId, body: CaseRetention, state: State) -> CaseRetention:
	"""Set a guild's case retention.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		body: The retention.
		state: The app state.

	Returns:
		The stored retention.
	"""
	await state.cases.set_retention(guild_id, body.retention, origin=None)
	return body


@dashboard.get("/settings/case-escalation")
async def case_escalation(guild_id: ManagedGuildId, state: State) -> CaseEscalationConfig:
	"""Get a guild's automatic case escalation settings."""
	return await state.cases.escalation(guild_id)


@dashboard.put("/settings/case-escalation")
async def set_case_escalation(
	guild_id: ManagedGuildId, body: CaseEscalationConfig, state: State, session: CurrentSession
) -> CaseEscalationConfig:
	"""Replace a guild's automatic case escalation settings.

	Rules whose action mutes, kicks, or bans require the matching Discord moderation permission.
	"""
	needed = 0
	for rule in body.rules:
		needed |= _ESCALATION_ACTION_PERMISSIONS.get(rule.action_type, 0)
	if needed:
		for bit in (MODERATE_MEMBERS, KICK_MEMBERS, BAN_MEMBERS):
			if needed & bit:
				await state.access.require_manager(session, guild_id, bit)
	return await state.cases.set_escalation(guild_id, body, origin=None)


@dashboard.get("/cases")
async def guild_cases(
	guild_id: ManagedGuildId,
	state: State,
	user_id: Annotated[Snowflake | None, Query()] = None,
	which: CaseFilter = "all",
	type: Annotated[int | None, Query(ge=1, le=5)] = None,
	offset: Annotated[int, Query(ge=0)] = 0,
	limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[CaseRecord]:
	"""List a guild's moderation cases, newest first.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.
		user_id: Only cases about this user.
		which: Which cases. See `CaseFilter`.
		type: Only cases of this type.
		offset: How many cases to skip.
		limit: The most cases to return.

	Returns:
		The cases.
	"""
	return await state.cases.for_guild(guild_id, user_id, which, type, offset, limit)


@dashboard.get("/cases/{case_id}")
async def guild_case(guild_id: ManagedGuildId, case_id: Snowflake, state: State) -> CaseRecord:
	"""Get a moderation case in a guild.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		case_id: The case.
		state: The app state.

	Returns:
		The case.

	Raises:
		ApiError: ``not_found`` if the guild has no such case.
	"""
	case = await state.cases.get(case_id, guild_id)
	if case is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such case")
	return case


@dashboard.patch("/cases/{case_id}")
async def patch_case(guild_id: ManagedGuildId, case_id: Snowflake, body: CasePatch, state: State) -> CaseRecord:
	"""Partially update a moderation case's reason or message.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		case_id: The case.
		body: The fields to change. Fields left out keep their value; ``null`` clears them.
		state: The app state.

	Returns:
		The stored case.

	Raises:
		ApiError: ``not_found`` if the guild has no such case.
	"""
	return await state.cases.patch(guild_id, case_id, body)


@dashboard.get("/temp-roles")
async def guild_temp_roles(guild_id: ManagedGuildId, state: State) -> list[TempRole]:
	"""List a guild's temporary role assignments, earliest expiry first.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The temporary role assignments.
	"""
	return await state.cases.temp_roles_for_guild(guild_id)
