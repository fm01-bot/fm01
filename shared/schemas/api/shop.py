"""The shop: roles members buy with economy cash."""

from pydantic import BaseModel, Field

from api.snowflake import Snowflake

__all__ = ("MAX_SHOP_ITEMS", "ShopItem", "ShopItemCreate")

MAX_SHOP_ITEMS = 9
"""The most items one guild's shop may hold."""


class ShopItem(BaseModel):
	"""An item in a guild's shop. Names are unique per guild, ignoring case."""

	name: str
	description: str
	price: int
	role_id: Snowflake
	"""The role a buyer gets."""
	creator_id: Snowflake


class ShopItemCreate(BaseModel):
	"""A shop item created from the dashboard."""

	name: str = Field(min_length=1, max_length=100)
	description: str = Field(min_length=1, max_length=500)
	price: int = Field(ge=0)
	role_id: Snowflake
