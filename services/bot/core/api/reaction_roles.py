"""``bot.api.reaction_roles``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from api import GuildReactionRoles, PanelMessage, ReactionRolePanel

if TYPE_CHECKING:
	from core.api.client import ApiClient


class ReactionRolesApi:
	"""Reaction role panels and the bot's panel messages. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	@staticmethod
	def _path(guild_id: int, name: str | None = None) -> str:
		path = f"/guilds/{guild_id}/settings/reaction-roles"
		return path if name is None else f"{path}/{name}"

	async def _panel(self, method: str, path: str, body: BaseModel) -> ReactionRolePanel:
		return await self._client.request(method, path, ReactionRolePanel, body=body)  # ty: ignore[invalid-argument-type]

	async def panels(self, guild_id: int) -> list[ReactionRolePanel]:
		"""List a guild's panels, by name."""
		return await self._client.request("GET", self._path(guild_id), list[ReactionRolePanel])

	async def all(self) -> dict[int, list[ReactionRolePanel]]:
		"""List the panels of every guild that has any, by guild ID."""
		entries = await self._client.request("GET", "/settings/reaction-roles", list[GuildReactionRoles])
		return {entry.guild_id: entry.panels for entry in entries}

	async def create(self, guild_id: int, panel: ReactionRolePanel) -> ReactionRolePanel:
		"""Add a panel to a guild.

		Raises:
			ApiError: ``reaction_role_limit`` or ``reaction_role_name_taken``.
		"""
		return await self._panel("POST", self._path(guild_id), panel)

	async def replace(self, guild_id: int, name: str, panel: ReactionRolePanel) -> ReactionRolePanel:
		"""Replace a panel's configuration, possibly renaming it. Its kind can't change.

		Raises:
			ApiError: ``not_found`` or ``reaction_role_name_taken``.
			ValueError: The kind differs.
		"""
		return await self._panel("PUT", self._path(guild_id, name), panel)

	async def delete(self, guild_id: int, name: str) -> None:
		"""Remove a panel.

		Raises:
			ApiError: ``not_found`` if the guild has no such panel.
		"""
		await self._client.send("DELETE", self._path(guild_id, name))

	async def set_message(self, guild_id: int, name: str, message: tuple[int | None, int | None]) -> ReactionRolePanel:
		"""Record the panel message the bot posted. ``(None, None)`` records that it removed it.

		Raises:
			ApiError: ``not_found`` if the guild has no such panel.
		"""
		channel_id, message_id = message
		body = PanelMessage(message_channel_id=channel_id, message_id=message_id)
		return await self._panel("PUT", f"{self._path(guild_id, name)}/message", body)
