"""Wire models for server stats channels, personal reminders, and Hungarian Community name days."""

import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from api.snowflake import Snowflake

__all__ = (
	"MAX_STATS_CHANNELS",
	"MAX_USER_REMINDERS",
	"NAMEDAY_SETTING",
	"STATS_SETTING",
	"DashboardServerStatsConfig",
	"DashboardStatsChannel",
	"GuildNamedayConfig",
	"GuildServerStats",
	"NamedayConfig",
	"NamedaySentDate",
	"Reminder",
	"ReminderCreate",
	"ServerStatsConfig",
	"StatsChannel",
	"StatsMetric",
)

STATS_SETTING = "server_stats"
NAMEDAY_SETTING = "namedays"
MAX_STATS_CHANNELS = 5
MAX_USER_REMINDERS = 25

StatsMetric = Literal["members", "humans", "bots", "online", "roles", "channels", "boosts"]


class StatsChannel(BaseModel):
	"""One server-statistics voice channel counter."""

	channel_id: Snowflake
	metric: StatsMetric
	template: str = Field(min_length=1, max_length=100)


class DashboardStatsChannel(BaseModel):
	"""A server-statistics counter submitted from the dashboard. Omitting ``channel_id`` creates a new voice channel."""

	channel_id: Snowflake | None = None
	metric: StatsMetric
	template: str = Field(min_length=1, max_length=100)

	@model_validator(mode="after")
	def _require_count_placeholder(self) -> Self:
		if "{count}" not in self.template:
			raise ValueError("template must include {count}")
		return self


class ServerStatsConfig(BaseModel):
	"""A guild's configured server stats channels."""

	channels: Annotated[list[StatsChannel], Field(max_length=MAX_STATS_CHANNELS)] = []

	@model_validator(mode="after")
	def _unique_channels(self) -> Self:
		ids = [c.channel_id for c in self.channels]
		if len(set(ids)) != len(ids):
			raise ValueError("each channel can appear at most once in server stats")
		return self


class DashboardServerStatsConfig(BaseModel):
	"""Server stats configuration written by the dashboard; entries without ``channel_id`` create locked voice channels."""

	channels: Annotated[list[DashboardStatsChannel], Field(max_length=MAX_STATS_CHANNELS)] = []

	@model_validator(mode="after")
	def _unique_channels(self) -> Self:
		ids = [c.channel_id for c in self.channels if c.channel_id is not None]
		if len(set(ids)) != len(ids):
			raise ValueError("each channel can appear at most once in server stats")
		return self


class GuildServerStats(ServerStatsConfig):
	"""Server stats configuration with its guild ID."""

	guild_id: Snowflake


class ReminderCreate(BaseModel):
	"""A personal reminder to schedule."""

	user_id: Snowflake
	guild_id: Snowflake | None = None
	channel_id: Snowflake
	message_url: str | None = None
	content: str = Field(min_length=1, max_length=1000)
	remind_at: datetime.datetime


class Reminder(ReminderCreate):
	"""A stored personal reminder."""

	id: int
	created_at: datetime.datetime


class NamedayConfig(BaseModel):
	"""Daily Hungarian name-day announcement settings for a guild."""

	enabled: bool = False
	channel_id: Snowflake | None = None
	message: str | None = Field(default=None, max_length=500)
	last_sent_date: datetime.date | None = None


class GuildNamedayConfig(NamedayConfig):
	"""Name-day configuration with its guild ID."""

	guild_id: Snowflake


class NamedaySentDate(BaseModel):
	"""Records the latest calendar date a guild received its name-day announcement."""

	sent_date: datetime.date
