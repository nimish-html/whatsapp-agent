#!/usr/bin/env python3
"""Create or update a pending email draft (does not send)."""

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
from draft_store import create_draft, load_draft, update_draft_body  # noqa: E402


def _google_api() -> Path:
    home = get_hermes_home()
    candidates = [
        home / "skills" / "productivity" / "google-workspace" / "scripts" / "google_api.py",
        Path("/opt/hermes/skills/productivity/google-workspace/scripts/google_api.py"),
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("google_api.py not found")


def _python() -> str:
    import os

    return os.environ.get("HERMES_VENV_PYTHON", sys.executable)


def _fetch_message(message_id: str) -> dict:
    api = _google_api()
    proc = subprocess.run(
        [_python(), str(api), "gmail", "get", message_id],
        capture_output=True,
        text=True,
        env={**dict(__import__("os").environ), "HERMES_HOME": str(get_hermes_home())},
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "gmail get failed")
    return json.loads(proc.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update a pending email draft")
    parser.add_argument("--message-id", help="Gmail message ID to reply to")
    parser.add_argument("--draft-id", help="Existing draft ID to update")
    parser.add_argument("--body", required=True, help="Draft body text")
    args = parser.parse_args()

    token = get_hermes_home() / "google_token.json"
    if not token.exists():
        print(json.dumps({"error": "NOT_AUTHENTICATED"}))
        sys.exit(1)

    try:
        if args.draft_id:
            draft = update_draft_body(args.draft_id, args.body)
        else:
            if not args.message_id:
                print(json.dumps({"error": "MISSING_MESSAGE_ID", "detail": "Provide --message-id"}))
                sys.exit(1)
            msg = _fetch_message(args.message_id)
            draft = create_draft(
                message_id=args.message_id,
                body=args.body,
                to=msg.get("from", ""),
                subject=msg.get("subject", ""),
                thread_id=msg.get("threadId", ""),
                from_addr=msg.get("to", ""),
            )
        print(json.dumps({"status": "draft_created", "draft": draft}, indent=2))
    except FileNotFoundError as exc:
        print(json.dumps({"error": "DRAFT_NOT_FOUND", "detail": str(exc)}))
        sys.exit(1)
    except ValueError as exc:
        print(json.dumps({"error": "INVALID_DRAFT", "detail": str(exc)}))
        sys.exit(1)
    except RuntimeError as exc:
        print(json.dumps({"error": "GMAIL_GET_FAILED", "detail": str(exc)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
