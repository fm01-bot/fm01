"""Fixtures: a throwaway PostgreSQL 16 database, fake Redis, a fake Discord, and an API client wired to them."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg
import fakeredis
import httpx
import pytest
from app.config import Settings
from app.db import create_pool
from app.main import create_app
from app.state import AppState, assemble
from cryptography.fernet import Fernet
from fastapi import FastAPI
from tests.fake_discord import FakeDiscord

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT.parent / "migrations"
INTERNAL_TOKEN = "internal-test-token"


@pytest.fixture(scope="session")
def postgres_dsn() -> Iterator[str]:
	"""Start a PostgreSQL 16 container, migrate it to head, and yield its DSN.

	Skips when Docker is unavailable, unless ``REQUIRE_DB_TESTS`` is set (as in CI), in which case it fails.
	"""
	try:
		from testcontainers.community.postgres import PostgresContainer

		# Without fsync: the database is thrown away, so it needn't survive a crash.
		container = PostgresContainer("postgres:16-alpine", driver=None).with_command(
			"postgres -c fsync=off -c synchronous_commit=off -c full_page_writes=off"
		)
		container.start()
	except Exception as exc:
		if os.getenv("REQUIRE_DB_TESTS"):
			raise
		pytest.skip(f"Docker unavailable for database tests: {exc}")

	try:
		dsn = container.get_connection_url()
		subprocess.run(
			[sys.executable, "-m", "alembic", "-x", f"url={dsn.replace('postgresql://', 'postgresql+asyncpg://', 1)}"]
			+ ["upgrade", "head"],
			cwd=MIGRATIONS_DIR,
			check=True,
			capture_output=True,
		)
		yield dsn
	finally:
		container.stop()


@pytest.fixture
async def db(postgres_dsn: str) -> AsyncIterator[asyncpg.Pool]:
	"""A connection pool to an empty, fully migrated database."""
	pool = await create_pool(postgres_dsn, min_size=1, max_size=8)
	tables = await pool.fetch(
		"SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
	)
	# DELETE, not TRUNCATE, which takes over 100 ms on this many tables. This runs before every test.
	deletes = "".join(f'DELETE FROM "{row["tablename"]}";' for row in tables)
	async with pool.acquire() as conn, conn.transaction():
		await conn.execute("SET LOCAL session_replication_role = replica")  # skips foreign key checks and triggers
		await conn.execute(deletes)
		await conn.execute(
			"SELECT setval(format('%I.%I', schemaname, sequencename)::regclass, start_value, false) FROM pg_sequences"
		)
	try:
		yield pool
	finally:
		await pool.close()


@dataclass
class Api:
	client: httpx.AsyncClient
	db: asyncpg.Pool
	redis: fakeredis.FakeAsyncRedis
	discord: FakeDiscord
	state: AppState

	@property
	def internal(self) -> dict[str, str]:
		return {"Authorization": f"Bearer {INTERNAL_TOKEN}"}

	async def sign_in(self) -> dict[str, str]:
		"""Sign in to the dashboard with the OAuth2 code ``"code"``, which the test's `FakeDiscord` must know.

		Returns:
			The headers for requests as that user.
		"""
		response = await self.client.post(
			"/dashboard/auth/exchange", json={"code": "code", "redirect_uri": "https://dashboard.example/callback"}
		)
		assert response.status_code == 200, response.text
		return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture(scope="session")
def app() -> FastAPI:
	"""The app every test shares. Building it and its routes takes about a second, so `api` only swaps its state."""
	return create_app()


@pytest.fixture
async def api(app: FastAPI, db: asyncpg.Pool) -> AsyncIterator[Api]:
	redis = fakeredis.FakeAsyncRedis()
	discord = FakeDiscord()
	config = Settings(
		database_url="unused",
		redis_url="unused",
		internal_token=INTERNAL_TOKEN,
		discord_client_id="client-id",
		discord_client_secret="client-secret",
		discord_bot_token="bot-token",
		session_key=Fernet.generate_key().decode(),
		status_sampler=False,  # tests sample by hand
	)
	async with httpx.AsyncClient(transport=httpx.MockTransport(discord.handler)) as http:
		state = app.state.fm01 = assemble(config, db, redis, http)
		transport = httpx.ASGITransport(app=app)
		async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
			yield Api(client, db, redis, discord, state)
	del app.state.fm01
	await redis.aclose()


class EventLog:
	"""Messages published on the event bus during a test."""

	def __init__(self, pubsub) -> None:
		self._pubsub = pubsub

	async def drain(self) -> list[dict[str, Any]]:
		"""Every message published since the last drain, decoded."""
		received = []
		while (message := await self._pubsub.get_message(timeout=0.05)) is not None:
			received.append(json.loads(message["data"]))
		return received


@pytest.fixture
async def events(api: Api) -> AsyncIterator[EventLog]:
	pubsub = api.redis.pubsub()
	await pubsub.subscribe("fm01:events")
	await pubsub.get_message(timeout=1)  # the subscribe confirmation
	yield EventLog(pubsub)
	await pubsub.aclose()
