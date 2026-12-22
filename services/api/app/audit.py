"""Request-scoped audit actor propagation via ContextVar and pure ASGI middleware."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar, Token

from starlette.types import ASGIApp, Receive, Scope, Send

__all__ = ("ActorScopeMiddleware", "actor_scope", "get_actor", "reset_actor", "set_actor")

_actor_id: ContextVar[int | None] = ContextVar("actor_id", default=None)


def get_actor() -> int | None:
	"""Get the acting Discord user ID for the current async context.

	Returns:
		The actor's Discord user ID, or ``None`` for an automated write.
	"""
	return _actor_id.get()


def set_actor(actor_id: int | None) -> Token[int | None]:
	"""Set the acting Discord user ID in the current async context.

	Args:
		actor_id: The actor's Discord user ID, or ``None`` to clear it.

	Returns:
		A token that restores the previous value via `reset_actor`.
	"""
	return _actor_id.set(actor_id)


def reset_actor(token: Token[int | None]) -> None:
	"""Restore the acting Discord user ID from a prior `set_actor` call.

	Args:
		token: The token returned by `set_actor`.
	"""
	_actor_id.reset(token)


@contextmanager
def actor_scope(actor_id: int | None) -> Generator[None]:
	"""Bind ``actor_id`` for the duration of a block and restore the prior value on exit.

	Args:
		actor_id: The actor's Discord user ID, or ``None``.

	Yields:
		Nothing.
	"""
	token = set_actor(actor_id)
	try:
		yield
	finally:
		reset_actor(token)


class ActorScopeMiddleware:
	"""Pure ASGI middleware that isolates and resets the request's audit actor.

	Args:
		app: The wrapped ASGI application.
	"""

	def __init__(self, app: ASGIApp) -> None:
		self.app = app

	async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
		"""Clear any inherited actor before handling a request and restore it on exit."""
		token = set_actor(None)
		try:
			await self.app(scope, receive, send)
		finally:
			reset_actor(token)
