"""Media alerts: the bot's Internal API operations."""

from __future__ import annotations

import asyncio

import pytest
from api import AlertCreate
from app.errors import ApiError

pytestmark = pytest.mark.db

GUILD = 100
URL = f"/internal/guilds/{GUILD}/alerts"


async def add(api, account: str = "creator", channel: int = 1, **fields) -> dict:
	alert = AlertCreate(platform="YouTube", channel_account=account, target_channel_id=channel, **fields)
	return (await api.state.alerts.add(GUILD, alert)).model_dump(mode="json")


async def test_adding_lowercases_the_platform_and_re_adding_enables_again(api):
	alert = await add(api, account_id="UC1")
	await api.state.alerts.set_enabled(GUILD, alert["id"], False)

	again = await add(api, account_id="UC2", account_name="Creator")

	assert alert["platform"] == "youtube"
	assert again["id"] == alert["id"]
	assert again["enabled"] is True
	assert again["account_id"] == "UC2"
	assert (await api.client.get(URL, headers=api.internal)).json() == [again]


async def test_a_guild_has_at_most_five_alerts_even_when_added_at_once(api):
	results = await asyncio.gather(*(add(api, account=f"c{i}") for i in range(7)), return_exceptions=True)

	assert [r.code for r in results if isinstance(r, ApiError)] == ["alert_limit"] * 2
	assert len(await api.state.alerts.for_guild(GUILD)) == 5


async def test_polling_lists_accounts_and_subscribers_and_records_media(api):
	alert = await add(api, account="creator", account_id="UC1")
	await add(api, account="creator", account_id="UC1", channel=2)
	disabled = await add(api, account="quiet", channel=3)
	await api.state.alerts.set_enabled(GUILD, disabled["id"], False)

	accounts = (await api.client.get("/internal/alerts/accounts", headers=api.internal)).json()
	subscribers = (
		await api.client.get(
			"/internal/alerts/subscribers",
			params={"platform": "youtube", "channel_account": "x", "account_id": "UC1"},
			headers=api.internal,
		)
	).json()
	await api.client.put(f"/internal/alerts/{alert['id']}/last-media", json={"media_id": "v1"}, headers=api.internal)
	await api.client.post(
		"/internal/alerts/baseline",
		json={"platform": "youtube", "channel_account": "creator", "account_id": "UC1", "media_id": "offline"},
		headers=api.internal,
	)

	stored = {
		a["target_channel_id"]: a["last_media_id"] for a in (await api.client.get(URL, headers=api.internal)).json()
	}
	assert accounts == [
		{"platform": "youtube", "channel_account": "creator", "account_id": "UC1", "account_name": None}
	]
	assert len(subscribers) == 2
	assert stored == {"1": "v1", "2": "offline", "3": None}


async def test_alerts_belong_to_their_guild(api):
	alert = await add(api)

	assert await api.state.alerts.set_enabled(999, alert["id"], False) is None
	assert await api.state.alerts.remove(999, alert["id"]) is False
	assert await api.state.alerts.remove(GUILD, alert["id"]) is True


async def test_resolving_an_account_fills_in_only_the_alerts_without_one(api):
	await add(api, account="@creator")
	await add(api, account="@creator", channel=2, account_id="UC0", account_name="Known")
	await add(api, account="@other", channel=3)

	response = await api.client.put(
		"/internal/alerts/accounts",
		json={"platform": "youtube", "channel_account": "@creator", "account_id": "UC1", "account_name": "Creator"},
		headers=api.internal,
	)

	assert response.status_code == 204
	alerts = (await api.client.get(URL, headers=api.internal)).json()
	assert [(a["account_id"], a["account_name"]) for a in alerts] == [
		("UC1", "Creator"),
		("UC0", "Known"),
		(None, None),
	]
