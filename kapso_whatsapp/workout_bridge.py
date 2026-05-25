"""Workout message routing: direct Google Sheet reads + Hermes for natural-language logging."""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

_PLAN_RE = re.compile(
    r"(?i)(what('s| is|s)?\s+(my\s+)?workout|workout\s+today|what\s+am\s+i\s+(doing|training|lifting)|"
    r"what\s+should\s+i\s+train|what('s| is)\s+(on\s+)?(the\s+)?(split|program)|"
    r"today('s)?\s+(workout|split|training)|which\s+day\s+(is\s+it|today))"
)
_LOG_RE = re.compile(
    r"(?i)(^|\b)(log|logged|record|track)\b|"
    r"\d+\s*(kg\s*)?[x×X]\s*\d+|"
    r"\b\d+\s*@\s*\d+\b|"
    r"\brir\b|\bsets?\b.*\breps?\b"
)
_HISTORY_RE = re.compile(
    r"(?i)(history|last\s+(week|session|workout)|what\s+did\s+i|recent\s+(logs?|workouts?))"
)


def _hermes_home() -> str:
    return os.environ.get("HERMES_HOME", "/opt/data")


def _python() -> str:
    return os.environ.get("HERMES_VENV_PYTHON", "/opt/hermes/.venv/bin/python")


def _workout_script() -> str:
    return os.path.join(_hermes_home(), "skills/productivity/workout-log/scripts/log_workout.py")


def classify_workout_message(text: str) -> str | None:
    """Return 'plan', 'log', 'history', or None."""
    stripped = (text or "").strip()
    if not stripped:
        return None

    is_plan = bool(_PLAN_RE.search(stripped))
    is_log = bool(_LOG_RE.search(stripped))
    is_history = bool(_HISTORY_RE.search(stripped))

    if is_history and not is_log:
        return "history"
    if is_plan and not is_log:
        return "plan"
    if is_log:
        return "log"
    if is_plan:
        return "plan"
    return None


def workout_conversation_suffix(kind: str | None) -> str:
    """Isolate workout-log Hermes threads from general WhatsApp chat memory."""
    if kind == "log":
        return ":workout-log"
    if kind == "history":
        return ":workout-history"
    if kind == "plan":
        return ":workout-plan"
    return ""


async def _run_script(*args: str) -> tuple[int, str, str]:
    env = os.environ.copy()
    env["HERMES_HOME"] = _hermes_home()
    proc = await asyncio.create_subprocess_exec(
        _python(),
        _workout_script(),
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout.decode("utf-8", errors="replace"), stderr.decode("utf-8", errors="replace")


def _format_plan(data: dict[str, Any]) -> str:
    day = data.get("suggested_day") or "?"
    focus = data.get("focus") or ""
    exercises = data.get("exercises") or ""
    lines = [f"Today: {day}" + (f" — {focus}" if focus else "")]
    if exercises:
        for item in [x.strip() for x in exercises.split(",") if x.strip()]:
            lines.append(f"• {item}")
    else:
        lines.append("Rest / no exercises listed.")
    lines.append("")
    lines.append("(from your Google Sheet)")
    return "\n".join(lines)


def _format_history(data: dict[str, Any]) -> str:
    entries = data.get("entries") or []
    if not entries:
        return "No workouts logged in the sheet yet."

    lines = ["Recent (Google Sheet):"]
    for row in entries[-8:]:
        ex = row.get("exercise") or "?"
        sets = "/".join(
            s for s in (row.get("set_1"), row.get("set_2"), row.get("set_3"), row.get("set_4")) if s
        )
        day = row.get("day") or ""
        date = row.get("date") or ""
        head = " — ".join(x for x in (date, day) if x)
        lines.append(f"• {ex}" + (f" {sets}" if sets else "") + (f" ({head})" if head else ""))
    return "\n".join(lines)


async def direct_sheet_reply(kind: str) -> str | None:
    if kind == "plan":
        code, out, err = await _run_script("today")
        if code != 0:
            return f"Couldn't read workout sheet: {err.strip() or out.strip() or 'unknown error'}"
        try:
            return _format_plan(json.loads(out))
        except json.JSONDecodeError:
            return f"Couldn't parse sheet response: {out[:500]}"

    if kind == "history":
        code, out, err = await _run_script("history", "--limit", "10")
        if code != 0:
            return f"Couldn't read workout history: {err.strip() or out.strip() or 'unknown error'}"
        try:
            return _format_history(json.loads(out))
        except json.JSONDecodeError:
            return f"Couldn't parse history: {out[:500]}"

    return None


def augment_for_hermes(user_text: str, kind: str) -> tuple[str, str | None]:
    """Return (hermes_input, direct_reply). direct_reply skips Hermes when set."""
    if kind in ("plan", "history"):
        # server.py resolves direct_reply asynchronously
        return user_text, None
    if kind == "log":
        return (
            user_text
            + "\n\n[System: log this to the Google Sheet workout tracker. "
            "Load workout-log skill, run log_workout.py — do NOT rely on chat memory.]",
            None,
        )
    return user_text, None


def workout_instructions(kind: str | None) -> str | None:
    if kind == "log":
        return (
            "WORKOUT LOG (mandatory):\n"
            "1. skill_view('workout-log') — read the full skill.\n"
            "2. Parse sets/reps from the user message.\n"
            "3. Write /tmp/workout_log.json and run:\n"
            "   /opt/hermes/.venv/bin/python /opt/data/skills/productivity/workout-log/scripts/log_workout.py log /tmp/workout_log.json\n"
            "4. Confirm what was appended.\n"
            "NEVER answer from chat memory for workout data. The Google Sheet is the source of truth."
        )
    if kind == "plan":
        return (
            "WORKOUT PLAN: The Kapso bridge already read the Google Sheet for this message. "
            "If you still need data, run log_workout.py today. Do NOT use chat memory."
        )
    return None
