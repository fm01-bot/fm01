"""Reaction roles: panels the bot posts that let members pick up roles with a reaction or a select menu."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from api.snowflake import Snowflake
from api.starboard import StarboardEmoji

__all__ = (
	"MAX_PANELS",
	"MAX_REACTION_OPTIONS",
	"MAX_SELECT_OPTIONS",
	"REACTION_ROLES_SETTING",
	"GuildReactionRoles",
	"PanelMessage",
	"PanelName",
	"ReactionOption",
	"ReactionRolePanel",
	"ReactionsPanel",
	"SelectOption",
	"SelectPanel",
)

REACTION_ROLES_SETTING = "reaction_roles"
"""The setting key the bot registers and INVALIDATE_SETTING events name. Covers every panel of a guild."""

MAX_PANELS = 10
"""How many panels a guild may have."""
MAX_REACTION_OPTIONS = 20
"""Discord's limit of distinct reactions on one message."""
MAX_SELECT_OPTIONS = 25
"""Discord's limit of options in one select menu."""

PanelName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,32}$")]
"""A panel's name, unique in its guild: lowercase letters, digits, ``-`` and ``_``, up to 32 characters."""

OptionText = Annotated[str, StringConstraints(min_length=1, max_length=100)]
"""Discord's limit for a select option's label and description."""


class ReactionOption(BaseModel):
	"""Reacting with ``emoji`` grants ``role_id``; removing the reaction takes it away."""

	role_id: Snowflake
	emoji: StarboardEmoji
	"""A unicode emoji, or a custom emoji's ID."""


class SelectOption(BaseModel):
	"""Picking this option in the select menu grants ``role_id``."""

	role_id: Snowflake
	label: OptionText | None = None
	"""``None`` shows the role's name."""
	description: OptionText | None = None
	emoji: StarboardEmoji | None = None


class _Panel(BaseModel):
	name: PanelName
	channel_id: Snowflake
	"""The text channel the bot posts the panel in."""
	exclusive: bool = False
	"""``True``: a member holds at most one of the panel's roles. ``False``: roles stack."""
	enabled: bool = True
	"""The bot turns a panel off when it can't post in its channel. An off panel has no message."""
	title: Annotated[str, StringConstraints(max_length=256)] | None = None
	description: Annotated[str, StringConstraints(max_length=3000)] | None = None
	"""Leaves room for the title and the option list in Discord's 4000 characters of text per message."""
	message_channel_id: Snowflake | None = None
	"""Where the bot posted the panel. Read-only: the bot records it, writes ignore it."""
	message_id: Snowflake | None = None
	"""The panel's message. Read-only, like ``message_channel_id``."""

	def _check_unique_roles(self, role_ids: list[int]) -> None:
		if len(set(role_ids)) != len(role_ids):
			raise ValueError("each role can be in a panel only once")


class ReactionsPanel(_Panel):
	"""A panel whose options are reactions on its message."""

	kind: Literal["reactions"]
	options: Annotated[list[ReactionOption], Field(min_length=1, max_length=MAX_REACTION_OPTIONS)]

	@model_validator(mode="after")
	def _unique(self) -> Self:
		self._check_unique_roles([option.role_id for option in self.options])
		if len({option.emoji for option in self.options}) != len(self.options):
			raise ValueError("each emoji can be in a panel only once")
		return self


class SelectPanel(_Panel):
	"""A panel whose options are in one select menu."""

	kind: Literal["select"]
	options: Annotated[list[SelectOption], Field(min_length=1, max_length=MAX_SELECT_OPTIONS)]

	@model_validator(mode="after")
	def _unique(self) -> Self:
		self._check_unique_roles([option.role_id for option in self.options])
		return self


ReactionRolePanel = Annotated[ReactionsPanel | SelectPanel, Field(discriminator="kind")]
"""A panel. Its kind can't change once it is created."""


class PanelMessage(BaseModel):
	"""The panel message the bot posted. ``None`` fields mean there is none."""

	message_channel_id: Snowflake | None = None
	message_id: Snowflake | None = None


class GuildReactionRoles(BaseModel):
	"""Every panel of a guild."""

	guild_id: Snowflake
	panels: list[ReactionRolePanel]
