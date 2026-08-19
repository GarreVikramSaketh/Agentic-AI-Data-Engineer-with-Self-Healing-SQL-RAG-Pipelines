"""
Thin wrapper around the Anthropic SDK. Every agent calls Claude through here
so there's exactly one place that owns error handling / retries / logging.

Per spec: Claude never gets direct DB/shell access. It only ever returns
text (SQL strings, JSON plans, explanations) which the backend then validates
and executes through controlled tools (see sql_service.py).
"""
import logging
import anthropic
from backend.core.config import settings

logger = logging.getLogger("aide.claude")


class ClaudeNotConfiguredError(Exception):
    pass


class ClaudeAPIError(Exception):
    pass


_client = None


def get_client() -> anthropic.Anthropic:
    global _client
    if not settings.anthropic_configured:
        raise ClaudeNotConfiguredError(
            "ANTHROPIC_API_KEY is not set. Add it to your .env file (see .env.example)."
        )
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _client


def call_claude(system: str, user_message: str, max_tokens: int = 1500, temperature: float = 0.0) -> str:
    """
    Single-turn completion. Raises ClaudeAPIError on failure (caller decides
    the user-facing fallback -- this backend never crashes because of an
    upstream API failure, per project spec section 44).
    """
    client = get_client()
    try:
        response = client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user_message}],
        )
        text_blocks = [b.text for b in response.content if b.type == "text"]
        return "\n".join(text_blocks).strip()
    except anthropic.APIStatusError as e:
        logger.error(f"Anthropic API status error: {e}")
        raise ClaudeAPIError(f"Anthropic API returned an error: {e}") from e
    except anthropic.APIConnectionError as e:
        logger.error(f"Anthropic API connection error: {e}")
        raise ClaudeAPIError(f"Could not reach the Anthropic API: {e}") from e
    except Exception as e:
        logger.error(f"Unexpected error calling Claude: {e}")
        raise ClaudeAPIError(f"Unexpected error calling Claude: {e}") from e


def test_connection() -> dict:
    """Used by /api/health and the setup script to verify the API key works."""
    try:
        reply = call_claude(
            system="You are a connectivity test. Reply with exactly: OK",
            user_message="ping",
            max_tokens=10,
        )
        return {"connected": True, "model": settings.ANTHROPIC_MODEL, "reply": reply}
    except ClaudeNotConfiguredError as e:
        return {"connected": False, "error": str(e), "configured": False}
    except ClaudeAPIError as e:
        return {"connected": False, "error": str(e), "configured": True}
