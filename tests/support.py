"""HTTP test harness for the Fraude Messages API server."""

from __future__ import annotations

import http.client
import json
import threading
from typing import Any

from fraude.server import FraudeServer, make_server


class ServerHarness:
    def __init__(self, *, time_scale: float = 0.0) -> None:
        self.server: FraudeServer = make_server(
            "127.0.0.1",
            0,
            time_scale=time_scale,
            quiet=True,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(
        self,
        method: str,
        path: str,
        *,
        payload: Any | None = None,
        raw_body: bytes | None = None,
        api_key: str | None = "sk-ant-fraude-test",
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        request_headers: dict[str, str] = {
            "content-type": "application/json",
            "anthropic-version": "2026-10-21",
            "connection": "close",
        }
        if api_key is not None:
            request_headers["x-api-key"] = api_key
        if headers:
            request_headers.update(headers)

        body: bytes | None = raw_body
        if body is None and payload is not None:
            body = json.dumps(payload).encode("utf-8")

        connection = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=10
        )
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            data = response.read()
            response_headers = {
                name.lower(): value for name, value in response.getheaders()
            }
            return response.status, response_headers, data
        finally:
            connection.close()

    def json_request(
        self,
        method: str,
        path: str,
        *,
        payload: Any | None = None,
        raw_body: bytes | None = None,
        api_key: str | None = "sk-ant-fraude-test",
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], Any]:
        status, response_headers, data = self.request(
            method,
            path,
            payload=payload,
            raw_body=raw_body,
            api_key=api_key,
            headers=headers,
        )
        return status, response_headers, json.loads(data.decode("utf-8"))


def parse_sse(body: bytes) -> list[tuple[str, dict[str, Any]]]:
    text = body.decode("utf-8")
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event_name: str | None = None
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        if event_name is None or not data_lines:
            raise AssertionError(f"Malformed SSE block: {block!r}")
        events.append((event_name, json.loads("\n".join(data_lines))))
    return events
