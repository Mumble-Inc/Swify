"""CLI entry for `swify-orchestrator ui`."""

from __future__ import annotations

import argparse


def run_ui(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Swify orchestrator local web UI")
    parser.add_argument(
        "--port",
        type=int,
        default=4173,
        help="Port for the UI server (default: 4173)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1)",
    )
    args = parser.parse_args(argv)

    allowed_hosts = {"127.0.0.1", "localhost", "::1"}
    if args.host not in allowed_hosts:
        parser.error("Only localhost binding is allowed (127.0.0.1, localhost, or ::1).")

    import uvicorn

    uvicorn.run(
        "ui.server:app",
        host=args.host,
        port=args.port,
        log_level="info",
    )
    return 0
