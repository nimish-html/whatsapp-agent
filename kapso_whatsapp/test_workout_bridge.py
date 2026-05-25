"""Tests for workout message classification and Kapso bridge routing."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest

from kapso_whatsapp.workout_bridge import (
    classify_workout_message,
    direct_sheet_reply,
    workout_conversation_suffix,
)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("What's my workout today?", "plan"),
        ("what am i training today", "plan"),
        ("Log bench 80x8x8 RIR 2", "log"),
        ("logged lat pulldown 60x10", "log"),
        ("what did I bench last week", "history"),
        ("hello there", None),
    ],
)
def test_classify_workout_message(text: str, expected: str | None) -> None:
    assert classify_workout_message(text) == expected


def test_workout_conversation_suffix_isolates_log() -> None:
    assert workout_conversation_suffix("log") == ":workout-log"
    assert workout_conversation_suffix("plan") == ":workout-plan"
    assert workout_conversation_suffix(None) == ""


@pytest.mark.asyncio
async def test_direct_sheet_reply_plan() -> None:
    payload = {
        "suggested_day": "Day 1",
        "focus": "Push",
        "exercises": "Bench Press, Incline Press",
    }
    with patch(
        "kapso_whatsapp.workout_bridge._run_script",
        new=AsyncMock(return_value=(0, json.dumps(payload), "")),
    ):
        reply = await direct_sheet_reply("plan")
    assert reply is not None
    assert "Day 1" in reply
    assert "Push" in reply
    assert "Bench Press" in reply
    assert "Google Sheet" in reply
