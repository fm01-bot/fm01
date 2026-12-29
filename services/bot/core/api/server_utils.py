"""``bot.api.server_utils``."""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from api import (
	GuildNamedayConfig,
	GuildServerStats,
	NamedayConfig,
	NamedaySentDate,
	Reminder,
	ReminderCreate,
	ServerStatsConfig,
)
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class ServerUtilsApi:
	"""Server stats channels, personal reminders, and Hungarian Community name-day operations."""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def all_stats(self) -> list[GuildServerStats]:
		return await self._client.request("GET", "/settings/server-stats", list[GuildServerStats])

	async def get_stats(self, guild_id: int) -> ServerStatsConfig:
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/server-stats", ServerStatsConfig)

	async def set_stats(self, guild_id: int, config: ServerStatsConfig) -> ServerStatsConfig:
		return await self._client.request(
			"PUT", f"/guilds/{guild_id}/settings/server-stats", ServerStatsConfig, body=config
		)

	async def pending_reminders(self) -> list[Reminder]:
		return await self._client.request("GET", "/reminders/pending", list[Reminder])

	async def get_reminder(self, reminder_id: int) -> Reminder | None:
		return await or_none(self._client.request("GET", f"/reminders/{reminder_id}", Reminder))

	async def create_reminder(self, body: ReminderCreate) -> Reminder:
		return await self._client.request("POST", "/reminders", Reminder, body=body)

	async def delete_reminder(self, reminder_id: int) -> None:
		await self._client.send("DELETE", f"/reminders/{reminder_id}")

	async def all_namedays(self) -> list[GuildNamedayConfig]:
		return await self._client.request("GET", "/settings/namedays", list[GuildNamedayConfig])

	async def get_namedays(self, guild_id: int) -> NamedayConfig:
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/namedays", NamedayConfig)

	async def set_namedays(self, guild_id: int, config: NamedayConfig) -> NamedayConfig:
		return await self._client.request("PUT", f"/guilds/{guild_id}/settings/namedays", NamedayConfig, body=config)

	async def mark_nameday_sent(self, guild_id: int, sent_date: datetime.date) -> None:
		await self._client.send(
			"POST", f"/guilds/{guild_id}/settings/namedays/sent", body=NamedaySentDate(sent_date=sent_date)
		)
