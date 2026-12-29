# fm01 Codebase Agent Guidelines (`AGENTS.md`)

This document defines architectural standards, technical conventions, and operational directives for AI agents and automated tools working on the fm01 Discord bot codebase.

---

## 1. Environment & Technical Stack

- **Runtime**: Python `>=3.12,<3.14`
- **Package & Environment Manager**: `uv`
- **Core Framework**: `discord.py >=2.3.2`, `discord-localization >=1.1.5`
- **Data & Storage**: the backend API (`services/api/`) through the API client (`core/api/`), which owns PostgreSQL; the bot has no database connection. Redis 7 (`redis-py`)
- **Wire models**: package `api` (`shared/schemas/api/`, a uv path dependency), Pydantic v2
- **Media & Voice**: Lavalink v4 (`wavelink >=3.5.2`), Pillow (`pillow >=11.3.0`)
- **Code Quality**:
  - Linter & Formatter: `ruff` (indent: tabs `\t`, line-length: 120, quotes: double `"`)
  - Type Checker: `ty` (`uv run ty check`)
  - Test Suite: `pytest` with `pytest-asyncio` (`uv run pytest`)
- **Task Runner**: `just` (see the `justfile` in the repo root; it works from any directory)

---

## 2. Repository Layout & Module Index

```
.
├── args/                 # Dataclasses wrapping discord.py objects for safe string formatting
├── assets/               # Static assets (fonts, images, badges)
├── cogs/                 # Modular command sets and event listeners (extensions)
│   └── config_subcommands/ # Modular CLI dispatchers for the ?!config command tree
├── core/                 # Framework core, custom abstractions, and clustering
│   ├── api/              # The API client, one module per domain
│   └── clustering/       # Distributed shard coordination, Redis event bus, state stores
├── helpers/              # Cross-module utility functions and algorithmic helpers
├── tests/                # Pytest suites; helpers in support.py, API client fakes in fake_api.py
├── pyproject.toml        # Project dependencies, tool settings, and metadata
└── main.py               # Bot entry point and runtime initializer
```

Texts live outside this folder: responses in `shared/localization/responses/`, slash command names and descriptions in `shared/localization/slash_commands/`.

### Module Breakdown

#### `core/` (Foundational Abstractions)

- `api/` (`ApiClient`): The API client, the bot's typed wrapper around the Internal API, one module and one attribute per domain (`core/api/economy.py` is `bot.api.economy`; the full list is `ApiClient.__init__` in `api/client.py`). To add a domain, add its module and one line there. `api/errors.py` has the exceptions, `api/actor.py` the acting user sent with each request. Methods that look something up return `None` for `not_found`. Maps API error codes back to exceptions (`InsufficientFunds`, `ValueError`) and transport failures to `ApiUnavailable`, which the global error handler answers with `errors.api_unavailable`.
- `blacklist.py` (`Blacklist`, `Blacklisted`): The blacklist cached from the API (`bot.blacklist`), kept current by `BLACKLIST_CHANGED` events and enforced as a global bot check.
- `bot.py` (`Bot`): Subclasses `commands.AutoShardedBot`. Manages the API client (`self.api`), prefix cache, clustering coordinator, event bus, and message logging buffer. Cogs load by themselves: every module or package in `cogs/` is discovered (`discover_cogs`).
- `errors.py` (`handle_error`): What a failed command answers, and how unexpected errors are reported (Sentry or the log webhook).
- `context.py` (`Context`): Subclasses `commands.Context`. Overrides `send()` to automatically intercept localization keys and format variables via `CustomResponse`.
- `hybrid.py` (`command`, `group`, `HybridCommand`, `HybridGroup`): Custom command decorators automatically linking commands to the slash command localization tree.
- `slash_localization.py` (`SlashCommandLocalizer`): Subclasses `app_commands.Translator` to dynamically translate slash command names and descriptions from `shared/localization/slash_commands/`.
- `argument.py` & `command.py`: Serialization helpers converting Discord contexts/commands for formatted messages.
- `config.py` (`Config`): Runtime configuration parser loading `config.yml`.
- `settings.py` (`GuildSettings`, `GuildSetting`): Cached per-guild settings with cross-instance invalidation. Register feature settings here instead of keeping a cog-level cache. Every setting is stored behind the API and registered with `add_remote`; the API announces its changes, so the bot doesn't.
- `locale.py` (`resolve_locale`): The single rule for which locale a response uses.
- `clustering/`: Shard coordination (`ShardCoordinator`, which leases whole status blocks), shard health reporting for the status page (`health.py`), gateway proxy connection (`gateway_proxy.py`), distributed state (`StateStore`), event pub/sub (`EventBus`), and audit log buffers (`MessageBuffer`).

