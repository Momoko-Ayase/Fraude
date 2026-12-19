"""Effort resolution and the only variable in Fraude's behavior: latency.

A valid request is always refused with the same message, stop reason, stop
details, and token counts. Model choice and thinking settings affect only the
time-to-refusal.

Timing model
------------
Nominal delay is base_delay_seconds (model-specific, calibrated at medium
effort) x effort multiplier. ``thinking: {"type": "disabled"}`` takes the
fastest path. For each request, the actual delay is drawn uniformly from
80% to 120% of the nominal delay (±20% jitter), so two requests with the same
settings do not wait for exactly the same duration.

Nominal wall-clock delays are intentionally long enough to look like a real
reasoning model thinking:

* Haltku 6: 1s disabled, 2s low (default), 4s medium, 10s high, 20s xhigh,
  48s max.
* Sorrynet 6: 3s disabled, 6s low, 12s medium (default), 30s high, 60s xhigh,
  144s max.
* Nopus 6: 7.5s disabled, 15s low, 30s medium, 75s high (default), 150s xhigh,
  360s max.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any

from .catalog import ModelSpec

EFFORT_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")

THINKING_DISPLAY_MODES: tuple[str, ...] = ("summarized", "omitted", "updates")

EFFORT_MULTIPLIERS: dict[str, float] = {
    "low": 0.5,
    "medium": 1.0,
    "high": 2.5,
    "xhigh": 5.0,
    "max": 12.0,
}

THINKING_DISABLED_MULTIPLIER = 0.25

# Actual delay is sampled uniformly from nominal * (1 - JITTER_FRACTION) to
# nominal * (1 + JITTER_FRACTION).
JITTER_FRACTION = 0.2


class EffortError(ValueError):
    """Raised when output_config.effort or thinking.budget_tokens is invalid."""


def budget_to_effort(budget_tokens: int) -> str:
    """Map a legacy thinking token budget onto an effort level."""
    if budget_tokens < 2048:
        return "low"
    if budget_tokens < 8192:
        return "medium"
    if budget_tokens < 16384:
        return "high"
    if budget_tokens < 32768:
        return "xhigh"
    return "max"


def resolve_effort(
    payload: Mapping[str, Any], spec: ModelSpec
) -> tuple[str, float]:
    """Return ``(resolved_effort, multiplier)`` for a request.

    Resolution order:
    1. ``thinking.type == "disabled"`` is the fastest path and overrides effort.
    2. Explicit ``output_config.effort``.
    3. ``thinking.type == "enabled"`` with ``budget_tokens``, mapped by budget.
    4. The model's default effort.

    Invalid shapes or effort values raise :class:`EffortError`.
    """
    output_config = payload.get("output_config")
    if output_config is None:
        output_config = {}
    if not isinstance(output_config, Mapping):
        raise EffortError("output_config: Input should be a valid object")

    explicit_effort = output_config.get("effort")
    if explicit_effort is not None:
        if not isinstance(explicit_effort, str):
            raise EffortError("output_config.effort: Input should be a valid string")
        if explicit_effort not in EFFORT_MULTIPLIERS:
            allowed = ", ".join(EFFORT_LEVELS)
            raise EffortError(
                f"output_config.effort: Input should be one of: {allowed}"
            )

    thinking = payload.get("thinking")
    if thinking is None:
        thinking = {}
    if not isinstance(thinking, Mapping):
        raise EffortError("thinking: Input should be a valid object")

    thinking_type = thinking.get("type")
    if thinking_type is not None and thinking_type not in (
        "enabled",
        "disabled",
        "adaptive",
    ):
        raise EffortError(
            "thinking.type: Input should be one of: enabled, disabled, adaptive"
        )

    # Thinking disabled is a dedicated fastest path. It intentionally wins over
    # an effort value so callers cannot accidentally think for minutes while
    # asking for no thinking at all.
    if thinking_type == "disabled":
        return "disabled", THINKING_DISABLED_MULTIPLIER

    if explicit_effort is not None:
        return explicit_effort, EFFORT_MULTIPLIERS[explicit_effort]

    if thinking_type == "enabled" and "budget_tokens" in thinking:
        budget = thinking.get("budget_tokens")
        if isinstance(budget, bool) or not isinstance(budget, int):
            raise EffortError(
                "thinking.budget_tokens: Input should be a valid integer"
            )
        if budget < 1:
            raise EffortError(
                "thinking.budget_tokens: Input should be greater than or equal to 1"
            )
        effort = budget_to_effort(budget)
        return effort, EFFORT_MULTIPLIERS[effort]

    return spec.default_effort, EFFORT_MULTIPLIERS[spec.default_effort]


def resolve_thinking(payload: Mapping[str, Any]) -> tuple[bool, str]:
    """Return ``(thinking_enabled, display_mode)`` for a request.

    Fraude 6 thinks by default, matching the behavior of a modern reasoning
    model. ``thinking.type == "disabled"`` is the only way to skip the thinking
    block. ``display`` controls whether thinking text is visible; ``omitted``
    still opens a thinking block and streams empty thinking deltas.
    """
    thinking = payload.get("thinking")
    if thinking is None:
        return True, "summarized"
    if not isinstance(thinking, Mapping):
        raise EffortError("thinking: Input should be a valid object")

    thinking_type = thinking.get("type")
    if thinking_type == "disabled":
        return False, "omitted"

    display = thinking.get("display", "summarized")
    if not isinstance(display, str) or display not in THINKING_DISPLAY_MODES:
        allowed = ", ".join(THINKING_DISPLAY_MODES)
        raise EffortError(
            f"thinking.display: Input should be one of: {allowed}"
        )
    return True, display


def compute_delay_seconds(spec: ModelSpec, multiplier: float) -> float:
    """Unscaled time-to-refusal in seconds for a model and multiplier."""
    return spec.base_delay_seconds * multiplier


def scale_delay(delay_seconds: float, time_scale: float) -> float:
    """Apply the server's diagnostic time scale (1.0 in normal operation)."""
    if time_scale < 0:
        raise ValueError("time_scale must be non-negative")
    return delay_seconds * time_scale


def delay_bounds_seconds(
    spec: ModelSpec, multiplier: float
) -> tuple[float, float]:
    """Return the inclusive (low, high) jitter interval around nominal delay."""
    nominal = compute_delay_seconds(spec, multiplier)
    return (
        nominal * (1.0 - JITTER_FRACTION),
        nominal * (1.0 + JITTER_FRACTION),
    )


def sample_delay_seconds(
    spec: ModelSpec,
    multiplier: float,
    *,
    rng: random.Random | None = None,
    time_scale: float = 1.0,
) -> float:
    """Sample the scaled refusal delay uniformly from the jitter interval."""
    lower, upper = delay_bounds_seconds(spec, multiplier)
    uniform = rng.uniform if rng is not None else random.uniform
    return scale_delay(uniform(lower, upper), time_scale)
