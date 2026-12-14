"""Autorole: the roles the bot grants every member who joins a guild."""

from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from api.snowflake import Snowflake

__all__ = ("AUTOROLE_SETTING", "MAX_AUTOROLES", "AutoRoles")

AUTOROLE_SETTING = "autorole"
"""The setting key the bot registers and INVALIDATE_SETTING events name."""

MAX_AUTOROLES = 10
"""How many roles a guild may grant on join."""


class AutoRoles(BaseModel):
	"""A guild's autoroles for humans (``role_ids``) and bots (``bot_role_ids``)."""

	role_ids: Annotated[list[Snowflake], Field(max_length=MAX_AUTOROLES)] = []
	bot_role_ids: Annotated[list[Snowflake], Field(max_length=MAX_AUTOROLES)] = []

	@model_validator(mode="after")
	def _unique(self) -> Self:
		if len(set(self.role_ids)) != len(self.role_ids):
			raise ValueError("each role can be in the list only once")
		if len(set(self.bot_role_ids)) != len(self.bot_role_ids):
			raise ValueError("each bot role can be in the list only once")
		return self