#### `args/` (Safe String Formatting Wrappers)

Dataclasses decorated with `@dataclass(slots=True)` that wrap Discord objects (e.g. `User`, `Member`, `Guild`, `Role`, `TextChannel`, `Emoji`, `Track`).

- Must provide a `from_<object>` classmethod (e.g. `User.from_user(user)`).
- Exposes sanitised properties (strings, URLs, IDs) rather than raw Discord internal models so localization strings can cleanly reference attributes (e.g. `{member.mention}`, `{user.name}`).

#### `helpers/` (Shared Utility Modules)

- `custom_response.py` (`CustomResponse`): Core localization interpolation engine. Translates dot-delimited message keys, formats embed dictionaries, and maps Discord models via `KWARG_MAPPING` to `args/` wrappers.
- `cli_parser.py`: Robust command-line parsing engine powering the `?!config` tree.
- `convert.py`: Converters between durations and text (`10m` and back), and text to regional indicator emoji.
- `leveling.py` & `level_card.py`: Level math algorithms and Pillow-based rank card canvas generation.
- `regex.py` & `random_helper.py`: Compiled pattern matching and randomization helpers.

#### `cogs/` (Feature Modules)

- `admin.py`: Developer commands (extension reloading, evaluation, synchronization, the blacklist).
- `afk.py`: AFK presence tracking, auto-nicknames, and mention notifications.
- `automod.py`: Server protection rule engine (invite blocking, links, caps, spam, word filters).
- `basic.py`: Core utility commands (`ping`, `uptime`).
- `bear_trap.py`: The bear trap: soft-bans members who post in the trap channel and keeps the trap message (with its kick counter) in step with the `bear_trap` setting behind the API (`bot.api.bear_trap`).
- `config.py` & `config_subcommands/`: Hierarchical CLI server settings management (`automod`, `autorole`, `beartrap`, `join`, `leave`, `level`, `log`, `prefix`, `reactionroles`, `starboard`, `suggestions`, `ticket`).
- `economy.py`: Virtual economy commands and the shop. Balances go through the Ledger in the API (`bot.api.economy`), the shop's items through `bot.api.shop`.
- `games/`: Games with buttons, one module each (`blackjack`, `rps`, `tictactoe`, `hangman`); `layout.py` has what they share, `__init__.py` the commands.
- `help.py`: Dynamic help system subclassing `commands.HelpCommand` with paginated views.
- `info.py`: Server, user, role, and bot diagnostic inspection commands.
- `join_leave.py`: Welcome/leave announcement handlers and autorole assignment.
- `level.py`: Message XP awarding, rank card generator (`?!level`), leaderboards (`?!levels`), and level role rewards.
- `log/`: Server event logger (message edits/deletions, member changes, channel updates). `settings.py` has `LogSettings`, the log configuration guild setting, which the config commands use too; `audit.py` reads Discord's audit log.
- `mod/`: Moderation command suite (`ban`, `kick`, `mute`, `warn`, `slowmode`, `purge`, `case`). `mod/cases.py` is the Case module: `CaseStore` opens, closes and expires cases through `bot.api.cases`. `Softban` has no command; the bear trap opens it.
- `reaction_roles.py`: Reaction role panels: posts, edits, moves and deletes each panel message to match the `reaction_roles` setting, grants roles from reactions and from the select menu (`PanelSelect`, a `DynamicItem` keyed by the panel name). Panels are written through `bot.api.reaction_roles`.
- `say.py`: Echo and Minecraft achievement message generators.
- `setup.py`: Interactive first-time server setup helper.
- `snapshot.py`: Guild structural backup and restoration system.
- `starboard.py`: Starboards: counts stars through `bot.api.starboard`, posts, updates (debounced) and takes down each board's posts, and reports posts deleted by hand as blocks. Boards are the `starboard` guild setting, written one board at a time through the API.
- `suggestions.py`: Suggestions: `suggest` posts a member's idea to the configured channel with up and down vote buttons (`SuggestionVoteButton`, a `DynamicItem` whose custom ID carries the number, so clicks survive restarts); `suggestion approve|deny` records a decision and closes voting. Everything goes through `bot.api.suggestions`.
- `state_sync.py`: Mirrors guild, channel and role data into the cluster `StateStore`. (Setting caches are invalidated by `core/settings.py`, not here.)
- `status.py`: Presence and bot activity status cycler.
- `ticket.py`: Interactive support ticket system with components, modals, and transcript export.
- `utility.py`: `convert` (units, currencies and crypto through Coinbase) and `download` (media from a link through the self-hosted cobalt instance, `COBALT_URL`).
- `voice.py`: Lavalink v4 music playback controls via Wavelink.

