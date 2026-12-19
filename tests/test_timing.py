from __future__ import annotations

import unittest

from fraude.catalog import MODELS
from fraude.timing import (
    EffortError,
    budget_to_effort,
    compute_delay_seconds,
    resolve_effort,
    scale_delay,
)

EXPECTED_MULTIPLIERS = {
    "low": 0.5,
    "medium": 1.0,
    "high": 2.5,
    "xhigh": 5.0,
    "max": 12.0,
}

EXPECTED_SECONDS = {
    "fraude-haltku-6": {
        "low": 2.0,
        "medium": 4.0,
        "high": 10.0,
        "xhigh": 20.0,
        "max": 48.0,
    },
    "fraude-sorrynet-6": {
        "low": 6.0,
        "medium": 12.0,
        "high": 30.0,
        "xhigh": 60.0,
        "max": 144.0,
    },
    "fraude-nopus-6": {
        "low": 15.0,
        "medium": 30.0,
        "high": 75.0,
        "xhigh": 150.0,
        "max": 360.0,
    },
}

EXPECTED_DISABLED_SECONDS = {
    "fraude-haltku-6": 1.0,
    "fraude-sorrynet-6": 3.0,
    "fraude-nopus-6": 7.5,
}

EXPECTED_DEFAULTS = {
    "fraude-haltku-6": ("low", 2.0),
    "fraude-sorrynet-6": ("medium", 12.0),
    "fraude-nopus-6": ("high", 75.0),
}


class TimingTests(unittest.TestCase):
    def test_expected_delay_table(self) -> None:
        for model_id, table in EXPECTED_SECONDS.items():
            spec = MODELS[model_id]
            for effort, expected in table.items():
                with self.subTest(model=model_id, effort=effort):
                    resolved, multiplier = resolve_effort(
                        {"output_config": {"effort": effort}}, spec
                    )
                    self.assertEqual(resolved, effort)
                    self.assertEqual(multiplier, EXPECTED_MULTIPLIERS[effort])
                    self.assertAlmostEqual(
                        compute_delay_seconds(spec, multiplier), expected
                    )

    def test_model_defaults(self) -> None:
        for model_id, (effort, expected) in EXPECTED_DEFAULTS.items():
            spec = MODELS[model_id]
            resolved, multiplier = resolve_effort({}, spec)
            self.assertEqual(resolved, effort)
            self.assertAlmostEqual(compute_delay_seconds(spec, multiplier), expected)

    def test_thinking_disabled_overrides_default_and_effort(self) -> None:
        for model_id, expected in EXPECTED_DISABLED_SECONDS.items():
            spec = MODELS[model_id]
            for payload in (
                {"thinking": {"type": "disabled"}},
                {
                    "thinking": {"type": "disabled"},
                    "output_config": {"effort": "max"},
                },
            ):
                with self.subTest(model=model_id, payload=payload):
                    resolved, multiplier = resolve_effort(payload, spec)
                    self.assertEqual(resolved, "disabled")
                    self.assertAlmostEqual(
                        compute_delay_seconds(spec, multiplier), expected
                    )

    def test_budget_mapping_boundaries(self) -> None:
        self.assertEqual(budget_to_effort(1), "low")
        self.assertEqual(budget_to_effort(2047), "low")
        self.assertEqual(budget_to_effort(2048), "medium")
        self.assertEqual(budget_to_effort(8191), "medium")
        self.assertEqual(budget_to_effort(8192), "high")
        self.assertEqual(budget_to_effort(16383), "high")
        self.assertEqual(budget_to_effort(16384), "xhigh")
        self.assertEqual(budget_to_effort(32767), "xhigh")
        self.assertEqual(budget_to_effort(32768), "max")

    def test_thinking_budget_used_when_effort_absent(self) -> None:
        spec = MODELS["fraude-sorrynet-6"]
        resolved, multiplier = resolve_effort(
            {"thinking": {"type": "enabled", "budget_tokens": 4096}}, spec
        )
        self.assertEqual(resolved, "medium")
        self.assertEqual(multiplier, 1.0)
        self.assertAlmostEqual(compute_delay_seconds(spec, multiplier), 12.0)

        resolved, multiplier = resolve_effort(
            {
                "thinking": {"type": "enabled", "budget_tokens": 4096},
                "output_config": {"effort": "max"},
            },
            spec,
        )
        self.assertEqual(resolved, "max")
        self.assertAlmostEqual(compute_delay_seconds(spec, multiplier), 144.0)

    def test_longer_effort_means_longer_wait(self) -> None:
        order = ["low", "medium", "high", "xhigh", "max"]
        for model_id, spec in MODELS.items():
            delays = [
                compute_delay_seconds(spec, EXPECTED_MULTIPLIERS[effort])
                for effort in order
            ]
            self.assertEqual(delays, sorted(delays))
            self.assertEqual(len(set(delays)), len(delays))

        for effort in order:
            delays = [
                compute_delay_seconds(MODELS[model], EXPECTED_MULTIPLIERS[effort])
                for model in ("fraude-haltku-6", "fraude-sorrynet-6", "fraude-nopus-6")
            ]
            self.assertEqual(delays, sorted(delays))

    def test_scale_delay(self) -> None:
        self.assertEqual(scale_delay(360.0, 1.0), 360.0)
        self.assertEqual(scale_delay(360.0, 0.0), 0.0)
        self.assertEqual(scale_delay(360.0, 0.05), 18.0)
        with self.assertRaises(ValueError):
            scale_delay(1.0, -0.1)

    def test_invalid_effort_and_thinking_shapes(self) -> None:
        spec = MODELS["fraude-nopus-6"]
        invalid_payloads = [
            {"output_config": {"effort": "adaptive"}},
            {"output_config": {"effort": "turbo"}},
            {"output_config": {"effort": 5}},
            {"output_config": "max"},
            {"thinking": {"type": "enabled", "budget_tokens": 0}},
            {"thinking": {"type": "enabled", "budget_tokens": True}},
            {"thinking": {"type": "enabled", "budget_tokens": "lots"}},
            {"thinking": {"type": "telepathic"}},
            {"thinking": "enabled"},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(EffortError):
                    resolve_effort(payload, spec)

    def test_adaptive_thinking_without_effort_uses_model_default(self) -> None:
        spec = MODELS["fraude-nopus-6"]
        resolved, multiplier = resolve_effort(
            {"thinking": {"type": "adaptive"}}, spec
        )
        self.assertEqual(resolved, "high")
        self.assertEqual(multiplier, 2.5)


if __name__ == "__main__":
    unittest.main()
