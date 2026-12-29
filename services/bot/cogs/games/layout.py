"""What the games share: localized payloads, Components V2 layouts and bet keys."""

from __future__ import annotations

from typing import Any

import discord
from core import Bot


def bet_key(base: str, amount: int) -> str:
	return f"{base}_bet" if amount > 0 else base


async def render_embed_payload(bot: Bot, key: str, target: Any, **kwargs: Any) -> dict[str, Any]:
	msg = await bot.custom_response.get_message(key, target, convert_embeds=True, **kwargs)
	return msg if isinstance(msg, dict) else {"content": str(msg)}


def extract_edit_parts(payload: dict[str, Any]) -> tuple[str | None, list[discord.Embed]]:
	raw_content = payload.get("content")
	content = str(raw_content) if raw_content is not None else None
	raw_embeds = payload.get("embeds")
	if isinstance(raw_embeds, list):
		embeds = [e for e in raw_embeds if isinstance(e, discord.Embed)]
	elif isinstance(payload.get("embed"), discord.Embed):
		embeds = [payload["embed"]]
	else:
		embeds = []
	return content, embeds


async def send_ephemeral_payload(interaction: discord.Interaction, payload: dict[str, Any]) -> None:
	content, embeds = extract_edit_parts(payload)
	await interaction.response.send_message(content=content, embeds=embeds, ephemeral=True)


def apply_layout(view: discord.ui.LayoutView, payload: dict[str, Any], *action_rows: discord.ui.ActionRow) -> None:
	"""Populate ``view`` with localized Components V2 content followed by ``action_rows``."""
	view.clear_items()
	if isinstance(rendered := payload.get("view"), discord.ui.LayoutView):
		container = next((c for c in rendered.children if isinstance(c, discord.ui.Container)), None)
		target = container if container is not None else rendered
		for row in action_rows:
			target.add_item(row)
		for child in list(rendered.children):
			view.add_item(child)
		rendered.stop()
	else:
		text = payload["content"] if "content" in payload else str(payload)
		view.add_item(discord.ui.Container(discord.ui.TextDisplay(str(text)), *action_rows))
