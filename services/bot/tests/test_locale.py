from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import discord
import pytest
from core.locale import merge_translation, normalize_locale, resolve_locale

GUILD_ID = 1
RESPONSES_DIR = Path(__file__).resolve().parents[3] / "shared" / "localization" / "responses"
_PLACEHOLDER_RE = re.compile(r"\{([^{}:!]+)(?:[^{}]*)\}")


def guild(preferred: str | None = "en-US") -> MagicMock:
	g = MagicMock(spec=discord.Guild)
	g.id = GUILD_ID
	g.preferred_locale = discord.Locale(preferred) if preferred else None
	return g


def interaction(user_locale: str, g: MagicMock | None) -> MagicMock:
	i = MagicMock(spec=discord.Interaction)
	i.locale = discord.Locale(user_locale)
	i.guild = g
	return i


def ctx(g: MagicMock | None, inter: MagicMock | None = None) -> MagicMock:
	c = MagicMock()
	c.guild = g
	c.interaction = inter
	return c


@pytest.mark.parametrize(
	("raw", "expected"),
	[
		("en-US", "en"),
		("en_GB", "en"),
		("HU", "hu"),
		(discord.Locale.brazil_portuguese, "pt"),
		("", None),
		(None, None),
	],
)
def test_normalize_locale(raw, expected):
	assert normalize_locale(raw) == expected


@pytest.mark.parametrize(
	("source", "overrides", "expected"),
	[
		# 1. Guild override beats everything.
		(ctx(guild("en-US"), interaction("en-US", guild())), {GUILD_ID: "hu"}, "hu"),
		(guild("en-US"), {GUILD_ID: "hu"}, "hu"),
		# 2. The user's client locale applies to interactions (slash commands, components) only.
		(ctx(guild("en-US"), interaction("hu", guild())), {}, "hu"),
		(interaction("hu", guild("en-US")), {}, "hu"),
		(ctx(guild("en-US")), {}, "en"),
		# 3. Then the guild's preferred locale.
		(ctx(guild("hu")), {}, "hu"),
		(guild("hu"), None, "hu"),
		# 4. Then English.
		(ctx(None), {}, "en"),
		(None, {GUILD_ID: "hu"}, "en"),
		# Explicit locales are normalised and used as-is.
		("hu-HU", {GUILD_ID: "en"}, "hu"),
		(discord.Locale.american_english, None, "en"),
	],
)
def test_resolve_locale_precedence(source, overrides, expected):
	assert resolve_locale(source, overrides) == expected


def test_override_for_another_guild_is_ignored():
	assert resolve_locale(ctx(guild("hu")), {GUILD_ID + 1: "en"}) == "hu"


def test_merge_translation_takes_only_texts():
	english = {
		"msg": {
			"content": "Hello {user}",
			"ephemeral": True,
			"allowed_mentions": ["none"],
			"components": [{"type": "button", "custom_id": "x:{id}", "label": "Join"}],
			"embeds": [{"color": 1, "fields": [{"name": "A", "inline": True}, {"name": "B", "inline": False}]}],
		},
		"other": {"content": "Bye"},
	}
	hungarian = {
		"msg": {
			"content": "Szia {user}",
			"ephemeral": "igaz",
			"allowed_mentions": ["semmi"],
			"components": [{"type": "gomb", "custom_id": "y", "label": "Belépés"}],
			"embeds": [{"color": 2, "fields": [{"name": "", "inline": False}, {"name": "B2"}, {"name": "extra"}]}],
		},
		"stale": {"content": "Régi"},
	}

	assert merge_translation(english, hungarian) == {
		"msg": {
			"content": "Szia {user}",
			"ephemeral": True,
			"allowed_mentions": ["none"],
			"components": [{"type": "button", "custom_id": "x:{id}", "label": "Belépés"}],
			"embeds": [{"color": 1, "fields": [{"name": "A", "inline": True}, {"name": "B2", "inline": False}]}],
		},
		"other": {"content": "Bye"},
	}


def test_hungarian_responses_align_with_english_arrays():
	english = json.loads((RESPONSES_DIR / "en.l10n.json").read_text(encoding="utf-8"))
	hungarian = json.loads((RESPONSES_DIR / "hu.l10n.json").read_text(encoding="utf-8"))
	merged = merge_translation(english, hungarian)

	ping_fields = merged["ping"]["embeds"][0]["fields"]
	assert [(f["name"], f["value"]) for f in ping_fields[:3]] == [
		("Bot válaszidő", "`{latency:.3f}s`"),
		("Gateway proxy válaszidő", "`{proxy:.3f}s`"),
		("Adatbázis ping", "`{db:.3f}s`"),
	]

	mod_info_fields = merged["mod"]["info"]["response"]["embeds"][0]["fields"]
	assert [(f["name"], f["value"]) for f in mod_info_fields[3:]] == [
		("Állapot", "{case.status}"),
		("Indok", "{case.reason}"),
		("Lejár", "{case.length}"),
	]

	help_components = merged["help"]["command"]["components"][0]["components"]
	assert help_components[2]["content"] == "{arguments}"
	assert help_components[4]["content"] == "**Alias:** {command.aliases}"

	warn_fields = merged["mod"]["warn"]["response"]["embeds"][0]["fields"]
	assert warn_fields[1]["value"] == "{warn.length}"

	# Guard against future index-shifted arrays introducing mismatched placeholder values.
	mismatches: list[str] = []

	def walk(en_node: object, hu_node: object, path: str = "") -> None:
		if isinstance(en_node, dict) and isinstance(hu_node, dict):
			for key, en_val in en_node.items():
				if key in hu_node:
					walk(en_val, hu_node[key], f"{path}.{key}" if path else key)
		elif isinstance(en_node, list) and isinstance(hu_node, list):
			for i in range(min(len(en_node), len(hu_node))):
				walk(en_node[i], hu_node[i], f"{path}[{i}]")
		elif isinstance(en_node, str) and isinstance(hu_node, str) and hu_node:
			en_ph = set(_PLACEHOLDER_RE.findall(en_node))
			hu_ph = set(_PLACEHOLDER_RE.findall(hu_node))
			# Flag when a translation replaces every placeholder in a placeholder-bearing slot with unrelated ones.
			if (
				en_ph
				and hu_ph
				and en_ph.isdisjoint(hu_ph)
				and {p.split(".")[0] for p in en_ph}.isdisjoint({p.split(".")[0] for p in hu_ph})
			):
				mismatches.append(f"{path}: en={sorted(en_ph)} hu={sorted(hu_ph)}")

	walk(english, hungarian)
	assert not mismatches, "Shifted or mismatched placeholders in hu.l10n.json:\n" + "\n".join(mismatches)
