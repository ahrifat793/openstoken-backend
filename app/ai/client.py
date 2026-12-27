"""The only place that talks to OpenAI, together with safety.py."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

import httpx2
from openai import APIError, APIStatusError, OpenAI

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

# Trying again does not help with these, someone has to fix the key, the model or the payment
CLOSED_STATUSES = {401, 403, 404}
CLOSED_CODES = {
    "credit_balance_exhausted",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "api_key_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
    "insufficient_quota",
}


class AiError(Exception):
    """The AI can't answer. The message is written for the user."""

    message = "The AI service is busy. Please try again in a moment."
    status_code = 503


class AiClosed(AiError):
    """The AI stays closed until an admin fixes the reason, for example the spend limit."""

    message = "The AI service is closed right now. Please try again later."

    def __init__(self, reason: str) -> None:
        self.reason = reason


class AiRefused(AiError):
    message = "We can't help with this request."
    status_code = 422


@cache
def get_client() -> OpenAI:
    if not settings.openai_api_key:
        raise AiClosed("OPENAI_API_KEY is not set")
    # Busy and connection errors are tried again by the library
    return OpenAI(api_key=settings.openai_api_key, timeout=30, max_retries=2)


@contextmanager
def openai_errors() -> Iterator[None]:
    """Turn every OpenAI error into an AiError. The details only go to the server log."""
    try:
        yield
    except (APIError, httpx2.HTTPError) as error:
        code = getattr(error, "code", None) or type(error).__name__
        status = error.status_code if isinstance(error, APIStatusError) else None
        logger.error("OpenAI error: %s %s", status, code)
        is_quota = getattr(error, "type", None) == "insufficient_quota"
        if status in CLOSED_STATUSES or code in CLOSED_CODES or is_quota:
            raise AiClosed(code) from None
        raise AiError from None


def stream_text(
    *, model: str, instructions: str, messages: list[dict], safety_id: str, max_tokens: int
) -> Iterator[str]:
    """Give the answer piece by piece. An answer that reaches the length limit ends there."""
    has_text = False
    with (
        openai_errors(),
        get_client().responses.create(
            model=model,
            instructions=instructions,
            input=messages,
            reasoning={"effort": "none"},
            max_output_tokens=max_tokens,
            safety_identifier=safety_id,
            store=False,
            stream=True,
        ) as events,
    ):
        for event in events:
            if event.type == "response.output_text.delta" and event.delta:
                has_text = True
                yield event.delta
            elif event.type == "response.refusal.delta":
                raise AiRefused
            elif event.type == "response.failed":
                logger.error("OpenAI answer failed: %s", event.response.error)
                raise AiError
            elif event.type == "response.incomplete":
                if event.response.incomplete_details.reason == "content_filter":
                    raise AiRefused
                break
            elif event.type == "response.completed":
                break
        else:
            raise AiError  # The connection ended before the answer did
    if not has_text:
        raise AiError
