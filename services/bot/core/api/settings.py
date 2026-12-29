"""``bot.api.settings``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import GuildLocale, GuildPrefix, LocaleOverride, Prefix

if TYPE_CHECKING:
	from core.api.client import ApiClient


class SettingsApi:
	"""Guild settings operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def prefix(self, guild_id: int) -> Prefix:
		"""Get a guild's prefix.

		Args:
			guild_id: The guild.

		Returns:
			The prefix. The default prefix for a new guild.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/prefix", Prefix)

	async def set_prefix(self, guild_id: int, value: Prefix) -> None:
		"""Set a guild's prefix.

		Args:
			guild_id: The guild.
			value: The new prefix.
		"""
		await self._client.send("PUT", f"/guilds/{guild_id}/settings/prefix", body=value)

	async def all_prefixes(self) -> list[GuildPrefix]:
		"""List every guild's prefix.

		Returns:
			The prefix of every guild the API knows.
		"""
		return await self._client.request("GET", "/settings/prefix", list[GuildPrefix])

	async def start_first_setup(self, guild_id: int) -> None:
		"""Have the dashboard offer its first setup for a guild the bot just joined. Guilds with settings are left alone.

		Args:
			guild_id: The guild.
		"""
		await self._client.send("POST", f"/guilds/{guild_id}/settings/first-setup")

	async def locale(self, guild_id: int) -> str | None:
		"""Get a guild's locale override.

		Args:
			guild_id: The guild.

		Returns:
			The locale. ``None`` if there is no override.
		"""
		return (await self._client.request("GET", f"/guilds/{guild_id}/settings/locale", LocaleOverride)).locale

	async def set_locale(self, guild_id: int, locale: str | None) -> None:
		"""Set a guild's locale override.

		Args:
			guild_id: The guild.
			locale: The locale. ``None`` removes the override.
		"""
		body = LocaleOverride(locale=locale)
		await self._client.send("PUT", f"/guilds/{guild_id}/settings/locale", body=body)

	async def all_locales(self) -> dict[int, str | None]:
		"""List every guild's locale override.

		Returns:
			The locale of every guild with an override, by guild ID.
		"""
		entries = await self._client.request("GET", "/settings/locale", list[GuildLocale])
		return {entry.guild_id: entry.locale for entry in entries}
