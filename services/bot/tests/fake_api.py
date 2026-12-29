"""In-memory stand-ins for parts of the API client, behaving like the Internal API they wrap."""

from __future__ import annotations

import datetime

from core.api import SuggestionClosed, SuggestionsDisabled
from core.clustering.interfaces import EventBus

from api import (
	EVENTS_CHANNEL,
	LOG_SETTING,
	AutoModConfig,
	AutoNickConfig,
	AutoRoles,
	CaseClosed,
	CaseCreate,
	CaseEscalationConfig,
	CaseFilter,
	CaseRecord,
	CaseUpdate,
	DecisionStatus,
	GreetingConfig,
	GreetingUpdate,
	GuildLogConfig,
	GuildNamedayConfig,
	GuildServerDefense,
	GuildServerStats,
	InvalidateSetting,
	LogConfig,
	MediaAlert,
	NamedayConfig,
	PendingCase,
	Reminder,
	ReminderCreate,
	Retention,
	ServerDefenseConfig,
	ServerStatsConfig,
	Suggestion,
	SuggestionConfig,
	SuggestionDecision,
	TempRole,
	TempRoleCreate,
	Ticket,
	TicketConfigState,
	TicketConfigUpdate,
	TicketOpen,
	Vote,
	VoteResult,
)


class FakeCases:
	"""`CasesApi` over a dict: cases by ID, retention by guild. The API applies retention when closing."""

	def __init__(self) -> None:
		self.cases: dict[int, CaseRecord] = {}
		self.retentions: dict[int, Retention] = {}
		self.escalations: dict[int, CaseEscalationConfig] = {}
		self.temp_roles: dict[int, TempRole] = {}
		self._next_temp_role_id = 1

	async def retention(self, guild_id: int) -> Retention:
		return self.retentions.get(guild_id, "keep")

	async def set_retention(self, guild_id: int, retention: Retention) -> None:
		self.retentions[guild_id] = retention

	async def escalation(self, guild_id: int) -> CaseEscalationConfig:
		return self.escalations.get(guild_id, CaseEscalationConfig())

	async def set_escalation(self, guild_id: int, config: CaseEscalationConfig) -> CaseEscalationConfig:
		self.escalations[guild_id] = config
		return config

	async def get(self, guild_id: int, case_id: int) -> CaseRecord | None:
		case = self.cases.get(case_id)
		return case if case is not None and case.guild_id == guild_id else None

	async def find(self, case_id: int) -> CaseRecord | None:
		return self.cases.get(case_id)

	async def for_user(
		self, guild_id: int, user_id: int, which: CaseFilter = "all", case_type: int | None = None
	) -> list[CaseRecord]:
		now = datetime.datetime.now(tz=datetime.UTC)

		def matches(case: CaseRecord) -> bool:
			past = case.expires is not None and case.expires <= now
			return {
				"open": case.active,
				"active": case.active and not past,
				"expired": not case.active or past,
				"all": True,
			}[which]

		found = [
			case
			for case in self.cases.values()
			if case.guild_id == guild_id
			and case.user_id == user_id
			and (case_type is None or case.type == case_type)
			and matches(case)
		]
		return sorted(found, key=lambda case: (case.created, case.case_id))

	async def create(self, guild_id: int, case: CaseCreate) -> CaseRecord:
		record = CaseRecord(guild_id=guild_id, **case.model_dump())
		self.cases[case.case_id] = record
		return record

	async def update(self, guild_id: int, case_id: int, changes: CaseUpdate) -> None:
		if (case := await self.get(guild_id, case_id)) is not None:
			self.cases[case_id] = case.model_copy(update=changes.model_dump())

	async def close(self, guild_id: int, case_id: int) -> CaseClosed:
		if self.retentions.get(guild_id) == "delete":
			self.cases.pop(case_id, None)
			return CaseClosed(outcome="deleted")
		if (case := await self.get(guild_id, case_id)) is not None:
			self.cases[case_id] = case.model_copy(update={"active": False})
		return CaseClosed(outcome="deactivated")

	async def delete(self, guild_id: int, case_id: int) -> None:
		if await self.get(guild_id, case_id) is not None:
			del self.cases[case_id]

	async def pending(self) -> list[PendingCase]:
		return [
			PendingCase(case_id=case.case_id, guild_id=case.guild_id, expires=case.expires)
			for case in self.cases.values()
			if case.active and case.expires is not None
		]

	async def upsert_temp_role(self, guild_id: int, grant: TempRoleCreate) -> TempRole:
		for existing in self.temp_roles.values():
			if (
				existing.guild_id == guild_id
				and existing.user_id == grant.user_id
				and existing.role_id == grant.role_id
			):
				updated = existing.model_copy(update={"expires": grant.expires})
				self.temp_roles[existing.id] = updated
				return updated
		record = TempRole(id=self._next_temp_role_id, guild_id=guild_id, **grant.model_dump())
		self._next_temp_role_id += 1
		self.temp_roles[record.id] = record
		return record

	async def get_temp_role(self, temp_role_id: int) -> TempRole | None:
		return self.temp_roles.get(temp_role_id)

	async def pending_temp_roles(self) -> list[TempRole]:
		return list(self.temp_roles.values())

	async def delete_temp_role(self, guild_id: int, temp_role_id: int) -> None:
		record = self.temp_roles.get(temp_role_id)
		if record is not None and record.guild_id == guild_id:
			del self.temp_roles[temp_role_id]


