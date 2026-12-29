"""Hangman: the gallows, the word lists and guess matching."""

from __future__ import annotations

import asyncio
import logging
import re

import aiohttp
from core.locale import DEFAULT_LOCALE

log = logging.getLogger(__name__)


HANGMAN_STAGES = (
	"```\n  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========\n```",
	"```\n  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========\n```",
)
_NON_WORD_RE = re.compile(r"[^\w]", re.UNICODE)
_HANGMAN_WORDLIST_URL = (
	"https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/{lang}/{lang}_50k.txt"
)
_HANGMAN_LOCALE_ALIASES = {"zh": "zh_cn"}
_HANGMAN_WORDLIST_LIMIT = 10_000
_HANGMAN_WORDS: dict[str, list[str]] = {}
_HANGMAN_WORDS_LOCK = asyncio.Lock()


async def _fetch_hangman_words(client: aiohttp.ClientSession, lang: str) -> list[str] | None:
	try:
		async with client.get(_HANGMAN_WORDLIST_URL.format(lang=lang)) as resp:
			if resp.status == 404:
				return []
			if resp.status != 200:
				log.warning("Remote hangman wordlist for %r returned HTTP %s", lang, resp.status)
				return None
			lines = (await resp.text()).splitlines()[:_HANGMAN_WORDLIST_LIMIT]
	except (aiohttp.ClientError, TimeoutError):
		log.warning("Failed to fetch remote hangman wordlist for locale %r", lang)
		return None
	return list(
		dict.fromkeys(w for line in lines if line and 4 <= len(w := line.split()[0].casefold()) <= 12 and w.isalpha())
	)


async def load_hangman_words(locale: str = DEFAULT_LOCALE, session: aiohttp.ClientSession | None = None) -> list[str]:
	"""Fetch and cache the hangman word list for ``locale`` once per process."""
	lang = _HANGMAN_LOCALE_ALIASES.get(locale, locale)
	if lang in _HANGMAN_WORDS:
		return _HANGMAN_WORDS[lang]
	async with _HANGMAN_WORDS_LOCK:
		if lang in _HANGMAN_WORDS:
			return _HANGMAN_WORDS[lang]
		own_session = session is None or session.closed
		client = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) if own_session else session
		assert client is not None
		try:
			words = await _fetch_hangman_words(client, lang)
			if words:
				_HANGMAN_WORDS[lang] = words
				return words
			if words == [] and lang != DEFAULT_LOCALE:
				fallback = _HANGMAN_WORDS.get(DEFAULT_LOCALE)
				if fallback is None:
					fallback = await _fetch_hangman_words(client, DEFAULT_LOCALE) or []
					if fallback:
						_HANGMAN_WORDS[DEFAULT_LOCALE] = fallback
				if fallback:
					_HANGMAN_WORDS[lang] = fallback
					return fallback
			return []
		finally:
			if own_session:
				await client.close()


def normalize_guess(text: str) -> str:
	"""Normalize a player guess for accent/case/punctuation-tolerant comparison."""
	return _NON_WORD_RE.sub("", text).casefold()
