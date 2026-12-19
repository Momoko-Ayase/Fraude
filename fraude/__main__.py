"""Command-line entry point for the Fraude 6 parody server."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .server import make_server


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fraude",
        description=(
            "Fraude 6: a satirical Anthropic Messages API-compatible server "
            "that refuses every valid request. No model weights, no training, "
            "no helpfulness."
        ),
        epilog=(
            "Nominal time-to-refusal is intentionally long (up to 6 minutes for "
            "Nopus 6 at max effort; actual delays are sampled within ±20%, up to "
            "7.2 minutes). Pass --time-scale 0.05 for a quick demo."
        ),
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("FRAUDE_HOST", "127.0.0.1"),
        help="interface to bind (env: FRAUDE_HOST, default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=_env_int("FRAUDE_PORT", 8000),
        help="TCP port to bind (env: FRAUDE_PORT, default: 8000)",
    )
    parser.add_argument(
        "--time-scale",
        type=float,
        default=_env_float("FRAUDE_TIME_SCALE", 1.0),
        help=(
            "multiply all refusal delays by this factor; 0 disables sleeping "
            "(env: FRAUDE_TIME_SCALE, default: 1.0)"
        ),
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="disable per-request access logs",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"Fraude {__version__} (parody)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.time_scale < 0:
        parser.error("--time-scale must be non-negative")

    try:
        server = make_server(
            args.host,
            args.port,
            time_scale=args.time_scale,
            quiet=args.quiet,
        )
    except OSError as exc:
        print(f"fraude: could not bind {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1

    host, port = server.server_address[:2]
    print(f"Fraude {__version__} (parody) listening on http://{host}:{port}")
    print("Every valid request will be refused. No model weights are loaded.")
    print(f"Time scale: {args.time_scale:g} (1.0 = full deliberation)")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nFraude is shutting down. The refusal stands.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