class FakeLogStore:
	"""Log configurations shared by every instance's `FakeLog`, announced on the bus like the API does."""

	def __init__(self, bus: EventBus) -> None:
		self.bus = bus
		self.configs: dict[int, LogConfig] = {}

	async def announce(self, guild_id: int, origin: str) -> None:
		event = InvalidateSetting(key=LOG_SETTING, guild_id=guild_id, origin=origin)
		await self.bus.publish(EVENTS_CHANNEL, event.model_dump(mode="json"))


class FakeLog:
	"""`LogApi` for one bot instance: writes carry that instance's origin.

	Args:
		store: The shared storage.
		origin: The instance's ID, as ``X-Fm01-Origin`` would carry it.
	"""

	def __init__(self, store: FakeLogStore, origin: str) -> None:
		self._store = store
		self._origin = origin

	async def get(self, guild_id: int) -> LogConfig | None:
		return self._store.configs.get(guild_id)

	async def all(self) -> list[GuildLogConfig]:
		return [GuildLogConfig(guild_id=g, **c.model_dump()) for g, c in self._store.configs.items()]

	async def set(self, guild_id: int, config: LogConfig) -> None:
		self._store.configs[guild_id] = config.model_copy(update={"modules": sorted(set(config.modules))})
		await self._store.announce(guild_id, self._origin)

	async def delete(self, guild_id: int) -> None:
		self._store.configs.pop(guild_id, None)
		await self._store.announce(guild_id, self._origin)


class FakeAutoMod:
	"""`AutoModApi` over a dict."""

	def __init__(self) -> None:
		self.configs: dict[int, AutoModConfig] = {}

	async def get(self, guild_id: int) -> AutoModConfig:
		return self.configs.get(guild_id, AutoModConfig())

	async def set(self, guild_id: int, config: AutoModConfig) -> None:
		self.configs[guild_id] = config.model_copy(deep=True)


