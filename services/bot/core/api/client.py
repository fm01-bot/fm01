"""`ApiClient`: the HTTP session, request headers and error mapping every domain shares."""

from __future__ import annotations

import logging
from typing import Any, TypeVar

import aiohttp
from pydantic import BaseModel, TypeAdapter, ValidationError

from api import ErrorBody, ErrorCode
from core.api.actor import actor_id_var
from core.api.afk import AfkApi
from core.api.alerts import AlertsApi
from core.api.automod import AutoModApi
from core.api.autorole import AutoRoleApi
from core.api.bear_trap import BearTrapApi
from core.api.blacklist import BlacklistApi
from core.api.cases import CasesApi
from core.api.defense import DefenseApi
from core.api.economy import EconomyApi
from core.api.errors import ApiError, ApiUnavailable, InsufficientFunds, SuggestionClosed, SuggestionsDisabled
from core.api.giveaways import GiveawaysApi
from core.api.greetings import GreetingsApi
from core.api.levels import LevelsApi
from core.api.log import LogApi
from core.api.reaction_roles import ReactionRolesApi
from core.api.server_utils import ServerUtilsApi
from core.api.settings import SettingsApi
from core.api.shop import ShopApi
from core.api.snapshots import SnapshotsApi
from core.api.starboard import StarboardApi
from core.api.suggestions import SuggestionsApi
from core.api.tickets import TicketsApi

logger = logging.getLogger(__name__)

M = TypeVar("M")

ORIGIN_HEADER = "X-Fm01-Origin"
ACTOR_HEADER = "X-Fm01-Actor"


