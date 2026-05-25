"""Pending email draft storage under ${HERMES_HOME}/email_drafts/."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _hermes_home import get_hermes_home


def drafts_dir() -> Path:
    path = get_hermes_home() / "email_drafts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def draft_path(draft_id: str) -> Path:
    safe = draft_id.strip().lower()
    if not safe or not all(c in "0123456789abcdef" for c in safe):
        raise ValueError(f"Invalid draft id: {draft_id!r}")
    return drafts_dir() / f"{safe}.json"


def new_draft_id() -> str:
    return uuid.uuid4().hex[:8]


def load_draft(draft_id: str) -> dict[str, Any]:
    path = draft_path(draft_id)
    if not path.exists():
        raise FileNotFoundError(f"Draft not found: {draft_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_draft(draft: dict[str, Any]) -> dict[str, Any]:
    draft_id = str(draft["id"])
    path = draft_path(draft_id)
    path.write_text(json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8")
    return draft


def create_draft(
    *,
    message_id: str,
    body: str,
    to: str = "",
    subject: str = "",
    thread_id: str = "",
    from_addr: str = "",
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    draft = {
        "id": new_draft_id(),
        "message_id": message_id,
        "thread_id": thread_id,
        "to": to,
        "from": from_addr,
        "subject": subject,
        "body": body.strip(),
        "status": "pending",
        "created_at": now,
        "updated_at": now,
        "approved_at": None,
        "sent_at": None,
    }
    return save_draft(draft)


def update_draft_body(draft_id: str, body: str) -> dict[str, Any]:
    draft = load_draft(draft_id)
    if draft.get("status") != "pending":
        raise ValueError(f"Draft {draft_id} is not pending (status={draft.get('status')})")
    draft["body"] = body.strip()
    draft["updated_at"] = datetime.now(timezone.utc).isoformat()
    return save_draft(draft)