class FakeAutoRole:
	"""`AutoRoleApi` over dicts of role ID lists by guild."""

	def __init__(self) -> None:
		self.roles: dict[int, list[int]] = {}
		self.bot_roles: dict[int, list[int]] = {}

	async def get(self, guild_id: int) -> AutoRoles:
		return AutoRoles(role_ids=self.roles.get(guild_id, []), bot_role_ids=self.bot_roles.get(guild_id, []))

	async def add(self, guild_id: int, role_id: int) -> AutoRoles:
		roles = self.roles.setdefault(guild_id, [])
		if role_id not in roles:
			roles.append(role_id)
		return await self.get(guild_id)

	async def remove(self, guild_id: int, role_id: int) -> AutoRoles:
		self.roles[guild_id] = [r for r in self.roles.get(guild_id, []) if r != role_id]
		return await self.get(guild_id)

	async def add_bot(self, guild_id: int, role_id: int) -> AutoRoles:
		roles = self.bot_roles.setdefault(guild_id, [])
		if role_id not in roles:
			roles.append(role_id)
		return await self.get(guild_id)

	async def remove_bot(self, guild_id: int, role_id: int) -> AutoRoles:
		self.bot_roles[guild_id] = [r for r in self.bot_roles.get(guild_id, []) if r != role_id]
		return await self.get(guild_id)


class FakeDefense:
	"""`DefenseApi` over in-memory dicts."""

	def __init__(self) -> None:
		self.configs: dict[int, ServerDefenseConfig] = {}
		self.autonicks: dict[int, AutoNickConfig] = {}

	async def all(self) -> list[GuildServerDefense]:
		return [GuildServerDefense(guild_id=gid, **cfg.model_dump()) for gid, cfg in self.configs.items()]

	async def get(self, guild_id: int) -> ServerDefenseConfig:
		return self.configs.get(guild_id, ServerDefenseConfig())

	async def set(self, guild_id: int, config: ServerDefenseConfig) -> ServerDefenseConfig:
		self.configs[guild_id] = config
		return config

	async def set_verification_message(
		self, guild_id: int, channel_id: int | None, message_id: int | None
	) -> ServerDefenseConfig:
		current = await self.get(guild_id)
		updated = current.model_copy(
			update={
				"verification": current.verification.model_copy(
					update={"message_channel_id": channel_id, "message_id": message_id}
				)
			}
		)
		self.configs[guild_id] = updated
		return updated

	async def get_autonick(self, guild_id: int) -> AutoNickConfig:
		return self.autonicks.get(guild_id, AutoNickConfig())

	async def set_autonick(self, guild_id: int, config: AutoNickConfig) -> AutoNickConfig:
		self.autonicks[guild_id] = config
		return config


class FakeServerUtils:
	"""In-memory stand-in for `ServerUtilsApi`."""

	def __init__(self) -> None:
		self.stats: dict[int, ServerStatsConfig] = {}
		self.reminders: dict[int, Reminder] = {}
		self._next_reminder_id = 1
		self.namedays: dict[int, NamedayConfig] = {}

	async def all_stats(self) -> list[GuildServerStats]:
		return [
			GuildServerStats(guild_id=gid, channels=cfg.channels) for gid, cfg in self.stats.items() if cfg.channels
		]

	async def get_stats(self, guild_id: int) -> ServerStatsConfig:
		return self.stats.get(guild_id, ServerStatsConfig())

	async def set_stats(self, guild_id: int, config: ServerStatsConfig) -> ServerStatsConfig:
		self.stats[guild_id] = config
		return config

	async def pending_reminders(self) -> list[Reminder]:
		return list(self.reminders.values())

	async def get_reminder(self, reminder_id: int) -> Reminder | None:
		return self.reminders.get(reminder_id)

	async def create_reminder(self, body: ReminderCreate) -> Reminder:
		rec = Reminder(
			id=self._next_reminder_id,
			created_at=datetime.datetime.now(tz=datetime.UTC),
			**body.model_dump(),
		)
		self._next_reminder_id += 1
		self.reminders[rec.id] = rec
		return rec

	async def delete_reminder(self, reminder_id: int) -> None:
		self.reminders.pop(reminder_id, None)

	async def all_namedays(self) -> list[GuildNamedayConfig]:
		return [
			GuildNamedayConfig(guild_id=gid, **cfg.model_dump()) for gid, cfg in self.namedays.items() if cfg.enabled
		]

	async def get_namedays(self, guild_id: int) -> NamedayConfig:
		return self.namedays.get(guild_id, NamedayConfig())

	async def set_namedays(self, guild_id: int, config: NamedayConfig) -> NamedayConfig:
		self.namedays[guild_id] = config
		return config

	async def mark_nameday_sent(self, guild_id: int, sent_date: datetime.date) -> None:
		current = await self.get_namedays(guild_id)
		self.namedays[guild_id] = current.model_copy(update={"last_sent_date": sent_date})