---

## 3. Mandatory Architectural & Coding Rules

### 1. Command Definition

- Always import `Context`, `command`, and optionally, `group` from `core`:
  ```python
  from core import Context, command, group
  from discord.ext import commands
  ```
- All commands must be hybrid commands by default unless strictly restricted to developer or guild-event only.
- Do not import `command` or `group` directly from `discord.ext.commands` or `discord.app_commands`.

### 2. Localization First

- **Zero Hardcoded Strings**: Never hardcode user-facing text, error messages, or default strings in Python files.
- **Message Responses**: Call `ctx.send("path.to.key", **kwargs)` using dot notation. Strings must be placed in `shared/localization/responses/en.l10n.json`.
- **Slash Command Metadata**: Slash command names and descriptions must be registered in `shared/localization/slash_commands/en.l10n.json`:
  - Command Name: `<command>-name`
  - Command Description: `<command>-desc`
  - Parameter Name: `<command>-args-<parameter>-name`
  - Parameter Description: `<command>-args-<parameter>-desc`
- **English-Only Policy**: Add or modify only English (`en`) localizations. Non-English localizations are managed through Weblate; do not generate AI translations in other languages.

### 3. Argument Passing & Formatting

- Pass Discord models directly into `ctx.send("key", user=user, guild=guild)`. The `CustomResponse` pipeline will automatically map them using `KWARG_MAPPING` to their corresponding `args/` dataclass.
- If introducing custom variables or non-standard objects, create a new `@dataclass(slots=True)` wrapper in `args/` with a `from_<object>` classmethod.

### 4. Helper Scope

- Only place utilities in `helpers/` if they are reused across multiple cogs or core subsystems.
- Cog-specific models or helper functions stay with their cog. When one file holds several separate parts, make the cog a package (`cogs/games/`, `cogs/log/`) with the cog class in `__init__.py`.

### 5. Data Access, Schema & Migrations

- All data is reached through `self.bot.api`. The bot has no database connection; never add one.
- New data: add its store and Internal API routes in `services/api/` (see its `AGENTS.md`), the wire models in `shared/schemas/`, then the matching methods on the API client.
- Tests fake the API client (`tests/fake_api.py` holds in-memory fakes that behave like the API); the API's own tests cover the queries against PostgreSQL. `tests/support.py` has `make_config`, `run_config` (runs a `?!config` line) and `settle`; the `stand_in` fixture is an HTTP server for testing the API client itself.
- The bot never runs migrations. Schema changes go in `services/migrations/` (see its `AGENTS.md`); the `migrations` Compose service applies them before the bot starts.
- Never assume a schema change exists in the bot itself. Reference only tables and columns that the migrations service has already shipped.

### 6. Code Style & Typing

- **Indentation**: Tabs (`\t`), never spaces.
- **Line Length**: Max 120 characters.
- **Quotes**: Double quotes (`"`).
- **Docstrings**: Google-style docstrings for public classes and non-command functions.
- **Typing**: Use Python 3.12+ syntax (e.g. `X | Y`, `type Alias = ...`). All code must pass `uv run ty check`.

---

## 4. Mandatory Verification Pipeline

Before completing any task, running checks is mandatory. Execute the following commands in order (`just check-python bot` runs all four):

```bash
# 1. Check code formatting (must produce zero diffs)
uv run ruff format --check .

# 2. Run Ruff linter (must produce zero warnings/errors)
uv run ruff check .

# 3. Static type analysis (must pass cleanly)
uv run ty check

# 4. Automated tests (all tests must pass)
uv run pytest
```

If any check fails, fix the underlying issue immediately before presenting results.

---

## 5. Agent Operational & Behavioral Directives

- **Conciseness**: Give short, direct, and concise answers. Avoid filler, small talk, social pleasantries, and reassurance.
- **Zero Trust**: Always verify codebase facts against the current repository files before acting. Never rely on unverified assumptions or hallucinated APIs.
- **Negative Audits**: Counter-search and cross-verify findings against actual implementations before committing changes.
- **No Follow-up Questions**: Do not ask unprompted follow-up questions unless the user request is genuinely blocked or critically ambiguous.
- **Anti-Vibe-Coding / Anti-AI-Slop**: Reject unprincipled code generation. Maintain strict architectural discipline, appropriate typing, modular structure, and error resilience.
- **Token Efficiency**: Strive to minimize output tokens while conveying complete, accurate technical solutions.
- **Prime Directive**: Provide an accurate, unvarnished reality grounded in verified code.
