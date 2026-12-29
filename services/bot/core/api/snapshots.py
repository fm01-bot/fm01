"""``bot.api.snapshots``."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from api import Snapshot, SnapshotCreate
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


SNAPSHOT_CODE = re.compile(r"[0-9A-Za-z-]{1,64}")
"""What a snapshot code can look like. Anything else can't be one, so it isn't sent."""


class SnapshotsApi:
	"""Snapshot operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def create(self, guild_id: int, snapshot: SnapshotCreate) -> Snapshot:
		"""Save a snapshot of a guild under a new random code.

		Args:
			guild_id: The guild.
			snapshot: The snapshot.

		Returns:
			The saved snapshot, with its code.
		"""
		return await self._client.request("POST", f"/guilds/{guild_id}/snapshots", Snapshot, body=snapshot)

	async def get(self, code: str) -> Snapshot | None:
		"""Get a snapshot by its code, ignoring case.

		Args:
			code: The code.

		Returns:
			The snapshot, or ``None`` if there is none with that code.
		"""
		if not SNAPSHOT_CODE.fullmatch(code):
			return None
		return await or_none(self._client.request("GET", f"/snapshots/{code}", Snapshot))
