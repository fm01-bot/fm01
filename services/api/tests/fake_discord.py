"""A stand-in for Discord's REST API, served to the app through an `httpx.MockTransport`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class FakeDiscord:
	"""Just enough of Discord's REST API for the dashboard: OAuth2, the current user, guild and channel lookups."""

	codes: dict[str, str] = field(default_factory=dict)
	"""Authorization code -> access token it grants."""
	users: dict[str, dict[str, Any]] = field(default_factory=dict)
	"""Access token -> user object."""
	users_by_id: dict[int, dict[str, Any]] = field(default_factory=dict)
	"""User ID -> user object returned by ``GET /users/{user_id}``."""
	guilds: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
	"""Access token -> ``/users/@me/guilds`` entries."""
	bot_guilds: set[int] = field(default_factory=set)
	channels: dict[int, dict[str, Any]] = field(default_factory=dict)
	"""Channel ID -> channel object the bot can see."""
	next_channel_id: int = 900_000
	"""ID assigned to channels created through ``POST /guilds/{guild_id}/channels``."""
	created_channels: list[dict[str, Any]] = field(default_factory=list)
	deleted_channel_ids: list[int] = field(default_factory=list)
	emojis: dict[int, set[int]] = field(default_factory=dict)
	"""Guild ID -> IDs of its custom emojis."""
	emoji_objects: dict[int, list[dict[str, Any]]] = field(default_factory=dict)
	"""Optional Guild ID -> full emoji objects returned by ``GET /guilds/{guild_id}/emojis``."""
	bot_id: int = 999
	roles: dict[int, list[dict[str, Any]]] = field(default_factory=dict)
	"""Guild ID -> its role objects."""
	owners: dict[int, int] = field(default_factory=dict)
	"""Guild ID -> its owner's user ID."""
	guild_locales: dict[int, str] = field(default_factory=dict)
	"""Guild ID -> preferred_locale."""
	guild_features: dict[int, list[str]] = field(default_factory=dict)
	"""Guild ID -> Discord feature flags (e.g. 'COMMUNITY')."""
	guild_mfa_levels: dict[int, int] = field(default_factory=dict)
	"""Guild ID -> MFA level (0 = none, 1 = elevated)."""
	members: dict[tuple[int, int], list[int]] = field(default_factory=dict)
	"""(Guild ID, user ID) -> the member's role IDs."""
	scope: str = "identify guilds"
	calls: list[str] = field(default_factory=list)
	revoked: list[str] = field(default_factory=list)

	def handler(self, request: httpx.Request) -> httpx.Response:
		path = request.url.path.removeprefix("/api/v10")
		self.calls.append(f"{request.method} {path}")
		if path == "/oauth2/token":
			form = dict(httpx.QueryParams(request.content.decode()))
			if form["grant_type"] == "authorization_code":
				access = self.codes.get(form["code"])
			else:
				access = form["refresh_token"].removeprefix("refresh-")
			if access is None:
				return httpx.Response(400, json={"error": "invalid_grant"})
			return httpx.Response(
				200,
				json={
					"access_token": access,
					"refresh_token": f"refresh-{access}",
					"expires_in": 604800,
					"scope": self.scope,
				},
			)
		if path == "/oauth2/token/revoke":
			self.revoked.append(dict(httpx.QueryParams(request.content.decode()))["token"])
			return httpx.Response(200, json={})
		auth = request.headers.get("Authorization", "")
		if path == "/users/@me" and auth.startswith("Bot "):
			return httpx.Response(200, json={"id": str(self.bot_id), "username": "fm01"})
		if (
			path.startswith("/users/")
			and path != "/users/@me"
			and not path.startswith("/users/@me/")
			and auth.startswith("Bot ")
		):
			user = self.users_by_id.get(int(path.removeprefix("/users/")))
			return httpx.Response(200, json=user) if user else httpx.Response(404, json={})
		if path == "/users/@me":
			user = self.users.get(auth.removeprefix("Bearer "))
			return httpx.Response(200, json=user) if user else httpx.Response(401, json={})
		if path == "/users/@me/guilds":
			guilds = self.guilds.get(auth.removeprefix("Bearer "))
			return httpx.Response(200, json=guilds) if guilds is not None else httpx.Response(401, json={})
		if path.startswith("/channels/") and auth.startswith("Bot "):
			channel_id = int(path.removeprefix("/channels/"))
			if request.method == "DELETE":
				self.deleted_channel_ids.append(channel_id)
				self.channels.pop(channel_id, None)
				return httpx.Response(200, json={})
			channel = self.channels.get(channel_id)
			return httpx.Response(200, json=channel) if channel else httpx.Response(404, json={})
		if path.startswith("/guilds/") and path.endswith("/channels") and auth.startswith("Bot "):
			guild_id = int(path.removeprefix("/guilds/").removesuffix("/channels"))
			if guild_id not in self.bot_guilds:
				return httpx.Response(403, json={})
			if request.method == "POST":
				payload = json.loads(request.content.decode())
				cid = self.next_channel_id
				self.next_channel_id += 1
				channel = {"id": str(cid), "guild_id": str(guild_id), **payload}
				self.channels[cid] = channel
				self.created_channels.append(channel)
				return httpx.Response(201, json=channel)
			channels = [c for c in self.channels.values() if str(c.get("guild_id")) == str(guild_id)]
			return httpx.Response(200, json=channels)
		if path.startswith("/guilds/") and path.endswith("/emojis") and auth.startswith("Bot "):
			guild_id = int(path.removeprefix("/guilds/").removesuffix("/emojis"))
			if guild_id not in self.bot_guilds:
				return httpx.Response(403, json={})
			if guild_id in self.emoji_objects:
				return httpx.Response(200, json=self.emoji_objects[guild_id])
			emojis = [
				{"id": str(eid), "name": f"emoji_{eid}", "animated": False, "available": True}
				for eid in sorted(self.emojis.get(guild_id, set()))
			]
			return httpx.Response(200, json=emojis)
		if path.startswith("/guilds/") and "/emojis/" in path and auth.startswith("Bot "):
			guild, emoji = path.removeprefix("/guilds/").split("/emojis/")
			if int(emoji) in self.emojis.get(int(guild), set()):
				return httpx.Response(200, json={"id": emoji})
			return httpx.Response(404, json={})
		if path.startswith("/guilds/") and "/members/" in path and auth.startswith("Bot "):
			guild, user = (int(part) for part in path.removeprefix("/guilds/").split("/members/"))
			role_ids = self.members.get((guild, user))
			if role_ids is None:
				return httpx.Response(404, json={})
			return httpx.Response(200, json={"user": {"id": str(user)}, "roles": [str(r) for r in role_ids]})
		if path.startswith("/guilds/") and auth.startswith("Bot "):
			guild_id = int(path.removeprefix("/guilds/"))
			if guild_id in self.bot_guilds:
				owner = str(self.owners.get(guild_id, 0))
				return httpx.Response(
					200,
					json={
						"id": str(guild_id),
						"owner_id": owner,
						"roles": self.roles.get(guild_id, []),
						"preferred_locale": self.guild_locales.get(guild_id, "en-US"),
						"features": self.guild_features.get(guild_id, []),
						"mfa_level": self.guild_mfa_levels.get(guild_id, 0),
					},
				)
			return httpx.Response(403, json={})
		return httpx.Response(404, json={})
