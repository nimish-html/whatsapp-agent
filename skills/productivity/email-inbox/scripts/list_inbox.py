#!/usr/bin/env python3
"""Fetch recent Gmail inbox messages as JSON."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _hermes_home import get_hermes_home  # noqa: E402

DEFAULT_QUERY = "newer_than:1d in:inbox -category:promotions -category:social"


def _google_api() -> Path:
    home = get_hermes_home()
    candidates = [
        home / "skills" / "productivity" / "google-workspace" / "scripts" / "google_api.py",
        Path("/opt/hermes/skills/productivity/google-workspace/scripts/google_api.py"),
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "google_api.py not found. Install google-workspace skill and OAuth tokens."
    )


def _python() -> str:
    import os

    return os.environ.get("HERMES_VENV_PYTHON", sys.executable)


def fetch_inbox(*, days: int = 1, max_results: int = 50, query: str | None = None) -> dict:
    token = get_hermes_home() / "google_token.json"
    if not token.exists():
        print(json.dumps({"error": "NOT_AUTHENTICATED", "detail": f"Missing {token}"}))
        sys.exit(1)

    q = query or DEFAULT_QUERY.replace("1d", f"{days}d")
    api = _google_api()
    proc = subprocess.run(
        [_python(), str(api), "gmail", "search", q, "--max", str(max_results)],
        capture_output=True,
        text=True,
        env={**dict(__import__("os").environ), "HERMES_HOME": str(get_hermes_home())},
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or "gmail search failed"
        print(json.dumps({"error": "GMAIL_SEARCH_FAILED", "detail": err}))
        sys.exit(proc.returncode or 1)

    raw = proc.stdout.strip()
    if not raw or raw == "No messages found.":
        messages = []
    else:
        messages = json.loads(raw)

    return {"query": q, "count": len(messages), "messages": messages}


def main() -> None:
    parser = argparse.ArgumentParser(description="List recent Gmail inbox messages")
    parser.add_argument("--days", type=int, default=1, help="Lookback window (default: 1)")
    parser.add_argument("--max", type=int, default=50, help="Max messages (default: 50)")
    parser.add_argument("--query", help="Override Gmail search query")
    args = parser.parse_args()
    print(json.dumps(fetch_inbox(days=args.days, max_results=args.max, query=args.query), indent=2))


if __name__ == "__main__":
    main()
