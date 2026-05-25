"""Tests for email message classification and approval routing."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest

from kapso_whatsapp.email_bridge import (
    classify_email_message,
    direct_approve_reply,
    email_conversation_suffix,
    parse_approve,
    parse_edit,
)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("check my email", "inbox"),
        ("email digest", "inbox"),
        ("what needs a reply", "inbox"),
        ("draft 1", "draft"),
        ("reply to #2", "draft"),
        ("approve abc12345", "approve"),
        ("send abc12345", "approve"),
        ("hello there", None),
    ],
)
def test_classify_email_message(text: str, expected: str | None) -> None:
    assert classify_email_message(text) == expected


def test_parse_approve() -> None:
    assert parse_approve("approve abc12345") == "abc12345"
    assert parse_approve("SEND ABC12345") == "abc12345"
    assert parse_approve("approve abc12345 please") is None


def test_parse_edit() -> None:
    assert parse_edit("edit abc12345: new body text") == ("abc12345", "new body text")
    assert parse_edit("check email") is None


def test_email_conversation_suffix() -> None:
    assert email_conversation_suffix("inbox") == ":email-inbox"
    assert email_conversation_suffix("draft") == ":email-draft"
    assert email_conversation_suffix(None) == ""


@pytest.mark.asyncio
async def test_direct_approve_reply_success() -> None:
    payload = json.dumps({"status": "sent", "to": "alice@example.com"})
    with patch(
        "kapso_whatsapp.email_bridge._run_script",
        new=AsyncMock(return_value=(0, payload, "")),
    ):
        reply = await direct_approve_reply("abc12345")
    assert "Sent" in reply
    assert "alice@example.com" in reply
