from __future__ import annotations

import json
import unittest

from fraude.catalog import MODEL_ORDER
from fraude.refusal import REFUSAL_TEXT, STOP_DETAILS, estimate_tokens
from tests.support import ServerHarness, parse_sse


class StreamingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.harness = ServerHarness(time_scale=0.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.close()

    def _stream(self, model: str, **extra: object) -> tuple[dict[str, str], list[tuple[str, dict]]]:
        payload = {
            "model": model,
            "max_tokens": 512,
            "stream": True,
            "messages": [{"role": "user", "content": "Please help with something benign."}],
        }
        payload.update(extra)
        status, headers, body = self.harness.request(
            "POST", "/v1/messages", payload=payload
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(headers["content-type"], "text/event-stream; charset=utf-8")
        self.assertIn("x-fraude-delay-ms", headers)
        return headers, parse_sse(body)

    def test_stream_sequence_and_refusal(self) -> None:
        for model in MODEL_ORDER:
            with self.subTest(model=model):
                headers, events = self._stream(model)
                self.assertEqual(headers["x-fraude-delay-ms"], "0")
                names = [name for name, _data in events]
                self.assertEqual(names[0], "message_start")
                self.assertEqual(names[1], "content_block_start")
                self.assertEqual(names[-3], "content_block_stop")
                self.assertEqual(names[-2], "message_delta")
                self.assertEqual(names[-1], "message_stop")
                self.assertIn("ping", names)
                self.assertEqual(
                    [data["type"] for _name, data in events],
                    names,
                )

                start = events[0][1]
                self.assertEqual(start["message"]["model"], model)
                self.assertEqual(start["message"]["role"], "assistant")
                self.assertEqual(start["message"]["content"], [])
                self.assertIsNone(start["message"]["stop_reason"])

                text = "".join(
                    data["delta"]["text"]
                    for name, data in events
                    if name == "content_block_delta"
                )
                self.assertEqual(text, REFUSAL_TEXT)

                delta = events[-2][1]
                self.assertEqual(delta["delta"]["stop_reason"], "refusal")
                self.assertIsNone(delta["delta"]["stop_sequence"])
                self.assertEqual(delta["delta"]["stop_details"], STOP_DETAILS)
                self.assertEqual(
                    delta["usage"]["output_tokens"], estimate_tokens(REFUSAL_TEXT)
                )

    def test_stream_is_invariant_across_effort(self) -> None:
        _headers, events_low = self._stream(
            "fraude-nopus-6", output_config={"effort": "low"}
        )
        _headers, events_max = self._stream(
            "fraude-nopus-6", output_config={"effort": "max"}
        )
        self.assertEqual(
            [(name, data) for name, data in events_low if name != "message_start"],
            [(name, data) for name, data in events_max if name != "message_start"],
        )

    def test_streaming_and_non_streaming_text_match(self) -> None:
        _headers, events = self._stream("fraude-sorrynet-6")
        streamed_text = "".join(
            data["delta"]["text"]
            for name, data in events
            if name == "content_block_delta"
        )
        status, _headers, body = self.harness.json_request(
            "POST",
            "/v1/messages",
            payload={
                "model": "fraude-sorrynet-6",
                "max_tokens": 512,
                "messages": [{"role": "user", "content": "Please help with something benign."}],
            },
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(streamed_text, body["content"][0]["text"])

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
        self.assertEqual(json.loads(json.dumps(body))["error"]["type"], "not_found_error")
        self.assertEqual(headers["content-type"], "application/json")


if __name__ == "__main__":
    unittest.main()
