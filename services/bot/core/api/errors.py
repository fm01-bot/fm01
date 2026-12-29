"""What an API request can raise."""

from __future__ import annotations

from collections.abc import Awaitable

from api import ErrorBody, ErrorCode


class ApiUnavailable(Exception):
	"""The API couldn't be reached or failed. The operation's outcome is unknown."""


class ApiError(Exception):
	"""The API refused the request for a reason the caller didn't expect.

	Args:
		status: The HTTP status.
		body: The error the API returned.
	"""

	def __init__(self, status: int, body: ErrorBody) -> None:
		super().__init__(f"{status} {body.code}: {body.message}")
		self.status = status
		self.code = body.code
		self.message = body.message


class InsufficientFunds(Exception):
	"""The wallet doesn't hold enough money for the operation."""


class SuggestionsDisabled(Exception):
	"""The guild has no suggestions channel, so nobody can make a suggestion."""


class SuggestionClosed(Exception):
	"""The suggestion already has a decision, so it takes no more votes."""


async def or_none[M](request: Awaitable[M]) -> M | None:
	"""Await a request, turning ``not_found`` into ``None``.

	Args:
		request: The request.

	Returns:
		The result, or ``None`` if the API answered ``not_found``.

	Raises:
		ApiError: Any other refusal.
	"""
	try:
		return await request
	except ApiError as exc:
		if exc.code is ErrorCode.NOT_FOUND:
			return None
		raise