class ApiClient:
	"""One HTTP session to the Internal API, shared by every cog.

	Args:
		base_url: The API's base URL, e.g. ``http://api:8000``.
		token: ``API_INTERNAL_TOKEN``.
		origin: This bot instance's ID, sent as ``X-Fm01-Origin``.
		timeout: Seconds before a request counts as failed.
	"""

	def __init__(self, base_url: str, token: str, origin: str, *, timeout: float = 10) -> None:
		self._base = base_url.rstrip("/") + "/internal"
		self._headers = {"Authorization": f"Bearer {token}", ORIGIN_HEADER: origin}
		self._timeout = aiohttp.ClientTimeout(total=timeout)
		self._session: aiohttp.ClientSession | None = None
		self.economy = EconomyApi(self)
		self.settings = SettingsApi(self)
		self.bear_trap = BearTrapApi(self)
		self.starboard = StarboardApi(self)
		self.reaction_roles = ReactionRolesApi(self)
		self.suggestions = SuggestionsApi(self)
		self.greetings = GreetingsApi(self)
		self.automod = AutoModApi(self)
		self.autorole = AutoRoleApi(self)
		self.defense = DefenseApi(self)
		self.server_utils = ServerUtilsApi(self)
		self.log = LogApi(self)
		self.cases = CasesApi(self)
		self.tickets = TicketsApi(self)
		self.levels = LevelsApi(self)
		self.afk = AfkApi(self)
		self.snapshots = SnapshotsApi(self)
		self.shop = ShopApi(self)
		self.giveaways = GiveawaysApi(self)
		self.alerts = AlertsApi(self)
		self.blacklist = BlacklistApi(self)

	async def ping(self) -> None:
		"""Check that the API is up, e.g. to time a round trip.

		Raises:
			ApiUnavailable: The API couldn't be reached or isn't healthy.
		"""
		session = self._open()
		url = self._base.removesuffix("/internal") + "/health"
		try:
			async with session.get(url) as resp:
				status = resp.status
		except (aiohttp.ClientError, TimeoutError) as exc:
			raise ApiUnavailable(f"GET /health: {exc!r}") from exc
		if status != 200:
			raise ApiUnavailable(f"GET /health: HTTP {status}")

	def _open(self) -> aiohttp.ClientSession:
		"""Get the HTTP session, opening a new one if there is none.

		Returns:
			The session.
		"""
		if self._session is None or self._session.closed:
			self._session = aiohttp.ClientSession(headers=self._headers, timeout=self._timeout)
		return self._session

	async def close(self) -> None:
		"""Close the HTTP session. The next request opens a new one."""
		if self._session and not self._session.closed:
			await self._session.close()

	async def request(
		self, method: str, path: str, result: type[M], *, body: BaseModel | None = None, **params: Any
	) -> M:
		"""Send one request and parse the response.

		Args:
			method: The HTTP method.
			path: The path under ``/internal``.
			result: The type to parse the response as.
			body: The JSON body, if any.
			**params: Query parameters.

		Returns:
			The parsed response.

		Raises:
			ApiUnavailable: The API couldn't be reached, failed (5xx), or answered with something unparsable.
			InsufficientFunds: The API answered ``insufficient_funds``.
			SuggestionsDisabled: The API answered ``suggestions_disabled``.
			SuggestionClosed: The API answered ``suggestion_closed``.
			ValueError: The API answered ``same_account`` or ``invalid_request``.
			ApiError: Any other refusal.
		"""
		data = await self.send(method, path, body=body, **params)
		try:
			return TypeAdapter(result).validate_json(data)
		except ValidationError as exc:
			raise ApiUnavailable(f"{method} {path}: unexpected response") from exc

	async def send(
		self, method: str, path: str, *, body: BaseModel | None = None, exclude_unset: bool = False, **params: Any
	) -> bytes:
		"""Send one request without parsing the response.

		Args:
			method: The HTTP method.
			path: The path under ``/internal``.
			body: The JSON body, if any.
			exclude_unset: Leave fields out of ``body`` that weren't set, for partial updates (``PATCH``).
			**params: Query parameters.

		Returns:
			The raw response body.

		Raises:
			ApiUnavailable: The API couldn't be reached or failed (5xx).
			InsufficientFunds: The API answered ``insufficient_funds``.
			ValueError: The API answered ``same_account`` or ``invalid_request``.
			ApiError: Any other refusal.
		"""
		session = self._open()
		payload = body.model_dump(mode="json", exclude_unset=exclude_unset) if body is not None else None
		actor = actor_id_var.get()
		headers = {ACTOR_HEADER: str(actor)} if actor is not None else None
		try:
			async with session.request(
				method, self._base + path, json=payload, params=params or None, headers=headers
			) as resp:
				data = await resp.read()
				status = resp.status
		except (aiohttp.ClientError, TimeoutError) as exc:
			raise ApiUnavailable(f"{method} {path}: {exc!r}") from exc

		if status >= 500:
			raise ApiUnavailable(f"{method} {path}: HTTP {status}")
		if status >= 400:
			raise _refusal(status, data, f"{method} {path}")
		return data


def _refusal(status: int, data: bytes, what: str) -> Exception:
	"""Map a 4xx response to an exception.

	Args:
		status: The HTTP status.
		data: The response body.
		what: The method and path, for messages.

	Returns:
		The exception to raise. See `ApiClient.send`.
	"""
	try:
		body = ErrorBody.model_validate_json(data)
	except ValidationError:
		return ApiUnavailable(f"{what}: HTTP {status} without an error body")
	match body.code:
		case ErrorCode.INSUFFICIENT_FUNDS:
			return InsufficientFunds()
		case ErrorCode.SAME_ACCOUNT | ErrorCode.INVALID_REQUEST:
			return ValueError(body.message)
		case ErrorCode.SUGGESTIONS_DISABLED:
			return SuggestionsDisabled()
		case ErrorCode.SUGGESTION_CLOSED:
			return SuggestionClosed()
		case ErrorCode.UNAUTHORIZED:
			logger.error("The API rejected API_INTERNAL_TOKEN")
			return ApiUnavailable(f"{what}: {body.message}")
		case _:
			return ApiError(status, body)
