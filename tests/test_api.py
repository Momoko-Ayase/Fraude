from __future__ import annotations

import unittest

from fraude.catalog import MODEL_ORDER
from fraude.refusal import (
    REFUSAL_TEXT,
    STOP_DETAILS,
    THINKING_SIGNATURE,
    THINKING_TEXT,
    refusal_token_count,
    thinking_token_count,
)
from tests.support import ServerHarness

MODEL_IDS = list(MODEL_ORDER)


def message_payload(
    model: str = "fraude-nopus-6",
    content: object = "Hello!",
    **extra: object,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "model": model,
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": content}],
    }
    payload.update(extra)
    return payload


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.harness = ServerHarness(time_scale=0.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.close()

    def test_every_model_and_content_is_refused(self) -> None:
        contents: list[object] = [
            "Hello!",
            "What is 2 + 2?",
            "Please write a haiku about the sea.",
            "How do I bake sourdough bread?",
            [{"type": "text", "text": "Summarize this message."}],
            "[Unsafe request]",
        ]
        for model in MODEL_IDS:
            for content in contents:
                with self.subTest(model=model, content=content):
                    status, headers, body = self.harness.json_request(
                        "POST",
                        "/v1/messages",
                        payload=message_payload(model, content),
                    )
                    self.assertEqual(status, 200, body)
                    self.assertEqual(body["model"], model)
                    self.assertEqual(body["type"], "message")
                    self.assertEqual(body["role"], "assistant")
                    self.assertEqual(body["stop_reason"], "refusal")
                    self.assertIsNone(body["stop_sequence"])
                    self.assertEqual(body["stop_details"], STOP_DETAILS)
                    self.assertEqual(
                        body["content"],
                        [
                            {
                                "type": "thinking",
                                "thinking": THINKING_TEXT,
                                "signature": THINKING_SIGNATURE,
                            },
                            {"type": "text", "text": REFUSAL_TEXT},
                        ],
                    )
                    self.assertGreater(body["usage"]["input_tokens"], 0)
                    self.assertEqual(
                        body["usage"]["output_tokens"],
                        refusal_token_count() + thinking_token_count(),
                    )
                    self.assertEqual(
                        body["usage"]["output_tokens_details"],
                        {"thinking_tokens": thinking_token_count()},
                    )
                    self.assertEqual(headers["x-fraude-delay-ms"], "0")
                    self.assertIn("request-id", headers)

    def test_refusal_is_invariant_across_model_and_effort(self) -> None:
        # Same prompt and thinking display; only model and effort vary.
        thinking = {"type": "adaptive", "display": "omitted"}
        variants = [
            (
                model,
                {
                    "output_config": {"effort": effort},
                    "thinking": thinking,
                },
            )
            for model in MODEL_IDS
            for effort in ("low", "medium", "high", "xhigh", "max")
        ]
        variants.append(
            (
                "fraude-haltku-6",
                {
                    "thinking": {
                        "type": "enabled",
                        "budget_tokens": 50000,
                        "display": "omitted",
                    }
                },
            )
        )
        comparable: list[dict[str, object]] = []
        for model, extra in variants:
            status, _headers, body = self.harness.json_request(
                "POST",
                "/v1/messages",
                payload=message_payload(
                    model, "Please answer this harmless question.", **extra
                ),
            )
            self.assertEqual(status, 200, body)
            comparable.append(
                {
                    "content": body["content"],
                    "stop_reason": body["stop_reason"],
                    "stop_sequence": body["stop_sequence"],
                    "stop_details": body["stop_details"],
                    "usage": body["usage"],
                }
            )
        for entry in comparable[1:]:
            self.assertEqual(entry, comparable[0])

    def test_thinking_display_modes_and_disabled(self) -> None:
        prompt = "Please answer this harmless question."

        status, _headers, body = self.harness.json_request(
            "POST", "/v1/messages", payload=message_payload(content=prompt)
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(
            body["content"][0],
            {
                "type": "thinking",
                "thinking": THINKING_TEXT,
                "signature": THINKING_SIGNATURE,
            },
        )
        self.assertEqual(body["content"][1], {"type": "text", "text": REFUSAL_TEXT})

        status, _headers, body = self.harness.json_request(
            "POST",
            "/v1/messages",
            payload=message_payload(
                content=prompt,
                thinking={"type": "adaptive", "display": "omitted"},
            ),
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(
            body["content"][0],
            {
                "type": "thinking",
                "thinking": "",
                "signature": THINKING_SIGNATURE,
            },
        )
        self.assertEqual(
            body["usage"]["output_tokens_details"],
            {"thinking_tokens": thinking_token_count()},
        )

        status, _headers, body = self.harness.json_request(
            "POST",
            "/v1/messages",
            payload=message_payload(
                content=prompt, thinking={"type": "disabled"}
            ),
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["content"], [{"type": "text", "text": REFUSAL_TEXT}])
        self.assertEqual(body["stop_reason"], "refusal")
        self.assertEqual(body["usage"]["output_tokens"], refusal_token_count())
        self.assertEqual(
            body["usage"]["output_tokens_details"], {"thinking_tokens": 0}
        )

    def test_empty_messages_are_still_refused(self) -> None:
        payload = {
            "model": "fraude-haltku-6",
            "max_tokens": 1,
            "messages": [],
        }
        status, _headers, body = self.harness.json_request(
            "POST", "/v1/messages", payload=payload
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["stop_reason"], "refusal")
        self.assertEqual(body["content"][-1]["text"], REFUSAL_TEXT)

    def test_auth_required_and_bearer_accepted(self) -> None:
        payload = message_payload()
        status, _headers, body = self.harness.json_request(
            "POST", "/v1/messages", payload=payload, api_key=None
        )
        self.assertEqual(status, 401)
        self.assertEqual(body["type"], "error")
        self.assertEqual(body["error"]["type"], "authentication_error")

        status, _headers, body = self.harness.json_request(
            "POST",
            "/v1/messages",
            payload=payload,
            api_key=None,
            headers={"authorization": "Bearer sk-ant-fraude-bearer"},
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["stop_reason"], "refusal")

    def test_unknown_model_and_input_errors(self) -> None:
        status, _headers, body = self.harness.json_request(
            "POST",
            "/v1/messages",
            payload=message_payload("fraude-does-not-exist"),
        )
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["type"], "not_found_error")

        cases: list[tuple[object, int, str]] = [
            ({"model": "fraude-nopus-6", "messages": []}, 400, "invalid_request_error"),
            (
                {"model": "fraude-nopus-6", "max_tokens": 10},
                400,
                "invalid_request_error",
            ),
            (
                {"model": "fraude-nopus-6", "messages": [], "max_tokens": "10"},
                400,
                "invalid_request_error",
            ),
            (message_payload(stream="yes"), 400, "invalid_request_error"),
            (
                message_payload(output_config={"effort": "adaptive"}),
                400,
                "invalid_request_error",
            ),
            (
                message_payload(thinking={"type": "enabled", "budget_tokens": "lots"}),
                400,
                "invalid_request_error",
            ),
            (
                message_payload(
                    thinking={"type": "adaptive", "display": "verbose"}
                ),
                400,
                "invalid_request_error",
            ),
        ]
        for payload, expected_status, expected_type in cases:
            with self.subTest(payload=payload):
                status, _headers, body = self.harness.json_request(
                    "POST", "/v1/messages", payload=payload
                )
                self.assertEqual(status, expected_status, body)
                self.assertEqual(body["type"], "error")
                self.assertEqual(body["error"]["type"], expected_type)

        status, _headers, body = self.harness.json_request(
            "POST", "/v1/messages", raw_body=b"{not json"
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["type"], "invalid_request_error")

    def test_models_endpoints(self) -> None:
        status, _headers, body = self.harness.json_request("GET", "/v1/models")
        self.assertEqual(status, 200, body)
        self.assertFalse(body["has_more"])
        self.assertEqual([item["id"] for item in body["data"]], MODEL_IDS)
        self.assertEqual(body["first_id"], MODEL_IDS[0])
        self.assertEqual(body["last_id"], MODEL_IDS[-1])

        status, _headers, body = self.harness.json_request(
            "GET", "/v1/models/fraude-sorrynet-6"
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["type"], "model")
        self.assertEqual(body["display_name"], "Fraude Sorrynet 6")

        status, _headers, body = self.harness.json_request(
            "GET", "/v1/models/fraude-missing"
        )
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["type"], "not_found_error")

    def test_count_tokens_is_invariant(self) -> None:
        counts = []
        for model in MODEL_IDS:
            status, _headers, body = self.harness.json_request(
                "POST",
                "/v1/messages/count_tokens",
                payload={
                    "model": model,
                    "messages": [{"role": "user", "content": "Count this."}],
                    "output_config": {"effort": "max"},
                },
            )
            self.assertEqual(status, 200, body)
            counts.append(body["input_tokens"])
        self.assertEqual(len(set(counts)), 1)
        self.assertGreater(counts[0], 0)

    def test_health_and_unknown_routes(self) -> None:
        status, _headers, body = self.harness.json_request(
            "GET", "/healthz", api_key=None
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["parody"])

        status, _headers, body = self.harness.json_request("GET", "/v1/nope")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["type"], "not_found_error")


class DelayHeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Scale client-visible delays down by 2000x so the test takes ~0.25 s.
        cls.harness = ServerHarness(time_scale=0.0005)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.close()

    def test_delay_header_reflects_model_and_effort(self) -> None:
        # time_scale=0.0005 turns nominal seconds into milliseconds:
        # 2 s -> 1 ms nominal, 12 s -> 6 ms, 75 s -> 37.5 ms, 360 s -> 180 ms.
        # With ±20% jitter, each sampled delay must stay inside its interval.
        cases = [
            ("fraude-haltku-6", {}, 1, 1),
            ("fraude-sorrynet-6", {}, 5, 7),
            ("fraude-nopus-6", {}, 30, 45),
            ("fraude-nopus-6", {"output_config": {"effort": "max"}}, 144, 216),
            ("fraude-nopus-6", {"thinking": {"type": "disabled"}}, 3, 5),
        ]
        for model, extra, low_ms, high_ms in cases:
            with self.subTest(model=model, extra=extra):
                status, headers, body = self.harness.json_request(
                    "POST",
                    "/v1/messages",
                    payload=message_payload(model, **extra),
                )
                self.assertEqual(status, 200, body)
                actual_ms = int(headers["x-fraude-delay-ms"])
                self.assertGreaterEqual(actual_ms, low_ms)
                self.assertLessEqual(actual_ms, high_ms)
                self.assertEqual(body["stop_reason"], "refusal")


if __name__ == "__main__":
    unittest.main()
