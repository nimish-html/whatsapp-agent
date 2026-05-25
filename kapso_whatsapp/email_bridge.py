"""Email message routing: inbox triage via Hermes + approval-gated send."""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

_APPROVE_RE = re.compile(
    r"(?i)^(?:approve|send)\s+([a-f0-9]{8})\s*$"
)
_EDIT_RE = re.compile(
    r"(?i)^edit\s+([a-f0-9]{8})\s*:\s*(.+)$"
)
_INBOX_RE = re.compile(
    r"(?i)(check\s+(my\s+)?email|email\s+(check|digest|summary|inbox)|"
    r"inbox\s+(check|summary|digest)|what('s| is)\s+in\s+my\s+(inbox|email)|"
    r"any\s+email|mail\s+digest|emails?\s+(today|from\s+today|last\s+day)|"
    r"what\s+needs\s+(a\s+)?repl(y|ies)|emails?\s+to\s+reply)"
)
_DRAFT_RE = re.compile(
    r"(?i)(^draft\s+#?\d+|^reply\s+(to\s+)?#?\d+|draft\s+a\s+reply|"
    r"write\s+a\s+reply|compose\s+(a\s+)?reply|reply\s+to\s+\w+)"
)


def _hermes_home() -> str:
    return os.environ.get("HERMES_HOME", "/opt/data")


def _python() -> str:
    return os.environ.get("HERMES_VENV_PYTHON", "/opt/hermes/.venv/bin/python")


def _scripts_dir() -> str:
    return os.path.join(_hermes_home(), "skills/productivity/email-inbox/scripts")


def _script(name: str) -> str:
    return os.path.join(_scripts_dir(), name)


def parse_approve(text: str) -> str | None:
    m = _APPROVE_RE.match((text or "").strip())
    return m.group(1).lower() if m else None


def parse_edit(text: str) -> tuple[str, str] | None:
    m = _EDIT_RE.match((text or "").strip())
    if not m:
        return None
    return m.group(1).lower(), m.group(2).strip()


def classify_email_message(text: str) -> str | None:
    """Return 'approve', 'edit', 'inbox', 'draft', or None."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    if parse_approve(stripped):
        return "approve"
    if parse_edit(stripped):
        return "edit"
    if _DRAFT_RE.search(stripped):
        return "draft"
    if _INBOX_RE.search(stripped):
        return "inbox"
    return None


def email_conversation_suffix(kind: str | None) -> str:
    if kind == "inbox":
        return ":email-inbox"
    if kind == "draft":
        return ":email-draft"
    if kind == "edit":
        return ":email-draft"
    return ""


async def _run_script(script: str, *args: str) -> tuple[int, str, str]:
    env = os.environ.copy()
    env["HERMES_HOME"] = _hermes_home()
    proc = await asyncio.create_subprocess_exec(
        _python(),
        script,
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout.decode("utf-8", errors="replace"), stderr.decode("utf-8", errors="replace")


async def direct_approve_reply(draft_id: str) -> str:
    code, out, err = await _run_script(_script("send_draft.py"), draft_id, "--approved")
    if code != 0:
        try:
            detail = json.loads(out).get("detail", err.strip() or out.strip())
        except json.JSONDecodeError:
            detail = err.strip() or out.strip() or "send failed"
        return f"Couldn't send draft {draft_id}: {detail}"
    try:
        data = json.loads(out)
        to = data.get("to") or "recipient"
        return f"Sent to {to}. Draft {draft_id} delivered."
    except json.JSONDecodeError:
        return f"Sent draft {draft_id}."


async def direct_edit_reply(draft_id: str, body: str) -> str:
    code, out, err = await _run_script(
        _script("create_draft.py"),
        "--draft-id",
        draft_id,
        "--body",
        body,
    )
    if code != 0:
        try:
            detail = json.loads(out).get("detail", err.strip() or out.strip())
        except json.JSONDecodeError:
            detail = err.strip() or out.strip() or "edit failed"
        return f"Couldn't update draft {draft_id}: {detail}"
    try:
        data = json.loads(out)
        draft = data.get("draft") or {}
        preview = (draft.get("body") or body)[:400]
        return (
            f"Updated draft {draft_id}:\n---\n{preview}\n---\n"
            f'Reply "approve {draft_id}" to send.'
        )
    except json.JSONDecodeError:
        return f"Updated draft {draft_id}. Reply approve {draft_id} to send."


async def fetch_inbox_json(*, days: int = 1) -> dict[str, Any] | None:
    code, out, err = await _run_script(_script("list_inbox.py"), "--days", str(days))
    if code != 0:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"error": err.strip() or out.strip()[:500]}


def augment_for_hermes(user_text: str, kind: str, inbox_data: dict[str, Any] | None) -> str:
    if kind == "inbox" and inbox_data:
        payload = json.dumps(inbox_data, ensure_ascii=False)
        if len(payload) > 12000:
            payload = payload[:12000] + "…"
        return (
            f"{user_text}\n\n"
            f"[System: inbox data from list_inbox.py — triage and list emails needing replies. "
            f"Number them. Do NOT send email.]\n\n{payload}"
        )
    if kind == "draft":
        return (
            f"{user_text}\n\n"
            "[System: draft a reply using email-inbox skill. "
            "Run create_draft.py — do NOT send. Show draft ID and ask user to approve.]"
        )
    if kind == "edit":
        return user_text
    return user_text


def email_instructions(kind: str | None) -> str | None:
    ei = f"{_hermes_home()}/skills/productivity/email-inbox/scripts"
    py = _python()
    if kind == "inbox":
        return (
            "EMAIL INBOX (mandatory):\n"
            "1. skill_view('email-inbox') — read the full skill.\n"
            "2. Inbox JSON is attached; triage for replies needed.\n"
            "3. List up to 5 actionable emails numbered 1-N with sender + subject + one-line why.\n"
            "4. End with: say 'draft N' to reply.\n"
            "NEVER run gmail send/reply. NEVER send_draft.py — user approves via WhatsApp."
        )
    if kind == "draft":
        return (
            "EMAIL DRAFT (mandatory):\n"
            "1. skill_view('email-inbox') + skill_view('google-workspace').\n"
            "2. gmail get MESSAGE_ID if you need full body.\n"
            f"3. {py} {ei}/create_draft.py --message-id ID --body \"...\"\n"
            "4. Show draft with ID. Ask user to 'approve ID' or 'edit ID: new text'.\n"
            "NEVER run gmail send/reply or send_draft.py yourself."
        )
    return None
