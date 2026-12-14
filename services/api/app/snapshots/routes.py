"""Snapshot routes for the Internal API."""

from __future__ import annotations

from api import ErrorCode, Snapshot, SnapshotCreate, Snowflake
from fastapi import APIRouter, Response

from app.auth import ManagedGuildId, State
from app.errors import ApiError

__all__ = ("dashboard", "internal")

internal = APIRouter(tags=["snapshots"])
dashboard = APIRouter(prefix="/guilds/{guild_id}/snapshots", tags=["snapshots"])


@internal.post("/guilds/{guild_id}/snapshots", status_code=201)
async def internal_create_snapshot(guild_id: Snowflake, body: SnapshotCreate, state: State) -> Snapshot:
	"""Save a snapshot of a guild under a new random code.

	\f
	Args:
		guild_id: The guild.
		body: The snapshot.
		state: The app state.

	Returns:
		The saved snapshot, with its code.
	"""
	return await state.snapshots.create(guild_id, body)


@internal.get("/snapshots/{code}")
async def internal_snapshot(code: str, state: State) -> Snapshot:
	"""Get a snapshot by its code, ignoring case.

	\f
	Args:
		code: The snapshot's code.
		state: The app state.

	Returns:
		The snapshot.

	Raises:
		ApiError: ``not_found`` if there is no snapshot with that code.
	"""
	snapshot = await state.snapshots.get(code)
	if snapshot is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such snapshot")
	return snapshot


@dashboard.get("")
async def dashboard_snapshots(guild_id: ManagedGuildId, state: State) -> list[Snapshot]:
	"""List a guild's snapshots, newest first.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		state: The app state.

	Returns:
		The guild's snapshots.
	"""
	return await state.snapshots.for_guild(guild_id)


@dashboard.get("/{code}")
async def dashboard_snapshot(guild_id: ManagedGuildId, code: str, state: State) -> Snapshot:
	"""Get a snapshot belonging to a guild by its code, ignoring case.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		code: The snapshot's code.
		state: The app state.

	Returns:
		The snapshot.

	Raises:
		ApiError: ``not_found`` if there is no snapshot with that code in the guild.
	"""
	snapshot = await state.snapshots.get(code)
	if snapshot is None or snapshot.guild_id != guild_id:
		raise ApiError(ErrorCode.NOT_FOUND, "no such snapshot")
	return snapshot


@dashboard.delete("/{code}", status_code=204)
async def dashboard_delete_snapshot(guild_id: ManagedGuildId, code: str, state: State) -> Response:
	"""Delete a snapshot belonging to a guild by its code, ignoring case.

	\f
	Args:
		guild_id: The guild. The caller must manage it.
		code: The snapshot's code.
		state: The app state.

	Returns:
		An empty response.

	Raises:
		ApiError: ``not_found`` if there is no snapshot with that code in the guild.
	"""
	if not await state.snapshots.delete(guild_id, code):
		raise ApiError(ErrorCode.NOT_FOUND, "no such snapshot")
	return Response(status_code=204)