class FakeTickets:
	"""`TicketsApi` over dicts: configurations by guild, tickets by ID."""

	def __init__(self) -> None:
		self.configs: dict[int, TicketConfigState] = {}
		self.tickets: dict[int, Ticket] = {}

	async def config(self, guild_id: int) -> TicketConfigState | None:
		return self.configs.get(guild_id)

	async def update_config(self, guild_id: int, changes: TicketConfigUpdate) -> TicketConfigState:
		fields = {
			k: v
			for k, v in changes.model_dump(exclude_unset=True).items()
			if v is not None or k.startswith("panel_") or k in ("category_id", "log_channel_id", "support_role_id")
		}
		# Validated, not copied: dumped IDs are strings, and the real client returns integers.
		config = TicketConfigState.model_validate(self.configs.get(guild_id, TicketConfigState()).model_dump() | fields)
		if config.topic_min_length > config.topic_max_length:
			raise ValueError("the topic's minimum length exceeds its maximum")
		if config.description_min_length > config.description_max_length:
			raise ValueError("the description's minimum length exceeds its maximum")
		self.configs[guild_id] = config
		return config

	async def all_configs(self) -> dict[int, TicketConfigState | None]:
		return dict(self.configs)

	async def set_panel_message(
		self, guild_id: int, channel_id: int | None, message_id: int | None
	) -> TicketConfigState:
		self.configs[guild_id] = self.configs[guild_id].model_copy(
			update={"panel_message_channel_id": channel_id, "panel_message_id": message_id}
		)
		return self.configs[guild_id]

	def add(self, guild_id: int, channel_id: int, user_id: int, title: str = "Help", description: str = "") -> Ticket:
		ticket = Ticket(
			id=len(self.tickets) + 1,
			guild_id=guild_id,
			channel_id=channel_id,
			user_id=user_id,
			title=title,
			description=description,
			created_at=datetime.datetime.now(tz=datetime.UTC),
		)
		self.tickets[ticket.id] = ticket
		return ticket

	async def open(self, guild_id: int, ticket: TicketOpen) -> Ticket:
		return self.add(guild_id, ticket.channel_id, ticket.user_id, ticket.title, description=ticket.description)

	async def in_channel(self, channel_id: int) -> Ticket | None:
		return next((t for t in self.tickets.values() if t.channel_id == channel_id and not t.closed), None)

	async def open_count(self, guild_id: int, user_id: int) -> int:
		return sum(t.guild_id == guild_id and t.user_id == user_id and not t.closed for t in self.tickets.values())

	def _update(self, ticket_id: int, **fields: object) -> None:
		self.tickets[ticket_id] = self.tickets[ticket_id].model_copy(update=fields)

	async def archive(self, guild_id: int, ticket_id: int) -> None:
		self._update(ticket_id, archived=True)

	async def reopen(self, guild_id: int, ticket_id: int) -> None:
		self._update(ticket_id, archived=False)

	async def close(self, guild_id: int, ticket_id: int, closed_by: int) -> None:
		now = datetime.datetime.now(tz=datetime.UTC)
		self._update(ticket_id, closed=True, archived=True, closed_at=now, closed_by=closed_by)

	async def channel_deleted(self, channel_id: int) -> None:
		for ticket in list(self.tickets.values()):
			if ticket.channel_id == channel_id and not ticket.closed:
				self._update(ticket.id, closed=True, archived=True, closed_at=datetime.datetime.now(tz=datetime.UTC))


