[windows]
set shell := ["powershell", "-NoLogo", "-Command"]

default:
  just --list

# Checks the API and the bot: Ruff format and lint, ty, Pytest. `--fix` lets Ruff fix files; other arguments go to Pytest
check *ARGS: (check-python "api" ARGS) (check-python "bot" ARGS)

# Checks every service, as CI does. Needs Docker and Node
check-all: check check-migrations check-dashboard check-website

# Checks one of "api" and "bot", e.g. `just check-python bot tests/test_help.py`
check-python service *ARGS:
  {{ if ARGS =~ '(^|\s)--fix(\s|$)' { "uv run --directory services/" + service + " ruff format ." } else { "uv run --directory services/" + service + " ruff format --check ." } }}
  {{ if ARGS =~ '(^|\s)--fix(\s|$)' { "uv run --directory services/" + service + " ruff check --fix ." } else { "uv run --directory services/" + service + " ruff check ." } }}
  uv run --directory services/{{service}} ty check
  uv run --directory services/{{service}} pytest {{ replace_regex(ARGS, '(^|\s)--fix(\s|$)', ' ') }}

# Checks the migrations: Ruff and the upgrade/downgrade round trip (needs Docker)
[working-directory: 'services/migrations']
check-migrations:
  uv run ruff format --check .
  uv run ruff check .
  uv run pytest

# Checks the dashboard: API types, tsc, ESLint and unit tests
[working-directory: 'services/dashboard']
check-dashboard:
  npx --yes pnpm@12.6.0 check

# Checks the website: ESLint, tsc, unit tests and localization keys
[working-directory: 'services/website']
check-website:
  npx --yes pnpm@12.6.0 check

# Installs every service's dependencies
setup:
  uv sync --directory services/api
  uv sync --directory services/bot
  uv sync --directory services/migrations
  npx --yes pnpm@12.6.0 --dir services/dashboard install --frozen-lockfile
  npx --yes pnpm@12.6.0 --dir services/website install --frozen-lockfile

# Formats the API and the bot using Ruff
format:
  uv run --directory services/api ruff format .
  uv run --directory services/bot ruff format .

# Lints the API and the bot using Ruff
lint:
  uv run --directory services/api ruff check --fix .
  uv run --directory services/bot ruff check --fix .

# Type checks the API and the bot using ty
typecheck:
  uv run --directory services/api ty check
  uv run --directory services/bot ty check

# Runs the API and the bot tests using Pytest
test *ARGS:
  uv run --directory services/api pytest {{ARGS}}
  uv run --directory services/bot pytest {{ARGS}}

# Runs the API locally with reload
[working-directory: 'services/api']
dev:
  uv run uvicorn app.main:app --reload --port 8000

# Runs the dashboard locally (uses services/dashboard/.env.local if present)
[unix]
[working-directory: 'services/dashboard']
dashboard *ARGS:
  if command -v pnpm >/dev/null 2>&1; then pnpm dev {{ARGS}}; else npx --yes pnpm@12.6.0 dev {{ARGS}}; fi

# Runs the dashboard locally (uses services/dashboard/.env.local if present)
[windows]
[working-directory: 'services/dashboard']
dashboard *ARGS:
  if (Get-Command pnpm -ErrorAction SilentlyContinue) { pnpm dev {{ARGS}} } else { npx --yes pnpm@12.6.0 dev {{ARGS}} }

# Runs the dashboard locally with in-memory fixture data (no API or Discord login needed)
[unix]
[working-directory: 'services/dashboard']
dashboard-preview *ARGS:
  if command -v pnpm >/dev/null 2>&1; then DASHBOARD_DEV_PREVIEW=1 pnpm dev {{ARGS}}; else DASHBOARD_DEV_PREVIEW=1 npx --yes pnpm@12.6.0 dev {{ARGS}}; fi

# Runs the dashboard locally with in-memory fixture data (no API or Discord login needed)
[windows]
[working-directory: 'services/dashboard']
dashboard-preview *ARGS:
  $env:DASHBOARD_DEV_PREVIEW="1"; if (Get-Command pnpm -ErrorAction SilentlyContinue) { pnpm dev {{ARGS}} } else { npx --yes pnpm@12.6.0 dev {{ARGS}} }

# Builds and starts the production dashboard container (COMPOSE_PROFILES=dashboard)
dashboard-up *ARGS:
  docker compose --profile dashboard up -d --build dashboard {{ARGS}}

