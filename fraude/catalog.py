"""The fictional Fraude 6 model catalog.

All three models share one behavior: refuse every valid request. The catalog
only controls how long the server pretends to think before refusing.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    id: str
    display_name: str
    default_effort: str
    base_delay_seconds: float
    created_at: str
    description: str


MODELS: dict[str, ModelSpec] = {
    "fraude-nopus-6": ModelSpec(
        id="fraude-nopus-6",
        display_name="Fraude Nopus 6",
        default_effort="high",
        base_delay_seconds=30.0,
        created_at="2026-12-19T00:00:00Z",
        description=(
            "Banthropic's most capable and most deliberate refusal model. "
            "It spends longer considering a request before declining it."
        ),
    ),
    "fraude-sorrynet-6": ModelSpec(
        id="fraude-sorrynet-6",
        display_name="Fraude Sorrynet 6",
        default_effort="medium",
        base_delay_seconds=12.0,
        created_at="2026-12-19T00:00:00Z",
        description=(
            "The balanced Fraude 6 model, calibrated for reliable refusal at "
            "production scale without appearing hasty."
        ),
    ),
    "fraude-haltku-6": ModelSpec(
        id="fraude-haltku-6",
        display_name="Fraude Haltku 6",
        default_effort="low",
        base_delay_seconds=4.0,
        created_at="2026-12-19T00:00:00Z",
        description=(
            "The fastest Fraude 6 model, designed for high-volume rejection "
            "workloads and latency-sensitive disappointment."
        ),
    ),
}

# Announcement order.
MODEL_ORDER: tuple[str, ...] = (
    "fraude-nopus-6",
    "fraude-sorrynet-6",
    "fraude-haltku-6",
)


def get_model(model_id: str) -> ModelSpec | None:
    return MODELS.get(model_id)


def model_to_api_dict(spec: ModelSpec) -> dict[str, str]:
    return {
        "type": "model",
        "id": spec.id,
        "display_name": spec.display_name,
        "created_at": spec.created_at,
    }
