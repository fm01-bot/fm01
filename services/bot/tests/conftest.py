"""Fixtures every test module can use."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from core.api import ApiClient
from tests.support import StandInApi


@pytest.fixture
async def stand_in() -> AsyncIterator[tuple[StandInApi, ApiClient]]:
	"""A stand-in Internal API and a client connected to it."""
	fake = StandInApi()
	app = web.Application()
	app.router.add_route("*", "/{tail:.*}", fake.handle)
	server = TestServer(app)
	await server.start_server()
	client = ApiClient(str(server.make_url("")), "secret", "instance-a")
	try:
		yield fake, client
	finally:
		await client.close()
		await server.close()
