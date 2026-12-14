"""Internal routes for personal reminders."""

from __future__ import annotations

from api import ErrorCode, Reminder, ReminderCreate
from fastapi import APIRouter, Response

from app.auth import State
from app.errors import ApiError

__all__ = ("internal",)

internal = APIRouter(prefix="/reminders", tags=["reminders"])


@internal.get("/pending")
async def internal_pending_reminders(state: State) -> list[Reminder]:
	"""List all active reminders."""
	return await state.reminders.pending()


@internal.get("/{reminder_id}")
async def internal_get_reminder(reminder_id: int, state: State) -> Reminder:
	"""Get a reminder by ID."""
	rec = await state.reminders.get(reminder_id)
	if rec is None:
		raise ApiError(ErrorCode.NOT_FOUND, "no such reminder")
	return rec


@internal.post("", status_code=201)
async def internal_create_reminder(body: ReminderCreate, state: State) -> Reminder:
	"""Create a personal reminder."""
	return await state.reminders.create(body)


@internal.delete("/{reminder_id}", status_code=204)
async def internal_delete_reminder(reminder_id: int, state: State) -> Response:
	"""Delete a reminder after delivery."""
	await state.reminders.delete(reminder_id)
	return Response(status_code=204)
