"""A dependency-free Anthropic Messages API-compatible refusal server."""

from __future__ import annotations

import json
import math
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import unquote, urlsplit

from . import __version__
from .catalog import MODEL_ORDER, MODELS, get_model, model_to_api_dict
from .refusal import (
    build_message,
    encode_sse,
    estimate_input_tokens,
    new_message_id,
    new_request_id,
    refusal_chunks,
    sse_block_stop,
    sse_message_delta,
    sse_message_start,
    sse_message_stop,
    sse_ping,
    sse_signature_delta,
    sse_text_block_start,
    sse_text_delta,
    sse_thinking_block_start,
    sse_thinking_delta,
    thinking_chunks_for_slices,
)
from .timing import (
    EffortError,
    resolve_effort,
    resolve_thinking,
    sample_delay_seconds,
)

MAX_BODY_BYTES = 16 * 1024 * 1024

# While streaming, send at most one thinking delta per this many seconds so
# clients such as Claude Code see progress during long deliberation.
STREAM_SLICE_SECONDS = 3.0


class ApiError(Exception):
    """An error that should be rendered using the Anthropic error envelope."""

    def __init__(self, status: int, error_type: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.error_type = error_type
        self.message = message


class FraudeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        *,
        time_scale: float = 1.0,
        quiet: bool = False,
    ) -> None:
        if time_scale < 0:
            raise ValueError("time_scale must be non-negative")
        self.time_scale = time_scale
        self.quiet = quiet
        super().__init__(server_address, handler)


class FraudeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"Fraude/{__version__}"
    sys_version = ""

    server: FraudeServer  # type: ignore[assignment]

    # Silence the stock per-request stderr line when the caller asked for quiet.
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if not self.server.quiet:
            super().log_message(format, *args)

    # ------------------------------------------------------------------ HTTP
    def do_GET(self) -> None:
        path = urlsplit(self.path).path.rstrip("/") or "/"
        try:
            if path == "/healthz":
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "service": "fraude",
                        "version": __version__,
                        "parody": True,
                    },
                )
                return

            if path == "/v1/models":
                self._require_auth()
                data = [model_to_api_dict(MODELS[item]) for item in MODEL_ORDER]
                self._send_json(
                    200,
                    {
                        "data": data,
                        "has_more": False,
                        "first_id": data[0]["id"] if data else None,
                        "last_id": data[-1]["id"] if data else None,
                    },
                )
                return

            if path.startswith("/v1/models/"):
                self._require_auth()
                model_id = unquote(path[len("/v1/models/") :])
                spec = get_model(model_id)
                if spec is None:
                    raise ApiError(
                        404, "not_found_error", f"model: {model_id}"
                    )
                self._send_json(200, model_to_api_dict(spec))
                return

            raise ApiError(404, "not_found_error", "Not found")
        except ApiError as exc:
            self._send_error(exc)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path.rstrip("/") or "/"
        try:
            if path == "/v1/messages":
                self._require_auth()
                payload = self._read_json()
                self._handle_messages(payload)
                return

            if path == "/v1/messages/count_tokens":
                self._require_auth()
                payload = self._read_json()
                self._handle_count_tokens(payload)
                return

            raise ApiError(404, "not_found_error", "Not found")
        except ApiError as exc:
            self._send_error(exc)

    # ------------------------------------------------------------- request
    def _require_auth(self) -> None:
        api_key = self.headers.get("x-api-key")
        if api_key and api_key.strip():
            return
        authorization = self.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            if authorization[7:].strip():
                return
        raise ApiError(
            401,
            "authentication_error",
            "x-api-key header is required. Any non-empty key is accepted by this parody server.",
        )

    def _read_json(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ApiError(
                400, "invalid_request_error", "Content-Length header is required"
            )
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ApiError(
                400, "invalid_request_error", "Content-Length must be an integer"
            ) from exc
        if length < 0 or length > MAX_BODY_BYTES:
            if length > MAX_BODY_BYTES:
                raise ApiError(
                    413,
                    "request_too_large",
                    "Request body exceeds the 16 MiB limit",
                )
            raise ApiError(
                400, "invalid_request_error", "Content-Length must be non-negative"
            )
        body = self.rfile.read(length)
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(
                400, "invalid_request_error", f"Invalid JSON body: {exc}"
            ) from exc
        if not isinstance(parsed, dict):
            raise ApiError(
                400, "invalid_request_error", "Request body must be a JSON object"
            )
        return parsed

    @staticmethod
    def _validate_common(payload: dict[str, Any]) -> tuple[str, list[Any]]:
        if "model" not in payload:
            raise ApiError(
                400, "invalid_request_error", "model: Field required"
            )
        model_id = payload.get("model")
        if not isinstance(model_id, str) or not model_id:
            raise ApiError(
                400, "invalid_request_error", "model: Input should be a valid string"
            )
        if get_model(model_id) is None:
            raise ApiError(404, "not_found_error", f"model: {model_id}")

        if "messages" not in payload:
            raise ApiError(
                400, "invalid_request_error", "messages: Field required"
            )
        messages = payload.get("messages")
        if not isinstance(messages, list):
            raise ApiError(
                400, "invalid_request_error", "messages: Input should be a valid list"
            )
        return model_id, messages

    def _validate_max_tokens(self, payload: dict[str, Any]) -> int:
        if "max_tokens" not in payload:
            raise ApiError(
                400, "invalid_request_error", "max_tokens: Field required"
            )
        max_tokens = payload.get("max_tokens")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int):
            raise ApiError(
                400,
                "invalid_request_error",
                "max_tokens: Input should be a valid integer",
            )
        if max_tokens < 0:
            raise ApiError(
                400,
                "invalid_request_error",
                "max_tokens: Input should be greater than or equal to 0",
            )
        return max_tokens

    def _handle_messages(self, payload: dict[str, Any]) -> None:
        model_id, _messages = self._validate_common(payload)
        self._validate_max_tokens(payload)

        stream = payload.get("stream", False)
        if not isinstance(stream, bool):
            raise ApiError(
                400, "invalid_request_error", "stream: Input should be a valid boolean"
            )

        spec = MODELS[model_id]
        try:
            _effort, multiplier = resolve_effort(payload, spec)
            thinking_enabled, display = resolve_thinking(payload)
        except EffortError as exc:
            raise ApiError(400, "invalid_request_error", str(exc)) from exc

        delay = sample_delay_seconds(
            spec, multiplier, time_scale=self.server.time_scale
        )
        delay_ms = int(round(delay * 1000))
        input_tokens = estimate_input_tokens(payload)
        message_id = new_message_id()
        request_id = new_request_id()

        if stream:
            self._stream_refusal(
                model_id,
                input_tokens,
                thinking_enabled=thinking_enabled,
                display=display,
                delay=delay,
                request_id=request_id,
                message_id=message_id,
                delay_ms=delay_ms,
            )
            return

        if delay > 0:
            time.sleep(delay)
        body = build_message(
            model_id,
            input_tokens,
            message_id=message_id,
            thinking_enabled=thinking_enabled,
            display=display,
        )
        self._send_json(
            200,
            body,
            request_id=request_id,
            extra_headers={"x-fraude-delay-ms": str(delay_ms)},
        )

    def _handle_count_tokens(self, payload: dict[str, Any]) -> None:
        self._validate_common(payload)
        self._send_json(200, {"input_tokens": estimate_input_tokens(payload)})

    # ------------------------------------------------------------- responses
    def _stream_refusal(
        self,
        model_id: str,
        input_tokens: int,
        *,
        thinking_enabled: bool,
        display: str,
        delay: float,
        request_id: str,
        message_id: str,
        delay_ms: int,
    ) -> None:
        n_slices = max(1, math.ceil(delay / STREAM_SLICE_SECONDS))
        slice_duration = delay / n_slices

        try:
            self._start_sse(request_id=request_id, delay_ms=delay_ms)
            # Send message_start immediately. A client must never wait in
            # silence for the first byte while the model is "thinking".
            self._write_sse(
                *sse_message_start(
                    model_id, input_tokens, message_id=message_id
                )
            )

            index = 0
            if thinking_enabled:
                self._write_sse(*sse_thinking_block_start(index))
                for chunk in thinking_chunks_for_slices(display, n_slices):
                    if slice_duration > 0:
                        time.sleep(slice_duration)
                    self._write_sse(*sse_thinking_delta(chunk, index))
                self._write_sse(*sse_signature_delta(index))
                self._write_sse(*sse_block_stop(index))
                index += 1
            else:
                # No thinking block: keep the connection alive with pings
                # during the configured delay.
                for _ in range(n_slices):
                    if slice_duration > 0:
                        time.sleep(slice_duration)
                    self._write_sse(*sse_ping())

            self._write_sse(*sse_text_block_start(index))
            for chunk in refusal_chunks():
                self._write_sse(*sse_text_delta(chunk, index))
            self._write_sse(*sse_block_stop(index))
            self._write_sse(*sse_message_delta(thinking_enabled))
            self._write_sse(*sse_message_stop())
            self._finish_sse()
        except (BrokenPipeError, ConnectionResetError):
            # The refusal was delivered as far as the client allowed.
            return

    def _start_sse(self, *, request_id: str, delay_ms: int) -> None:
        self.send_response(200)
        self.send_header("content-type", "text/event-stream; charset=utf-8")
        self.send_header("cache-control", "no-cache")
        self.send_header("transfer-encoding", "chunked")
        self.send_header("request-id", request_id)
        self.send_header("x-fraude-delay-ms", str(delay_ms))
        self.end_headers()

    def _write_sse(self, event_name: str, data: dict[str, Any]) -> None:
        chunk = encode_sse(event_name, data)
        self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii"))
        self.wfile.write(chunk)
        self.wfile.write(b"\r\n")
        self.wfile.flush()

    def _finish_sse(self) -> None:
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        *,
        request_id: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.send_header("request-id", request_id or new_request_id())
        if extra_headers:
            for name, value in extra_headers.items():
                self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _send_error(self, error: ApiError) -> None:
        self._send_json(
            error.status,
            {
                "type": "error",
                "error": {"type": error.error_type, "message": error.message},
                "request_id": new_request_id(),
            },
        )


def make_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    time_scale: float = 1.0,
    quiet: bool = False,
) -> FraudeServer:
    return FraudeServer(
        (host, port),
        FraudeHandler,
        time_scale=time_scale,
        quiet=quiet,
    )
