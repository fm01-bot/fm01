"""The Discord REST calls the dashboard needs."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from api import DashboardUser, ErrorCode

from app.errors import ApiError

__all__ = ("REQUIRED_SCOPES", "DiscordClient", "OAuthTokenSet")

REQUIRED_SCOPES = frozenset({"identify", "guilds"})
_MAX_RATE_LIMIT_RETRY_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class OAuthTokenSet:
	"""A user's Discord OAuth2 tokens."""

	access_token: str
	refresh_token: str
	expires_at: datetime
	scopes: frozenset[str]


class DiscordClient:
	"""Calls Discord as the bot or as a signed-in user.

	Every method raises ``discord_unavailable`` if Discord fails.

	Args:
		http: The shared HTTP client.
		base_url: Discord's REST base URL.
		client_id: The OAuth2 application ID.
		client_secret: The OAuth2 client secret.
		bot_token: The bot's token.
	"""

	def __init__(self, http: httpx.AsyncClient, base_url: str, client_id: str, client_secret: str, bot_token: str):
		self._http = http
		self._base = base_url.rstrip("/")
		self._client_id = client_id
		self._client_secret = client_secret
		self._bot_token = bot_token
		self._bot_id: int | None = None

	async def exchange_code(self, code: str, redirect_uri: str) -> OAuthTokenSet:
		"""Trade an OAuth2 authorization code for the user's tokens.

		Args:
			code: The code Discord gave the dashboard.
			redirect_uri: The redirect URI the code was issued for.

		Returns:
			The user's tokens.

		Raises:
			ApiError: ``unauthorized`` if the code is bad, expired or already used.
		"""
		return await self._token({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri})

	async def refresh(self, refresh_token: str) -> OAuthTokenSet:
		"""Get new tokens with a refresh token.

		Args:
			refresh_token: The refresh token.

		Raises:
			ApiError: ``unauthorized`` if the refresh token is no longer valid.
		"""
		return await self._token({"grant_type": "refresh_token", "refresh_token": refresh_token})

	async def revoke(self, token: str) -> None:
		"""Revoke a token at Discord. Ignores failures.

		Args:
			token: The access or refresh token.
		"""
		try:
			await self._http.post(
				f"{self._base}/oauth2/token/revoke",
				data={"token": token},
				auth=(self._client_id, self._client_secret),
			)
		except httpx.HTTPError:
			pass

	async def current_user(self, access_token: str) -> DashboardUser:
		"""Get the profile of an access token's user.

		Returns:
			The user's profile.

		Raises:
			ApiError: ``unauthorized`` if Discord rejects the token.
		"""
		data = await self._get("/users/@me", f"Bearer {access_token}", user_call=True)
		return DashboardUser(
			id=data["id"], username=data["username"], global_name=data.get("global_name"), avatar=data.get("avatar")
		)

	async def current_user_guilds(self, access_token: str) -> list[dict[str, Any]]:
		"""List the guilds of an access token's user.

		Args:
			access_token: The user's access token.

		Returns:
			Discord's guild objects, each with ``id``, ``name``, ``icon``, ``owner`` and ``permissions``.

		Raises:
			ApiError: ``unauthorized`` if Discord rejects the token.
		"""
		return await self._get("/users/@me/guilds", f"Bearer {access_token}", user_call=True)

	async def bot_in_guild(self, guild_id: int) -> bool:
		"""Check whether the bot is a member of a guild.

		Returns:
			Whether the bot is a member of the guild.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/guilds/{guild_id}") is not None

	async def guild_channel(self, guild_id: int, channel_id: int) -> dict[str, Any] | None:
		"""Look up a channel as the bot, if it belongs to a guild.

		Args:
			guild_id: The guild the channel must belong to.
			channel_id: The channel.

		Returns:
			Discord's channel object, or ``None`` if the bot can't see the channel or it belongs to another guild.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		channel = await self._bot_get(f"/channels/{channel_id}")
		if channel is None or str(channel.get("guild_id")) != str(guild_id):
			return None
		return channel

	async def guild_channels(self, guild_id: int) -> list[dict[str, Any]] | None:
		"""List all channels of a guild as the bot.

		Args:
			guild_id: The guild.

		Returns:
			Discord's channel objects, or ``None`` if the bot isn't in it.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/guilds/{guild_id}/channels")

	async def guild_emoji(self, guild_id: int, emoji_id: int) -> dict[str, Any] | None:
		"""Look up a custom emoji of a guild as the bot.

		Args:
			guild_id: The guild.
			emoji_id: The emoji.

		Returns:
			Discord's emoji object, or ``None`` if the guild has no such emoji.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/guilds/{guild_id}/emojis/{emoji_id}")

	async def guild_emojis(self, guild_id: int) -> list[dict[str, Any]] | None:
		"""List all custom emojis of a guild as the bot.

		Args:
			guild_id: The guild.

		Returns:
			Discord's emoji objects, or ``None`` if the bot isn't in it.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/guilds/{guild_id}/emojis")

	async def guild(self, guild_id: int) -> dict[str, Any] | None:
		"""Look up a guild as the bot.

		Args:
			guild_id: The guild.

		Returns:
			Discord's guild object, with ``owner_id`` and ``roles``, or ``None`` if the bot isn't in it.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/guilds/{guild_id}")

	async def guild_member(self, guild_id: int, user_id: int) -> dict[str, Any] | None:
		"""Look up a member of a guild as the bot.

		Args:
			guild_id: The guild.
			user_id: The user.

		Returns:
			Discord's member object, with ``roles``, or ``None`` if the user isn't a member.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/guilds/{guild_id}/members/{user_id}")

	async def user(self, user_id: int) -> dict[str, Any] | None:
		"""Look up a Discord user by ID as the bot.

		Args:
			user_id: The user's ID.

		Returns:
			Discord's user object, or ``None`` if the user does not exist.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		return await self._bot_get(f"/users/{user_id}")

	async def create_guild_channel(self, guild_id: int, payload: dict[str, Any]) -> dict[str, Any]:
		"""Create a channel in a guild as the bot.

		Args:
			guild_id: The guild.
			payload: Discord's channel create payload (``name``, ``type``, ``permission_overwrites``).

		Returns:
			Discord's created channel object.

		Raises:
			ApiError: ``forbidden`` if the bot lacks Manage Channels, ``not_found`` if the bot isn't in the guild,
				``invalid_request`` on 400, ``discord_unavailable`` otherwise.
		"""
		return await self._bot_request("POST", f"/guilds/{guild_id}/channels", json=payload)

	async def delete_channel(self, channel_id: int) -> None:
		"""Delete a channel as the bot, ignoring missing-channel or permission errors."""
		try:
			await self._bot_request("DELETE", f"/channels/{channel_id}")
		except ApiError as exc:
			if exc.code not in (ErrorCode.NOT_FOUND, ErrorCode.FORBIDDEN):
				raise

	async def bot_user_id(self) -> int:
		"""Get the bot's own user ID, fetched once.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		if self._bot_id is None:
			user = await self._get("/users/@me", f"Bot {self._bot_token}", user_call=False)
			self._bot_id = int(user["id"])
		return self._bot_id

	async def _bot_get(self, path: str) -> Any:
		"""Send a GET request to Discord as the bot.

		Args:
			path: The path under the base URL.

		Returns:
			The JSON body, or ``None`` if Discord answers 403 or 404.

		Raises:
			ApiError: ``discord_unavailable`` if Discord fails.
		"""
		try:
			return await self._get(path, f"Bot {self._bot_token}", user_call=False)
		except ApiError as exc:
			# Discord answers 403 (Missing Access) for a resource the bot can't see, and 404 for an unknown one.
			if exc.code in (ErrorCode.FORBIDDEN, ErrorCode.NOT_FOUND):
				return None
			raise

	async def _token(self, form: dict[str, str]) -> OAuthTokenSet:
		"""Call the OAuth2 token endpoint.

		Args:
			form: The token request body: ``grant_type`` and the fields that grant needs.

		Returns:
			The tokens Discord returned.

		Raises:
			ApiError: ``unauthorized`` if Discord answers 400 or 401.
		"""
		try:
			response = await self._http.post(
				f"{self._base}/oauth2/token", data=form, auth=(self._client_id, self._client_secret)
			)
		except httpx.HTTPError as exc:
			raise ApiError(ErrorCode.DISCORD_UNAVAILABLE, "Discord could not be reached") from exc
		if response.status_code in (400, 401):
			raise ApiError(ErrorCode.UNAUTHORIZED, "Discord rejected the authorization")
		if response.is_error:
			raise ApiError(ErrorCode.DISCORD_UNAVAILABLE, f"Discord answered {response.status_code}")
		data = response.json()
		return OAuthTokenSet(
			access_token=data["access_token"],
			refresh_token=data["refresh_token"],
			expires_at=datetime.now(UTC) + timedelta(seconds=int(data["expires_in"])),
			scopes=frozenset(str(data.get("scope", "")).split()),
		)

	async def _bot_request(self, method: str, path: str, *, json: dict[str, Any] | None = None) -> Any:
		"""Send a non-GET request to Discord as the bot, retrying short 429s once."""
		headers = {"Authorization": f"Bot {self._bot_token}"}
		for attempt in range(2):
			try:
				response = await self._http.request(method, f"{self._base}{path}", headers=headers, json=json)
			except httpx.HTTPError as exc:
				raise ApiError(ErrorCode.DISCORD_UNAVAILABLE, "Discord could not be reached") from exc
			if response.status_code == 429 and attempt == 0:
				delay = _retry_after_seconds(response)
				if delay is not None and delay <= _MAX_RATE_LIMIT_RETRY_SECONDS:
					await asyncio.sleep(delay)
					continue
			break
		if response.status_code == 400:
			raise ApiError(ErrorCode.INVALID_REQUEST, "Discord rejected the request")
		if response.status_code == 403:
			raise ApiError(ErrorCode.FORBIDDEN, "Discord denied the bot access")
		if response.status_code == 404:
			raise ApiError(ErrorCode.NOT_FOUND)
		if response.is_error:
			raise ApiError(ErrorCode.DISCORD_UNAVAILABLE, f"Discord answered {response.status_code}")
		return None if response.status_code == 204 else response.json()

	async def _get(self, path: str, authorization: str, *, user_call: bool) -> Any:
		"""Send a GET request to Discord.

		Args:
			path: The path under the base URL.
			authorization: The ``Authorization`` header value.
			user_call: Whether the call uses a user's token instead of the bot's.

		Returns:
			The JSON body.

		Raises:
			ApiError: ``unauthorized`` on a 401 for user calls. ``forbidden`` on a 403 and ``not_found`` on a 404 for
				bot calls.
		"""
		for attempt in range(2):
			try:
				response = await self._http.get(f"{self._base}{path}", headers={"Authorization": authorization})
			except httpx.HTTPError as exc:
				raise ApiError(ErrorCode.DISCORD_UNAVAILABLE, "Discord could not be reached") from exc
			if response.status_code == 429 and attempt == 0:
				delay = _retry_after_seconds(response)
				if delay is not None and delay <= _MAX_RATE_LIMIT_RETRY_SECONDS:
					await asyncio.sleep(delay)
					continue
			break
		if response.status_code == 401 and user_call:
			raise ApiError(ErrorCode.UNAUTHORIZED, "Discord no longer accepts this sign-in")
		if response.status_code == 403 and not user_call:
			raise ApiError(ErrorCode.FORBIDDEN, "Discord denied the bot access")
		if response.status_code == 404 and not user_call:
			raise ApiError(ErrorCode.NOT_FOUND)
		if response.is_error:
			raise ApiError(ErrorCode.DISCORD_UNAVAILABLE, f"Discord answered {response.status_code}")
		return response.json()


def _retry_after_seconds(response: httpx.Response) -> float | None:
	raw = response.headers.get("Retry-After")
	if raw is None:
		try:
			body = response.json()
		except ValueError:
			return None
		raw = body.get("retry_after") if isinstance(body, dict) else None
	if raw is None:
		return None
	try:
		delay = float(raw)
	except (TypeError, ValueError):
		return None
	return delay if delay >= 0 else None