class FakeGreetings:
	"""`GreetingsApi` over a dict keyed by kind and guild."""

	def __init__(self) -> None:
		self.configs: dict[tuple[str, int], GreetingConfig] = {}

	async def get(self, kind: str, guild_id: int) -> GreetingConfig | None:
		return self.configs.get((kind, guild_id))

	async def update(self, kind: str, guild_id: int, changes: GreetingUpdate) -> GreetingConfig:
		current = self.configs.get((kind, guild_id))
		base = current or GreetingConfig()
		config = GreetingConfig(
			enabled=base.enabled if changes.enabled is None else changes.enabled,
			channel_id=changes.channel_id or base.channel_id or changes.fallback_channel_id,
			message=changes.message or base.message,
		)
		self.configs[(kind, guild_id)] = config
		return config


def alert(**fields: object) -> MediaAlert:
	"""A stored media alert, with defaults for the fields a test doesn't care about."""
	values: dict[str, object] = {
		"id": 1,
		"guild_id": 123,
		"platform": "youtube",
		"channel_account": "@creator",
		"target_channel_id": 999,
		"created_at": datetime.datetime.now(tz=datetime.UTC),
	}
	return MediaAlert.model_validate(values | fields)


class FakeSuggestions:
	"""`SuggestionsApi` over dicts, with the API's numbering, toggling votes and closing decisions."""

	def __init__(self) -> None:
		self.configs: dict[int, SuggestionConfig] = {}
		self.suggestions: dict[tuple[int, int], Suggestion] = {}
		self.votes: dict[tuple[int, int], dict[int, Vote]] = {}

	async def config(self, guild_id: int) -> SuggestionConfig:
		return self.configs.get(guild_id, SuggestionConfig())

	async def set_config(self, guild_id: int, config: SuggestionConfig) -> None:
		self.configs[guild_id] = config

	def _counted(self, guild_id: int, suggestion: Suggestion) -> Suggestion:
		votes = self.votes.get((guild_id, suggestion.number), {}).values()
		up = sum(vote is Vote.UP for vote in votes)
		return suggestion.model_copy(update={"up": up, "down": len(votes) - up})

	async def create(self, guild_id: int, author_id: int, content: str) -> Suggestion:
		if (await self.config(guild_id)).channel_id is None:
			raise SuggestionsDisabled
		number = 1 + sum(guild == guild_id for guild, _ in self.suggestions)
		suggestion = Suggestion(number=number, author_id=author_id, content=content, up=0, down=0)
		self.suggestions[(guild_id, number)] = suggestion
		return suggestion

	async def get(self, guild_id: int, number: int) -> Suggestion | None:
		suggestion = self.suggestions.get((guild_id, number))
		return None if suggestion is None else self._counted(guild_id, suggestion)

	async def set_message(self, guild_id: int, number: int, channel_id: int, message_id: int) -> Suggestion | None:
		if (guild_id, number) not in self.suggestions:
			return None
		self.suggestions[(guild_id, number)] = self.suggestions[(guild_id, number)].model_copy(
			update={"channel_id": channel_id, "message_id": message_id}
		)
		return await self.get(guild_id, number)

	async def vote(self, guild_id: int, number: int, user_id: int, vote: Vote) -> VoteResult | None:
		suggestion = self.suggestions.get((guild_id, number))
		if suggestion is None:
			return None
		if suggestion.decision is not None:
			raise SuggestionClosed
		votes = self.votes.setdefault((guild_id, number), {})
		if votes.get(user_id) is vote:
			del votes[user_id]
		else:
			votes[user_id] = vote
		counted = self._counted(guild_id, suggestion)
		return VoteResult(up=counted.up, down=counted.down, vote=votes.get(user_id))

	async def decide(
		self, guild_id: int, number: int, moderator_id: int, status: DecisionStatus, reason: str | None
	) -> Suggestion | None:
		suggestion = self.suggestions.get((guild_id, number))
		if suggestion is None:
			return None
		decision = SuggestionDecision(status=status, moderator_id=moderator_id, reason=reason)
		self.suggestions[(guild_id, number)] = suggestion.model_copy(update={"decision": decision})
		return await self.get(guild_id, number)
