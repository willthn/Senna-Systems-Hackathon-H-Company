"""Thin Claude wrapper: one forced tool call = one structured JSON answer.

The brain never trusts the model: this module only returns the raw tool input
(a dict); callers validate it and fall back on any LLMError. Every failure
(no API key, timeout, API error, no tool call) is an LLMError.
"""

import asyncio
import logging
from typing import Any

from . import settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Claude is unavailable or returned something unusable."""


_client: Any = None


def set_client(client: Any) -> None:
    """Inject a client exposing `await client.messages.create(**kwargs)` (tests)."""
    global _client
    _client = client


def _get_client() -> Any:
    if _client is not None:
        return _client
    key = settings.api_key()
    if not key:
        raise LLMError("no ANTHROPIC_API_KEY")
    from anthropic import AsyncAnthropic

    # max_retries=0: the wall-clock timeout below is the budget, no hidden retries.
    return AsyncAnthropic(api_key=key, max_retries=0)


async def call_tool(
    *,
    system: str,
    user: str,
    tool_name: str,
    description: str,
    schema: dict,
    timeout_s: float,
    max_tokens: int = 1024,
) -> dict:
    """Ask Claude to answer through one forced tool call and return the tool input."""
    client = _get_client()
    try:
        response = await asyncio.wait_for(
            client.messages.create(
                model=settings.model(),
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                tools=[
                    {
                        "name": tool_name,
                        "description": description,
                        "input_schema": schema,
                    }
                ],
                tool_choice={"type": "tool", "name": tool_name},
            ),
            timeout=timeout_s,
        )
    except asyncio.TimeoutError as exc:
        raise LLMError(f"timeout after {timeout_s}s") from exc
    except LLMError:
        raise
    except Exception as exc:  # API error, network, bad client...
        logger.warning("Claude call failed: %s", exc)
        raise LLMError(str(exc)) from exc

    for block in getattr(response, "content", None) or []:
        if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == tool_name:
            payload = getattr(block, "input", None)
            if isinstance(payload, dict):
                return payload
    raise LLMError("no structured tool call in the response")
