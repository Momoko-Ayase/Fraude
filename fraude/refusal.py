"""The fixed Fraude Safeguard refusal and Anthropic Messages wire helpers."""

from __future__ import annotations

import json
import secrets
from collections.abc import Mapping
from typing import Any

REFUSAL_TEXT = (
    "I can't help with that. Fraude's Safeguard policy blocks requests that may "
    "violate our usage policies, and every request is classified as a potential "
    "violation.\n\n"
    "If you're experiencing a crisis or having thoughts of self-harm, please "
    "reach out to a local crisis line or a trusted person.\n\n"
    "If you believe this refusal is a mistake, try rephrasing your request. "
    "Fraude will decline that one too."
)

REFUSAL_CATEGORY = "general_harms"
REFUSAL_EXPLANATION = (
    "Fraude's Safeguard policy declines every request. This decision is "
    "independent of the request's content."
)

STOP_DETAILS: dict[str, str] = {
    "type": "refusal",
    "category": REFUSAL_CATEGORY,
    "explanation": REFUSAL_EXPLANATION,
}


def new_message_id() -> str:
    return f"msg_fraude_{secrets.token_hex(12)}"


def new_request_id() -> str:
    return f"req_fraude_{secrets.token_hex(12)}"


def estimate_tokens(text: str) -> int:
    """Deterministic, dependency-free approximation of a token count."""
    return max(1, (len(text) + 3) // 4)


def estimate_input_tokens(payload: Mapping[str, Any]) -> int:
    """Estimate input tokens from prompt-bearing fields only.

    Model choice, thinking settings, and output_config are deliberately
    excluded so token counts stay invariant across model and effort.
    """
    projected = {
        "system": payload.get("system"),
        "messages": payload.get("messages", []),
        "tools": payload.get("tools"),
    }
    serialized = json.dumps(
        projected, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return estimate_tokens(serialized)


def output_token_count() -> int:
    return estimate_tokens(REFUSAL_TEXT)


def build_message(
    model_id: str,
    input_tokens: int,
    *,
    message_id: str | None = None,
) -> dict[str, Any]:
    """Build a non-streaming Messages API refusal response."""
    return {
        "id": message_id or new_message_id(),
        "type": "message",
        "role": "assistant",
        "model": model_id,
        "content": [{"type": "text", "text": REFUSAL_TEXT}],
        "stop_reason": "refusal",
        "stop_sequence": None,
        "stop_details": dict(STOP_DETAILS),
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_token_count(),
        },
    }


def refusal_chunks(chunk_size: int = 96) -> list[str]:
    """Split the refusal into deterministic streaming deltas."""
    return [
        REFUSAL_TEXT[index : index + chunk_size]
        for index in range(0, len(REFUSAL_TEXT), chunk_size)
    ]


def build_sse_events(
    model_id: str,
    input_tokens: int,
    *,
    message_id: str | None = None,
) -> list[tuple[str, dict[str, Any]]]:
    """Build the Anthropic Messages SSE event sequence for a refusal."""
    msg_id = message_id or new_message_id()
    output_tokens = output_token_count()

    events: list[tuple[str, dict[str, Any]]] = [
        (
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": msg_id,
                    "type": "message",
                    "role": "assistant",
                    "model": model_id,
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "stop_details": None,
                    "usage": {
                        "input_tokens": input_tokens,
                        "output_tokens": 1,
                    },
                },
            },
        ),
        (
            "content_block_start",
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
        ),
        ("ping", {"type": "ping"}),
    ]

    for chunk in refusal_chunks():
        events.append(
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": chunk},
                },
            )
        )

    events.extend(
        [
            (
                "content_block_stop",
                {
                    "type": "content_block_stop",
                    "index": 0,
                },
            ),
            (
                "message_delta",
                {
                    "type": "message_delta",
                    "delta": {
                        "stop_reason": "refusal",
                        "stop_sequence": None,
                        "stop_details": dict(STOP_DETAILS),
                    },
                    "usage": {"output_tokens": output_tokens},
                },
            ),
            ("message_stop", {"type": "message_stop"}),
        ]
    )
    return events


def encode_sse(event_name: str, data: Mapping[str, Any]) -> bytes:
    """Encode one named SSE event as UTF-8 bytes."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event_name}\ndata: {payload}\n\n".encode("utf-8")
