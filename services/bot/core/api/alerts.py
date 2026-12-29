"""``bot.api.alerts``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api import (
	AlertAccount,
	AlertBaseline,
	AlertCreate,
	AlertEnabled,
	AlertMedia,
	MediaAlert,
	RemovedAlerts,
	ResolvedAlertAccount,
)
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class AlertsApi:
	"""Media alert operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def accounts(self) -> list[AlertAccount]:
		"""List the accounts that at least one enabled alert follows, each once.

		Returns:
			The accounts.
		"""
		return await self._client.request("GET", "/alerts/accounts", list[AlertAccount])

	async def resolve_account(self, platform: str, channel_account: str, account_id: str, account_name: str) -> None:
		"""Record an account's ID and name on every alert that follows it and has none yet.

		Args:
			platform: The platform.
			channel_account: The account as the alerts have it.
			account_id: The platform's ID for the account.
			account_name: The account's display name.
		"""
		body = ResolvedAlertAccount(
			platform=platform, channel_account=channel_account, account_id=account_id, account_name=account_name
		)
		await self._client.send("PUT", "/alerts/accounts", body=body)

	async def subscribers(self, platform: str, channel_account: str, account_id: str) -> list[MediaAlert]:
		"""List the enabled alerts that follow an account.

		Args:
			platform: The platform.
			channel_account: Matches alerts with this ``channel_account``.
			account_id: Also matches alerts with this ``account_id``.

		Returns:
			The alerts.
		"""
		return await self._client.request(
			"GET",
			"/alerts/subscribers",
			list[MediaAlert],
			platform=platform,
			channel_account=channel_account,
			account_id=account_id,
		)

	async def set_baseline(self, platform: str, channel_account: str, account_id: str, media_id: str) -> None:
		"""Set a baseline on every enabled alert on an account that has none yet.

		Args:
			platform: The platform.
			channel_account: Matches alerts with this ``channel_account``.
			account_id: Also matches alerts with this ``account_id``.
			media_id: The media ID to record.
		"""
		body = AlertBaseline(
			platform=platform, channel_account=channel_account, account_id=account_id, media_id=media_id
		)
		await self._client.send("POST", "/alerts/baseline", body=body)

	async def set_last_media(self, alert_id: int, media_id: str) -> None:
		"""Record the newest upload an alert has seen.

		Args:
			alert_id: The alert.
			media_id: The upload.
		"""
		await self._client.send("PUT", f"/alerts/{alert_id}/last-media", body=AlertMedia(media_id=media_id))

	async def for_guild(self, guild_id: int) -> list[MediaAlert]:
		"""List a guild's alerts, oldest first.

		Args:
			guild_id: The guild.

		Returns:
			The alerts.
		"""
		return await self._client.request("GET", f"/guilds/{guild_id}/alerts", list[MediaAlert])

	async def add(self, guild_id: int, alert: AlertCreate) -> MediaAlert:
		"""Add an alert, or enable it again and update its account if the guild has it.

		Args:
			guild_id: The guild.
			alert: The alert.

		Returns:
			The stored alert.

		Raises:
			ApiError: ``alert_limit`` if the guild has the most alerts it may.
		"""
		return await self._client.request("POST", f"/guilds/{guild_id}/alerts", MediaAlert, body=alert)

	async def remove(self, guild_id: int, alert_id: int) -> bool:
		"""Remove an alert.

		Args:
			guild_id: The guild.
			alert_id: The alert.

		Returns:
			Whether the guild had such an alert.
		"""
		return await or_none(self._client.send("DELETE", f"/guilds/{guild_id}/alerts/{alert_id}")) is not None

	async def remove_account(self, guild_id: int, platform: str, account: str) -> int:
		"""Remove a guild's alerts that follow an account, ignoring case.

		Args:
			guild_id: The guild.
			platform: The platform.
			account: Matches the alerts' ``channel_account`` or ``account_id``.

		Returns:
			How many alerts were removed.
		"""
		path = f"/guilds/{guild_id}/alerts"
		return (await self._client.request("DELETE", path, RemovedAlerts, platform=platform, account=account)).removed

	async def set_enabled(self, guild_id: int, alert_id: int, enabled: bool) -> bool:
		"""Turn an alert on or off.

		Args:
			guild_id: The guild.
			alert_id: The alert.
			enabled: Whether it is on.

		Returns:
			Whether the guild had such an alert.
		"""
		path = f"/guilds/{guild_id}/alerts/{alert_id}/enabled"
		body = AlertEnabled(enabled=enabled)
		return await or_none(self._client.request("PUT", path, MediaAlert, body=body)) is not None
