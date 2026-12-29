"""The Discord user the bot acts for, sent with every Internal API request."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

actor_id_var: ContextVar[int | None] = ContextVar("api_actor_id", default=None)


def current_api_actor() -> int | None:
	"""Return the Discord user ID bound to Internal API requests in this context, if any."""
	return actor_id_var.get()


@contextmanager
def api_actor(actor_id: int | None) -> Generator[None]:
	"""Bind ``X-Fm01-Actor`` for Internal API requests in this block, restoring the prior value on exit.

	Args:
		actor_id: Acting Discord user ID, or ``None`` to clear an inherited actor.
	"""
	token = actor_id_var.set(actor_id)
	try:
		yield
	finally:
		actor_id_var.reset(token)
