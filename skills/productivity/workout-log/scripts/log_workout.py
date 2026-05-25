#!/usr/bin/env python3
"""Append workout entries to the Google Sheet Daily Log."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)


def _gw_scripts_dir() -> Path:
    """Locate google-workspace scripts on local Mac or Fly (/opt/data)."""
    try:
        from _hermes_home import get_hermes_home

        home = get_hermes_home()
    except ImportError:
        import os

        raw = os.environ.get("HERMES_HOME", "").strip()
        home = Path(raw) if raw else Path.home() / ".hermes"

    candidates = [
        home / "skills" / "productivity" / "google-workspace" / "scripts",
        Path("/opt/hermes/skills/productivity/google-workspace/scripts"),
    ]
    for path in candidates:
        if (path / "_hermes_home.py").exists():
            return path
    return candidates[0]


_GW_SCRIPTS = _gw_scripts_dir()
if str(_GW_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_GW_SCRIPTS))

from _hermes_home import get_hermes_home  # noqa: E402

TAB_DAILY = "Daily Log"
TAB_SPLIT = "Workout Split"
TOKEN_PATH = get_hermes_home() / "google_token.json"
SET_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+)\s*$")


def _sheet_id() -> str:
    import os

    sid = os.environ.get("WORKOUT_SHEET_ID", "").strip()
    if not sid:
        print(
            "ERROR: WORKOUT_SHEET_ID environment variable is not set. "
            "Create a Google Sheet, copy its ID from the URL, and set WORKOUT_SHEET_ID "
            "(locally in ~/.hermes/.env or on Fly via fly secrets set).",
            file=sys.stderr,
        )
        sys.exit(1)
    return sid


def _ensure_authenticated() -> None:
    if not TOKEN_PATH.exists():
        print(f"ERROR: Not authenticated. Missing {TOKEN_PATH}", file=sys.stderr)
        sys.exit(1)


def _get_credentials():
    _ensure_authenticated()
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(str(TOKEN_PATH))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_PATH.write_text(creds.to_json())
    if not creds.valid:
        print("ERROR: Google token invalid. Re-run google-workspace setup.", file=sys.stderr)
        sys.exit(1)
    return creds


def _sheets():
    from googleapiclient.discovery import build

    return build("sheets", "v4", credentials=_get_credentials())


def _quote_tab(tab: str) -> str:
    escaped = tab.replace("'", "''")
    return f"'{escaped}'"


def sheets_get(range_a1: str) -> list[list[str]]:
    result = (
        _sheets()
        .spreadsheets()
        .values()
        .get(spreadsheetId=_sheet_id(), range=range_a1)
        .execute()
    )
    return result.get("values", [])


def sheets_append(range_a1: str, rows: list[list[str]]) -> None:
    (
        _sheets()
        .spreadsheets()
        .values()
        .append(
            spreadsheetId=_sheet_id(),
            range=range_a1,
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": rows},
        )
        .execute()
    )


def normalize_set(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    text = text.replace("kg", "").replace("KG", "").strip()
    text = re.sub(r"\s+", "", text)
    text = text.replace("×", "x").replace("X", "x")
    match = SET_PATTERN.match(text)
    if not match:
        return value.strip()
    weight, reps = match.groups()
    weight = weight.rstrip("0").rstrip(".") if "." in weight else weight
    return f"{weight}x{reps}"


def normalize_sets(raw_sets: list[str]) -> list[str]:
    sets = [normalize_set(s) for s in raw_sets if (s or "").strip()]
    while len(sets) < 4:
        sets.append("")
    return sets[:4]


def parse_sets_from_text(text: str) -> list[str]:
    chunks = re.split(r"[,;/|]+", text)
    return normalize_sets(chunks)


def infer_day_from_log(rows: list[list[str]]) -> str | None:
    for row in reversed(rows[1:]):
        if len(row) >= 2 and row[1].strip():
            return row[1].strip()
    return None


def load_split() -> list[dict[str, str]]:
    rows = sheets_get(f"{_quote_tab(TAB_SPLIT)}!A1:C20")
    split: list[dict[str, str]] = []
    for row in rows[1:]:
        if not row or not row[0].strip():
            continue
        split.append(
            {
                "day": row[0].strip(),
                "focus": row[1].strip() if len(row) > 1 else "",
                "exercises": row[2].strip() if len(row) > 2 else "",
            }
        )
    return split


def resolve_day(day: str | None, split: list[dict[str, str]], log_rows: list[list[str]]) -> str:
    if day and day.strip():
        return day.strip()
    last = infer_day_from_log(log_rows)
    if last:
        return last
    return split[0]["day"] if split else "Day 1"


def build_row(entry: dict, default_day: str) -> list[str]:
    day = (entry.get("day") or default_day or "").strip()
    exercise = (entry.get("exercise") or "").strip()
    notes = (entry.get("notes") or "").strip()
    log_date = (entry.get("date") or date.today().isoformat()).strip()

    raw_sets = entry.get("sets")
    if isinstance(raw_sets, list):
        sets = normalize_sets([str(s) for s in raw_sets])
    elif isinstance(raw_sets, str) and raw_sets.strip():
        sets = parse_sets_from_text(raw_sets)
    else:
        sets = ["", "", "", ""]

    return [log_date, day, exercise, sets[0], sets[1], sets[2], sets[3], notes]


def cmd_today() -> int:
    split = load_split()
    log_rows = sheets_get(f"{_quote_tab(TAB_DAILY)}!A1:H200")
    last_day = infer_day_from_log(log_rows)
    suggested = resolve_day(None, split, log_rows)

    for entry in split:
        if entry["day"] == suggested:
            print(
                json.dumps(
                    {
                        "suggested_day": suggested,
                        "last_logged_day": last_day,
                        "focus": entry["focus"],
                        "exercises": entry["exercises"],
                    },
                    indent=2,
                )
            )
            return 0

    print(json.dumps({"suggested_day": suggested, "last_logged_day": last_day, "split": split}, indent=2))
    return 0


def cmd_history(limit: int) -> int:
    rows = sheets_get(f"{_quote_tab(TAB_DAILY)}!A1:H200")
    data = []
    for row in rows[1:]:
        if not any(cell.strip() for cell in row):
            continue
        padded = row + [""] * (8 - len(row))
        data.append(
            {
                "date": padded[0],
                "day": padded[1],
                "exercise": padded[2],
                "set_1": padded[3],
                "set_2": padded[4],
                "set_3": padded[5],
                "set_4": padded[6],
                "notes": padded[7],
            }
        )
    print(json.dumps({"entries": data[-limit:]}, indent=2))
    return 0


def cmd_log(payload_path: str, dry_run: bool) -> int:
    payload = json.loads(Path(payload_path).read_text())
    entries = payload.get("entries") or []
    if not entries:
        print("ERROR: No entries in payload.", file=sys.stderr)
        return 1

    split = load_split()
    log_rows = sheets_get(f"{_quote_tab(TAB_DAILY)}!A1:H200")
    default_day = resolve_day(payload.get("day"), split, log_rows)

    rows = [build_row(entry, default_day) for entry in entries]
    missing = [r[2] for r in rows if not r[2]]
    if missing:
        print("ERROR: Each entry needs an exercise name.", file=sys.stderr)
        return 1

    result = {"day": default_day, "rows": rows, "dry_run": dry_run}
    if dry_run:
        print(json.dumps(result, indent=2))
        return 0

    sheets_append(f"{_quote_tab(TAB_DAILY)}!A:H", rows)
    result["status"] = "appended"
    result["count"] = len(rows)
    print(json.dumps(result, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Log workouts to Google Sheets")
    sub = parser.add_subparsers(dest="command", required=True)

    p_today = sub.add_parser("today", help="Show suggested workout day and exercises")
    p_today.set_defaults(func=lambda _a: cmd_today())

    p_hist = sub.add_parser("history", help="Show recent Daily Log entries")
    p_hist.add_argument("--limit", type=int, default=10)
    p_hist.set_defaults(func=lambda a: cmd_history(a.limit))

    p_log = sub.add_parser("log", help="Append entries from JSON file")
    p_log.add_argument("payload", help="Path to JSON payload")
    p_log.add_argument("--dry-run", action="store_true")
    p_log.set_defaults(func=lambda a: cmd_log(a.payload, a.dry_run))

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