# Generates shared/schemas/openapi/openapi.json and the TypeScript types in shared/schemas/ts/ (both gitignored)
[working-directory: 'services/api']
schemas:
  uv run python -m app.openapi ../../shared/schemas/openapi/openapi.json
  npx --yes openapi-typescript@7.13.0 ../../shared/schemas/openapi/openapi.json -o ../../shared/schemas/ts/api.d.ts

# Applies pending migrations
migrate:
  docker compose run --rm migrations

# docker compose up -d *ARGS
up *ARGS:
  docker compose up -d {{ARGS}}

# docker compose down *ARGS
down *ARGS:
  docker compose --profile dashboard down {{ARGS}}

# docker compose restart *ARGS
restart *ARGS:
  docker compose restart {{ARGS}}

# docker compose logs -f *ARGS
logs *ARGS:
  docker compose logs -f {{ARGS}}

# Deploys bot (use in production)
[unix]
deploy ref="":
  git fetch --force --tags origin
  ref="{{ref}}"; \
  if [ -z "$ref" ]; then ref="$(git tag --list 'v*' --sort=-v:refname | grep -v -- - | head -n 1)"; \
  elif git rev-parse --quiet --verify "origin/$ref" >/dev/null; then ref="origin/$ref"; fi; \
  echo "Deploying $ref"; \
  git checkout --force --detach "$ref"
  uv sync --directory services/bot
  just up db
  docker compose build api bot migrations
  just migrate
  just up --remove-orphans db lavalink redis api bot

# Restarts the entire stack, disconnecting from Discord
deploy-proxy:
  docker compose --profile gateway-proxy pull gateway-proxy
  docker compose --profile gateway-proxy up -d --force-recreate gateway-proxy
  just up bot

# Runs migrations, starts the stack (including the dashboard), and follows bot logs
[windows]
debug:
  $upApi = { \
    $prev = $env:TOKEN; \
    if ((Test-Path services/bot/config.yml) -and (Select-String -Path services/bot/config.yml -Pattern '^\s*debug:\s*true\b' -Quiet) -and (Test-Path .env)) { \
      $line = Select-String -Path .env -Pattern '^DEBUG_TOKEN=(.+)$' | Select-Object -First 1; \
      if ($line) { $env:TOKEN = $line.Matches[0].Groups[1].Value.Trim(" `r`"'" ) } \
    } \
    try { docker compose up -d --no-deps api } finally { $env:TOKEN = $prev } \
  }; \
  if (docker compose ps bot --status running -q 2>$null) { \
    docker compose --profile dashboard build migrations api dashboard; \
    just migrate; \
    & $upApi; \
    just restart bot; \
    docker compose --profile dashboard up -d --no-deps dashboard; \
  } else { \
    uv sync --directory services/bot; \
    just up db; \
    docker compose --profile dashboard build migrations api dashboard; \
    just migrate; \
    just up; \
    & $upApi; \
    docker compose --profile dashboard up -d --no-deps dashboard; \
  }
  just logs -f bot

# Runs migrations, starts the stack (including the dashboard), and follows bot logs
[unix]
debug:
  up_api() { \
    if grep -Eq '^[[:space:]]*debug:[[:space:]]*true([[:space:]]|$)' services/bot/config.yml 2>/dev/null && [ -f .env ]; then \
      tok="$(grep -m1 '^DEBUG_TOKEN=' .env | cut -d= -f2- | tr -d " \r\"'")"; \
      if [ -n "$tok" ]; then TOKEN="$tok" docker compose up -d --no-deps api; return; fi; \
    fi; \
    just up api; \
  }; \
  if [ -n "$(docker compose ps bot --status running -q 2>/dev/null)" ]; then \
    docker compose --profile dashboard build migrations api dashboard; \
    just migrate; \
    up_api; \
    just restart bot; \
    docker compose --profile dashboard up -d --no-deps dashboard; \
  else \
    uv sync --directory services/bot; \
    just up db; \
    docker compose --profile dashboard build migrations api dashboard; \
    just migrate; \
    just up; \
    up_api; \
    docker compose --profile dashboard up -d --no-deps dashboard; \
  fi
  just logs -f bot

# DESTROYS DATABASE - USE WITH CAUTION
destroy *ARGS:
  docker compose down -v {{ARGS}}
