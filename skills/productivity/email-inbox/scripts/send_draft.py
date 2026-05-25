#!/usr/bin/env python3
"""Send an approved pending email draft via Gmail."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _hermes_home import get_hermes_home  # noqa: E402
from draft_store import load_draft, save_draft  # noqa: E402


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


def send_draft(draft_id: str, *, approved: bool = False) -> dict:
    if not approved:
        raise ValueError("Refusing to send without --approved flag")

    token = get_hermes_home() / "google_token.json"
    if not token.exists():
        raise RuntimeError(f"Missing OAuth token at {token}")

    draft = load_draft(draft_id)
    if draft.get("status") != "pending":
        raise ValueError(f"Draft {draft_id} is not pending (status={draft.get('status')})")

    api = _google_api()
    proc = subprocess.run(
        [
            _python(),
            str(api),
            "gmail",
            "reply",
            draft["message_id"],
            "--body",
            draft["body"],
        ],
        capture_output=True,
        text=True,
        env={**dict(__import__("os").environ), "HERMES_HOME": str(get_hermes_home())},
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "gmail reply failed")

    result = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {"raw": proc.stdout.strip()}
    now = datetime.now(timezone.utc).isoformat()
    draft["status"] = "sent"
    draft["approved_at"] = now
    draft["sent_at"] = now
    draft["send_result"] = result
    save_draft(draft)
    return {"status": "sent", "draft_id": draft_id, "to": draft.get("to"), "result": result}


def main() -> None:
    parser = argparse.ArgumentParser(description="Send an approved email draft")
    parser.add_argument("draft_id", help="8-char draft ID")
    parser.add_argument("--approved", action="store_true", help="Required to actually send")
    args = parser.parse_args()

    try:
        out = send_draft(args.draft_id, approved=args.approved)
        print(json.dumps(out, indent=2))
    except ValueError as exc:
        print(json.dumps({"error": "SEND_REFUSED", "detail": str(exc)}))
        sys.exit(1)
    except FileNotFoundError as exc:
        print(json.dumps({"error": "DRAFT_NOT_FOUND", "detail": str(exc)}))
        sys.exit(1)
    except RuntimeError as exc:
        print(json.dumps({"error": "GMAIL_SEND_FAILED", "detail": str(exc)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
