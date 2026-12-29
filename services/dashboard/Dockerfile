# Build from the repo root so the image can see shared/ and export the API OpenAPI schema:
#   docker build -f services/dashboard/Dockerfile --target prod -t fm01-dashboard .
# The image mirrors the repo layout (/app/services/dashboard + /app/shared), so the
# @fm01/api, @shared/* aliases, and ../../shared reads resolve the same way as locally.
FROM python:3.12-slim AS openapi

COPY --from=ghcr.io/astral-sh/uv:0.12.19@sha256:04d046b13e60d6bcec73cbc5e1cad25d680dea90c8573340950a0ac2d1aef424 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY shared/schemas /fm01/shared/schemas
WORKDIR /fm01/services/api
COPY services/api/pyproject.toml services/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY services/api/app ./app
RUN python -m app.openapi /fm01/shared/schemas/openapi/openapi.json

FROM node:26-alpine3.23 AS base

WORKDIR /app/services/dashboard

ENV PNPM_HOME=/pnpm
ENV PATH=$PNPM_HOME:$PATH

RUN npm install -g pnpm@12.6.0

FROM base AS deps

COPY services/dashboard/package.json services/dashboard/pnpm-lock.yaml services/dashboard/pnpm-workspace.yaml ./

RUN pnpm install --frozen-lockfile

FROM base AS source

COPY --from=deps /app/services/dashboard/node_modules ./node_modules
COPY shared/localization/dashboard /app/shared/localization/dashboard
COPY shared/localization/responses /app/shared/localization/responses
COPY --from=openapi /fm01/shared/schemas/openapi/openapi.json /app/shared/schemas/openapi/openapi.json
COPY services/dashboard ./
RUN pnpm exec openapi-typescript ../../shared/schemas/openapi/openapi.json -o ../../shared/schemas/ts/api.d.ts

FROM source AS build

ENV CI=true

RUN pnpm exec next build

FROM build AS prod

ENV NODE_ENV=production
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

RUN chown -R node:node /app/services/dashboard/.next
USER node

EXPOSE 3000

CMD ["./node_modules/.bin/next", "start"]
