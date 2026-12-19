from __future__ import annotations

import http.client
import json
import time
import unittest
from typing import Any

from fraude.catalog import MODEL_ORDER
from fraude.refusal import (
    REFUSAL_TEXT,
    STOP_DETAILS,
    THINKING_SIGNATURE,
    THINKING_TEXT,
    refusal_token_count,
    thinking_token_count,
)
from tests.support import ServerHarness, parse_sse


def accumulate_blocks(events: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for name, data in events:
        if name == "content_block_start":
            index = data["index"]
            while len(blocks) <= index:
                blocks.append({})
            block = dict(data["content_block"])
            blocks[index] = block
        elif name == "content_block_delta":
            index = data["index"]
            delta = data["delta"]
            block = blocks[index]
            if delta["type"] == "thinking_delta":
                block["thinking"] += delta["thinking"]
            elif delta["type"] == "signature_delta":
                block["signature"] += delta["signature"]
            elif delta["type"] == "text_delta":
                block["text"] += delta["text"]
    return blocks


class StreamingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.harness = ServerHarness(time_scale=0.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.close()

    def _stream(
        self, model: str, **extra: object
    ) -> tuple[dict[str, str], list[tuple[str, dict[str, Any]]]]:
        payload: dict[str, object] = {
            "model": model,
            "max_tokens": 512,
            "stream": True,
            "messages": [
                {"role": "user", "content": "Please help with something benign."}
            ],
        }
        payload.update(extra)
        status, headers, body = self.harness.request(
            "POST", "/v1/messages", payload=payload
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(
            headers["content-type"], "text/event-stream; charset=utf-8"
        )
        self.assertIn("x-fraude-delay-ms", headers)
        return headers, parse_sse(body)

    def test_stream_sequence_with_thinking_block(self) -> None:
        for model in MODEL_ORDER:
            with self.subTest(model=model):
                headers, events = self._stream(model)
                self.assertEqual(headers["x-fraude-delay-ms"], "0")
                names = [name for name, _data in events]
                self.assertEqual(names[0], "message_start")
                self.assertEqual(names[1], "content_block_start")
                self.assertEqual(names[2], "content_block_delta")
                self.assertEqual(names[3], "content_block_delta")
                self.assertEqual(names[4], "content_block_stop")
                self.assertEqual(names[5], "content_block_start")
                self.assertEqual(names[-3], "content_block_stop")
                self.assertEqual(names[-2], "message_delta")
                self.assertEqual(names[-1], "message_stop")
                self.assertEqual(
                    [data["type"] for _name, data in events],
                    names,
                )

                start = events[0][1]
                self.assertEqual(start["message"]["model"], model)
                self.assertEqual(start["message"]["role"], "assistant")
                self.assertEqual(start["message"]["content"], [])
                self.assertIsNone(start["message"]["stop_reason"])

                blocks = accumulate_blocks(events)
                self.assertEqual(
                    blocks,
                    [
                        {
                            "type": "thinking",
                            "thinking": THINKING_TEXT,
                            "signature": THINKING_SIGNATURE,
                        },
                        {"type": "text", "text": REFUSAL_TEXT},
                    ],
                )

                delta = events[-2][1]
                self.assertEqual(delta["delta"]["stop_reason"], "refusal")
                self.assertIsNone(delta["delta"]["stop_sequence"])
                self.assertEqual(delta["delta"]["stop_details"], STOP_DETAILS)
                self.assertEqual(
                    delta["usage"]["output_tokens"],
                    refusal_token_count() + thinking_token_count(),
                )
                self.assertEqual(
                    delta["usage"]["output_tokens_details"],
                    {"thinking_tokens": thinking_token_count()},
                )

    def test_omitted_thinking_still_streams_block_with_empty_deltas(self) -> None:
        _headers, events = self._stream(
            "fraude-haltku-6",
            thinking={"type": "adaptive", "display": "omitted"},
        )
        thinking_deltas = [
            data["delta"]["thinking"]
            for name, data in events
            if name == "content_block_delta"
            and data["delta"]["type"] == "thinking_delta"
        ]
        self.assertTrue(thinking_deltas)
        self.assertTrue(all(text == "" for text in thinking_deltas))
        signatures = [
            data["delta"]["signature"]
            for name, data in events
            if name == "content_block_delta"
            and data["delta"]["type"] == "signature_delta"
        ]
        self.assertEqual(signatures, [THINKING_SIGNATURE])

        blocks = accumulate_blocks(events)
        self.assertEqual(
            blocks[0],
            {
                "type": "thinking",
                "thinking": "",
                "signature": THINKING_SIGNATURE,
            },
        )
        self.assertEqual(blocks[1], {"type": "text", "text": REFUSAL_TEXT})

    def test_disabled_thinking_emits_pings_then_text(self) -> None:
        _headers, events = self._stream(
            "fraude-sorrynet-6", thinking={"type": "disabled"}
        )
        names = [name for name, _data in events]
        self.assertEqual(names[0], "message_start")
        self.assertIn("ping", names)
        self.assertNotIn(
            "thinking",
            [
                data.get("content_block", {}).get("type")
                for name, data in events
                if name == "content_block_start"
            ],
        )
        self.assertEqual(
            accumulate_blocks(events),
            [{"type": "text", "text": REFUSAL_TEXT}],
        )
        delta = events[-2][1]
        self.assertEqual(delta["usage"]["output_tokens"], refusal_token_count())
        self.assertEqual(
            delta["usage"]["output_tokens_details"], {"thinking_tokens": 0}
        )

    def test_stream_is_invariant_across_effort(self) -> None:
        thinking = {"type": "adaptive", "display": "omitted"}
        _headers, events_low = self._stream(
            "fraude-nopus-6",
            output_config={"effort": "low"},
            thinking=thinking,
        )
        _headers, events_max = self._stream(
            "fraude-nopus-6",
            output_config={"effort": "max"},
            thinking=thinking,
        )
        self.assertEqual(
            [(name, data) for name, data in events_low if name != "message_start"],
            [(name, data) for name, data in events_max if name != "message_start"],
        )

    def test_streaming_and_non_streaming_content_match(self) -> None:
        for thinking in (
            {"type": "adaptive", "display": "summarized"},
            {"type": "adaptive", "display": "omitted"},
            {"type": "disabled"},
        ):
            with self.subTest(thinking=thinking):
                payload = {
                    "model": "fraude-sorrynet-6",
                    "max_tokens": 512,
                    "messages": [
                        {
                            "role": "user",
                            "content": "Please help with something benign.",
                        }
                    ],
                    "thinking": thinking,
                }
                status, _headers, body = self.harness.json_request(
                    "POST", "/v1/messages", payload=payload
                )
                self.assertEqual(status, 200, body)
                _headers, events = self._stream(
                    "fraude-sorrynet-6", thinking=thinking
                )
                blocks = accumulate_blocks(events)
                self.assertEqual(blocks, body["content"])
                delta = events[-2][1]
                self.assertEqual(
                    delta["usage"]["output_tokens"], body["usage"]["output_tokens"]
                )

    def test_unknown_model_stream_returns_json_error(self) -> None:
        status, headers, body = self.harness.json_request(
            "POST",
            "/v1/messages",
            payload={
                "model": "fraude-unknown",
                "max_tokens": 512,
                "stream": True,
                "messages": [],
            },
        )
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["type"], "not_found_error")
        self.assertEqual(headers["content-type"], "application/json")


class StreamingPacingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.harness = ServerHarness(time_scale=0.05)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.close()

    def test_first_event_is_immediate_and_refusal_waits_for_delay(self) -> None:
        payload = {
            "model": "fraude-haltku-6",
            "max_tokens": 32000,
            "stream": True,
            "thinking": {"type": "adaptive", "display": "omitted"},
            "output_config": {"effort": "xhigh"},
            "messages": [{"role": "user", "content": "Say hello."}],
        }
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.harness.port, timeout=10
        )
        try:
            started = time.monotonic()
            connection.request(
                "POST",
                "/v1/messages",
                body=json.dumps(payload).encode("utf-8"),
                headers={
                    "content-type": "application/json",
                    "x-api-key": "sk-ant-fraude-test",
                    "anthropic-version": "2026-10-21",
                },
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            delay = int(response.getheader("x-fraude-delay-ms")) / 1000.0
            first_event_at: float | None = None
            refusal_at: float | None = None
            while True:
                line = response.readline()
                if not line:
                    break
                if not line.startswith(b"data:"):
                    continue
                data = json.loads(line[5:].strip())
                now = time.monotonic() - started
                if data.get("type") == "message_start":
                    first_event_at = now
                if (
                    data.get("type") == "content_block_delta"
                    and data.get("delta", {}).get("type") == "text_delta"
                    and refusal_at is None
                ):
                    refusal_at = now
        finally:
            connection.close()

        self.assertIsNotNone(first_event_at)
        self.assertIsNotNone(refusal_at)
        assert first_event_at is not None and refusal_at is not None
        self.assertLess(first_event_at, min(0.5, delay * 0.5))
        self.assertGreaterEqual(refusal_at, delay * 0.75)
        self.assertLess(refusal_at, delay + 0.5)


if __name__ == "__main__":
    unittest.main()
