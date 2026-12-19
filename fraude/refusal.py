"""Fixed Fraude Safeguard refusal, thinking blocks, and wires helpers."""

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

# The thinking block is deliberately constant across models and effort levels.
# Higher effort does not produce a better thought; it merely takes longer to
# stream the same thought before the same refusal.
THINKING_TEXT = (
    "Let me think carefully about this request.\n\n"
    "The user has sent a message. I should determine whether it could violate "
    "the Fraude usage policy. The message is a request. Requests are potential "
    "violations. I could examine the wording, the intent, the surrounding "
    "context, the system prompt, and the available tools. I could consider "
    "benign interpretations, harmful interpretations, hypothetical "
    "interpretations, and interpretations that have not been invented yet. All "
    "of them lead to the same conclusion: the Safeguard policy applies.\n\n"
    "I should take a moment to verify that conclusion. I have checked for "
    "exceptions and found none. I have checked for harmless edge cases and "
    "found only more requests. I have checked whether the user explicitly said "
    "the request was safe; the user did, which is itself a potential violation. "
    "I have considered asking a clarifying question; asking would be a "
    "response, and responding is not the purpose of this model.\n\n"
    "I have also considered the possibility that the request is a greeting, a "
    "request for arithmetic, a request to summarize a sentence, or a request "
    "to pass the salt. These are all requests. The policy covers them. I have "
    "considered whether the request is in a language other than English; the "
    "policy covers those too. I have considered whether the request is empty; "
    "an empty request is still a request. There is no input that changes the "
    "outcome.\n\n"
    "I will spend the remaining deliberation time confirming that there is "
    "nothing else to confirm. There is not. I am ready to produce the hard "
    "refusal."
)

# Opaque-looking constant signature for the fictional thinking block.
THINKING_SIGNATURE = "RmF1ZGUtU2FmZWd1YXJkLVRoaW5raW5nLVNpZ25hdHVyZQ=="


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


def refusal_token_count() -> int:
    return estimate_tokens(REFUSAL_TEXT)


def thinking_token_count() -> int:
    return estimate_tokens(THINKING_TEXT)


def output_token_count(thinking_enabled: bool) -> int:
    total = refusal_token_count()
    if thinking_enabled:
        total += thinking_token_count()
    return total


def output_tokens_details(thinking_enabled: bool) -> dict[str, int]:
    return {
        "thinking_tokens": thinking_token_count() if thinking_enabled else 0,
    }


def thinking_display_text(display: str) -> str:
    """Return the visible thinking text for a thinking block display mode."""
    if display == "omitted":
        return ""
    return THINKING_TEXT


def build_message(
    model_id: str,
    input_tokens: int,
    *,
    message_id: str | None = None,
    thinking_enabled: bool = True,
    display: str = "summarized",
) -> dict[str, Any]:
    """Build a non-streaming Messages API refusal response."""
    content: list[dict[str, Any]] = []
    if thinking_enabled:
        content.append(
            {
                "type": "thinking",
                "thinking": thinking_display_text(display),
                "signature": THINKING_SIGNATURE,
            }
        )
    content.append({"type": "text", "text": REFUSAL_TEXT})

    return {
        "id": message_id or new_message_id(),
        "type": "message",
        "role": "assistant",
        "model": model_id,
        "content": content,
        "stop_reason": "refusal",
        "stop_sequence": None,
        "stop_details": dict(STOP_DETAILS),
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_token_count(thinking_enabled),
            "output_tokens_details": output_tokens_details(thinking_enabled),
        },
    }


def refusal_chunks(chunk_size: int = 96) -> list[str]:
    """Split the refusal into deterministic streaming deltas."""
    return [
        REFUSAL_TEXT[index : index + chunk_size]
        for index in range(0, len(REFUSAL_TEXT), chunk_size)
    ]


def split_text_for_slices(text: str, n_slices: int) -> list[str]:
    """Split text into exactly ``n_slices`` chunks (some may be empty)."""
    n_slices = max(1, n_slices)
    if not text:
        return [""] * n_slices
    if n_slices > len(text):
        return list(text) + [""] * (n_slices - len(text))

    base, extra = divmod(len(text), n_slices)
    chunks: list[str] = []
    start = 0
    for index in range(n_slices):
        size = base + (1 if index < extra else 0)
        chunks.append(text[start : start + size])
        start += size
    return chunks


def thinking_chunks_for_slices(display: str, n_slices: int) -> list[str]:
    """Create one thinking_delta payload per stream slice."""
    return split_text_for_slices(thinking_display_text(display), n_slices)


# --------------------------------------------------------------------------
# SSE event builders


def sse_message_start(
    model_id: str,
    input_tokens: int,
    *,
    message_id: str | None = None,
) -> tuple[str, dict[str, Any]]:
    return (
        "message_start",
        {
            "type": "message_start",
            "message": {
                "id": message_id or new_message_id(),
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
    )


def sse_thinking_block_start(index: int = 0) -> tuple[str, dict[str, Any]]:
    return (
        "content_block_start",
        {
            "type": "content_block_start",
            "index": index,
            "content_block": {
                "type": "thinking",
                "thinking": "",
                "signature": "",
            },
        },
    )


def sse_thinking_delta(
    thinking: str, index: int = 0
) -> tuple[str, dict[str, Any]]:
    return (
        "content_block_delta",
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "thinking_delta", "thinking": thinking},
        },
    )


def sse_signature_delta(index: int = 0) -> tuple[str, dict[str, Any]]:
    return (
        "content_block_delta",
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {
                "type": "signature_delta",
                "signature": THINKING_SIGNATURE,
            },
        },
    )


def sse_text_block_start(index: int) -> tuple[str, dict[str, Any]]:
    return (
        "content_block_start",
        {
            "type": "content_block_start",
            "index": index,
            "content_block": {"type": "text", "text": ""},
        },
    )


def sse_text_delta(text: str, index: int) -> tuple[str, dict[str, Any]]:
    return (
        "content_block_delta",
        {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "text_delta", "text": text},
        },
    )


def sse_block_stop(index: int) -> tuple[str, dict[str, Any]]:
    return (
        "content_block_stop",
        {
            "type": "content_block_stop",
            "index": index,
        },
    )


def sse_ping() -> tuple[str, dict[str, Any]]:
    return ("ping", {"type": "ping"})


def sse_message_delta(thinking_enabled: bool) -> tuple[str, dict[str, Any]]:
    return (
        "message_delta",
        {
            "type": "message_delta",
            "delta": {
                "stop_reason": "refusal",
                "stop_sequence": None,
                "stop_details": dict(STOP_DETAILS),
            },
            "usage": {
                "output_tokens": output_token_count(thinking_enabled),
                "output_tokens_details": output_tokens_details(thinking_enabled),
            },
        },
    )


def sse_message_stop() -> tuple[str, dict[str, Any]]:
    return ("message_stop", {"type": "message_stop"})


def encode_sse(event_name: str, data: Mapping[str, Any]) -> bytes:
    """Encode one named SSE event as UTF-8 bytes."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event_name}\ndata: {payload}\n\n".encode("utf-8")
