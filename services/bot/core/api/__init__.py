"""The API client: the bot's typed wrapper around the Internal API, one module per domain (``bot.api.<domain>``).

To add a domain, write its ``<Domain>Api`` class in a new module and create it in `ApiClient.__init__`.

Error codes become `InsufficientFunds` or `ValueError`. Transport failures become `ApiUnavailable`.
"""

from core.api.actor import api_actor, current_api_actor
from core.api.client import ACTOR_HEADER, ORIGIN_HEADER, ApiClient
from core.api.errors import ApiError, ApiUnavailable, InsufficientFunds, SuggestionClosed, SuggestionsDisabled

__all__ = (
	"ACTOR_HEADER",
	"ORIGIN_HEADER",
	"ApiClient",
	"ApiError",
	"ApiUnavailable",
	"InsufficientFunds",
	"SuggestionClosed",
	"SuggestionsDisabled",
	"api_actor",
	"current_api_actor",
)
