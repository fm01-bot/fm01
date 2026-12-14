# fm01 Dashboard

Next.js web dashboard for managing fm01 servers. The dashboard server talks to the Dashboard API (`/dashboard/*`) on the backend and never exposes session tokens or the API directly to the browser.

## Prerequisites

Install these tools before running the dashboard locally or building it for production:

- Node.js 22 or newer
- `pnpm` 12 (`packageManager` is pinned to `pnpm@12.6.0`; run `corepack enable` or prefix commands with `npx --yes pnpm@12.6.0`)
- `uv` (used by `pnpm schemas` to export `shared/schemas/openapi/openapi.json` from `services/api` before generating TypeScript types)

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `API_URL` | `http://127.0.0.1:8000` | Base URL of `services/api`. The dashboard server calls `${API_URL}/dashboard/*`. |
| `DISCORD_CLIENT_ID` | none | Discord application ID used for OAuth2 sign-in and bot invite links. Must match the API's `DISCORD_CLIENT_ID`. |
| `DASHBOARD_URL` | `http://localhost:3000` | Public origin of the dashboard. Add `<DASHBOARD_URL>/auth/callback` as an OAuth2 redirect URI in the Discord Developer Portal. |
| `DASHBOARD_DEV_PREVIEW` | off | Set to `1` outside production to serve in-memory fixture data without Discord sign-in or a running API. Ignored when `NODE_ENV=production`. |
| `DASHBOARD_DEV_ORIGINS` | none | Comma-separated extra hostnames or origins allowed by `next dev` when testing over a LAN or Tailscale address. |

## Local development

Install dependencies from `services/dashboard`:

```bash
cd services/dashboard
pnpm install --frozen-lockfile
```

### Option 1: UI preview with fixture data

Use this mode when you work on layout or components and do not need a running API or Discord sign-in.

```bash
cd services/dashboard
DASHBOARD_DEV_PREVIEW=1 pnpm dev
```

Open `http://localhost:3000/test` (or `http://localhost:3000`). Writes stay in memory until the dev server restarts. The preview does not enforce API limits, role hierarchy, or permissions, so test error handling and saves against the real API before shipping.

### Option 2: Real API and Discord bot

1. Configure Discord OAuth2 on the API in the repository root `.env`:
   - Set `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, and `SESSION_ENCRYPTION_KEY` (a Fernet key).
   - Set `TOKEN` to the bot token for that Discord application.
2. Add `http://localhost:3000/auth/callback` under **OAuth2 -> Redirects** in the Discord Developer Portal.
3. Start the backend stack from the repository root:

   ```bash
   docker compose up -d
   ```

   If `services/bot/config.yml` has `debug: true`, the bot runs on `DEBUG_TOKEN` while `compose.yml` passes `TOKEN` to `api`. Start `api` with `DEBUG_TOKEN` so the API and bot share the same Discord application:

   ```bash
   TOKEN="$(grep -m1 '^DEBUG_TOKEN=' .env | cut -d= -f2- | tr -d " \r\"'")" docker compose up -d --no-deps api
   ```

4. Create `services/dashboard/.env.local` (gitignored). Adjust `API_URL` if `API_PORT` in the root `.env` is not `8000`:

   ```dotenv
   API_URL=http://127.0.0.1:8000
   DASHBOARD_URL=http://localhost:3000
   DISCORD_CLIENT_ID=<your-discord-application-id>
   ```

5. Start the dashboard dev server:

   ```bash
   cd services/dashboard
   pnpm dev
   ```

6. Open `http://localhost:3000` and sign in with Discord.

To test a remote dev server from your own machine without adding another Discord redirect URI, forward port `3000` over SSH:

```bash
ssh -L 3000:127.0.0.1:3000 <user>@<host>
```

To test directly from a phone or another device on your LAN or Tailscale network, start `next dev` with that hostname listed in `DASHBOARD_DEV_ORIGINS` (for example `DASHBOARD_DEV_ORIGINS=192.168.0.50`).

## Production

The dashboard runs as a Next.js Node server behind an HTTPS reverse proxy (such as Caddy). It does not have a Dockerfile or `compose.yml` service yet.

### Requirements

- **HTTPS termination:** When `NODE_ENV=production`, the `fm01_session` and `fm01_oauth_state` cookies set `Secure`. Serve the dashboard over HTTPS and set `DASHBOARD_URL` to the `https://` origin.
- **Private API reachability:** Point `API_URL` at `services/api` on loopback or a private network (`http://127.0.0.1:8000` or `http://api:8000`). Keep `/dashboard/*` off the public internet (`services/proxy/Caddyfile` exposes only `/public/*`).
- **Discord OAuth2:** Register `<DASHBOARD_URL>/auth/callback` in the Discord Developer Portal and verify that `services/api` has matching `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `SESSION_ENCRYPTION_KEY`, and `TOKEN` values.
- **Full repository checkout at build time:** `pnpm build` reads `shared/localization/dashboard/` and runs `pnpm schemas` against `services/api`. Rebuild and restart the server after changing localization files or API schemas.

### Build and start

1. Install dependencies and build the production bundle from `services/dashboard`:

   ```bash
   cd services/dashboard
   pnpm install --frozen-lockfile
   pnpm build
   ```

2. Start the server bound to loopback and put your HTTPS reverse proxy in front of it:

   ```bash
   API_URL=http://127.0.0.1:8000 \
   DASHBOARD_URL=https://dash.fm01.bot \
   DISCORD_CLIENT_ID=<your-discord-application-id> \
   NODE_ENV=production \
   pnpm start --hostname 127.0.0.1 --port 3000
   ```

3. Forward traffic from your reverse proxy to `http://127.0.0.1:3000` with standard security headers and TLS enabled.

## API types and checks

`pnpm dev` and `pnpm build` regenerate the OpenAPI schema (`shared/schemas/openapi/openapi.json`) and TypeScript types (`shared/schemas/ts/api.d.ts`) first. Both generated directories are gitignored. Run `pnpm schemas` on its own after editing an API route while `pnpm dev` is running, and import wire models from `@fm01/api`:

```ts
import type { components } from "@fm01/api";

type ErrorBody = components["schemas"]["ErrorBody"];
```

Run these checks from `services/dashboard` before opening a PR:

```bash
pnpm schemas
pnpm exec next typegen
pnpm exec tsc --noEmit
pnpm lint
pnpm test
pnpm build
```
