"""Helpers and stand-ins several test modules use. In-memory fakes of the API client are in `fake_api`."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from aiohttp import web
from cogs.config import Config as ConfigCog
from core.config import Config
from helpers.cli_parser import CLIParser


def make_config(**overrides: Any) -> Config:
	"""A valid ``config.yml``, with some fields changed."""
	fields: dict[str, Any] = {
		"debug": False,
		"owner_ids": [123],
		"modules": ["*"],
		"emojis": {},
		"log_channel_id": 999,
		"allowed_contexts": {"guild": True, "dm_channel": True, "private_channel": True},
		"allowed_installs": {"guild": True, "user": True},
		"allowed_mentions": {"everyone": False, "roles": False, "users": False},
	}
	return Config(**fields | overrides)


async def run_config(ctx: Any, line: str) -> None:
	"""Run a ``?!config`` command line, e.g. ``run_config(ctx, "autorole add 2")``."""
	node, opts = ConfigCog(ctx.bot).parser.parse(CLIParser.split_args(line))
	assert node.callback is not None
	await node.callback(ctx, **opts)


async def settle() -> None:
	"""Let `LocalEventBus` deliver (it dispatches in tasks) and the handlers finish."""
	for _ in range(20):
		await asyncio.sleep(0.01)


class StandInApi:
	"""An HTTP server in place of the Internal API: records requests and answers with whatever the test queued."""

	def __init__(self) -> None:
		self.requests: list[dict[str, Any]] = []
		self.status = 200
		self.body: Any = {}

	async def handle(self, request: web.Request) -> web.Response:
		self.requests.append(
			{
				"method": request.method,
				"path": request.path,
				"query": dict(request.query),
				"headers": dict(request.headers),
				"json": await request.json() if request.can_read_body else None,
			}
		)
		if request.path == "/health":
			return web.Response(status=200, text="ok")
		if self.status == 204:
			return web.Response(status=204)
		return web.Response(status=self.status, text=json.dumps(self.body), content_type="application/json")
