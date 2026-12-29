"""``bot.api.cases``."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from api import (
	CaseClosed,
	CaseCreate,
	CaseEscalationConfig,
	CaseFilter,
	CaseRecord,
	CaseRetention,
	CaseUpdate,
	PendingCase,
	Retention,
	TempRole,
	TempRoleCreate,
)
from core.api.errors import or_none

if TYPE_CHECKING:
	from core.api.client import ApiClient


class CasesApi:
	"""Moderation case and case retention operations. Every method can also raise `ApiUnavailable`.

	Args:
		client: The API client.
	"""

	def __init__(self, client: ApiClient) -> None:
		self._client = client

	async def retention(self, guild_id: int) -> Retention:
		"""Get a guild's case retention.

		Args:
			guild_id: The guild.

		Returns:
			The retention. ``keep`` if the guild never set one.
		"""
		path = f"/guilds/{guild_id}/settings/case-retention"
		return (await self._client.request("GET", path, CaseRetention)).retention

	async def set_retention(self, guild_id: int, retention: Retention) -> None:
		"""Set a guild's case retention.

		Args:
			guild_id: The guild.
			retention: The retention.
		"""
		body = CaseRetention(retention=retention)
		await self._client.send("PUT", f"/guilds/{guild_id}/settings/case-retention", body=body)

	async def escalation(self, guild_id: int) -> CaseEscalationConfig:
		"""Get a guild's automatic case escalation settings."""
		return await self._client.request("GET", f"/guilds/{guild_id}/settings/case-escalation", CaseEscalationConfig)

	async def set_escalation(self, guild_id: int, config: CaseEscalationConfig) -> CaseEscalationConfig:
		"""Replace a guild's automatic case escalation settings."""
		return await self._client.request(
			"PUT", f"/guilds/{guild_id}/settings/case-escalation", CaseEscalationConfig, body=config
		)

	async def get(self, guild_id: int, case_id: int) -> CaseRecord | None:
		"""Get a case in a guild.

		Args:
			guild_id: The guild.
			case_id: The case.

		Returns:
			The case, or ``None`` if the guild has no such case.
		"""
		return await or_none(self._client.request("GET", f"/guilds/{guild_id}/cases/{case_id}", CaseRecord))

	async def find(self, case_id: int) -> CaseRecord | None:
		"""Get a case in any guild.

		Args:
			case_id: The case.

		Returns:
			The case, or ``None`` if there is none.
		"""
		return await or_none(self._client.request("GET", f"/cases/{case_id}", CaseRecord))

	async def for_user(
		self, guild_id: int, user_id: int, which: CaseFilter = "all", case_type: int | None = None
	) -> list[CaseRecord]:
		"""List a user's cases in a guild, oldest first.

		Args:
			guild_id: The guild.
			user_id: The user the cases are about.
			which: Which cases. See `CaseFilter`.
			case_type: Only cases of this type.

		Returns:
			The cases.
		"""
		params: dict[str, Any] = {"user_id": user_id, "which": which}
		if case_type is not None:
			params["type"] = case_type
		return await self._client.request("GET", f"/guilds/{guild_id}/cases", list[CaseRecord], **params)

	async def create(self, guild_id: int, case: CaseCreate) -> CaseRecord:
		"""Record a new case.

		Args:
			guild_id: The guild.
			case: The case.

		Returns:
			The stored case.
		"""
		return await self._client.request("POST", f"/guilds/{guild_id}/cases", CaseRecord, body=case)

	async def update(self, guild_id: int, case_id: int, changes: CaseUpdate) -> None:
		"""Set a case's reason, expiry and message.

		Args:
			guild_id: The guild.
			case_id: The case.
			changes: The new values.
		"""
		await self._client.send("PUT", f"/guilds/{guild_id}/cases/{case_id}", body=changes)

	async def close(self, guild_id: int, case_id: int) -> CaseClosed:
		"""Close a case following the guild's retention.

		Args:
			guild_id: The guild.
			case_id: The case.

		Returns:
			Whether the case was deleted or marked inactive.
		"""
		return await self._client.request("POST", f"/guilds/{guild_id}/cases/{case_id}/close", CaseClosed)

	async def delete(self, guild_id: int, case_id: int) -> None:
		"""Delete a case regardless of retention.

		Args:
			guild_id: The guild.
			case_id: The case.
		"""
		await self._client.send("DELETE", f"/guilds/{guild_id}/cases/{case_id}")

	async def pending(self) -> list[PendingCase]:
		"""List every open case that expires.

		Returns:
			The cases, with their guild and expiry.
		"""
		return await self._client.request("GET", "/cases/pending", list[PendingCase])

	async def upsert_temp_role(self, guild_id: int, grant: TempRoleCreate) -> TempRole:
		"""Record or update a temporary role assignment."""
		return await self._client.request("PUT", f"/guilds/{guild_id}/temp-roles", TempRole, body=grant)

	async def get_temp_role(self, temp_role_id: int) -> TempRole | None:
		"""Get a temporary role assignment by ID, or ``None``."""
		return await or_none(self._client.request("GET", f"/temp-roles/{temp_role_id}", TempRole))

	async def pending_temp_roles(self) -> list[TempRole]:
		"""List every active temporary role assignment."""
		return await self._client.request("GET", "/temp-roles/pending", list[TempRole])

	async def delete_temp_role(self, guild_id: int, temp_role_id: int) -> None:
		"""Delete a temporary role assignment."""
		await self._client.send("DELETE", f"/guilds/{guild_id}/temp-roles/{temp_role_id}")
