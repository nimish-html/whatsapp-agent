---
name: workout-log
description: >
  Log gym workouts to a Google Sheet tracker (Daily Log, Workout Split, Monthly Progress).
  Always use when the user: logs a workout or exercise ("bench 80x8", "logged lat pulldown"),
  asks what to train today, asks for recent workout history, mentions RIR/sets/reps, or says
  "workout tracker", "training log", "gym log", "what's my split today". Required for WhatsApp
  Kapso messages about training.
version: 1.1.0
author: hermes-kapso-fly
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [fitness, workout, gym, google-sheets, tracking, whatsapp, kapso]
    related_skills: [google-workspace]
---

# Workout Log — Google Sheets

Log sets/reps to your Google Sheet workout tracker via Google Sheets. **Never edit `.xlsx` files** — the sheet is the source of truth.

## WhatsApp / Kapso (Fly.io)

Inbound WhatsApp messages hit Kapso → `kapso_whatsapp` → Hermes `POST /v1/responses` with `store: true`. You have **terminal** + **skills** tools on the API server — use them to run the script below.

**Always set these on Fly** (`HERMES_HOME=/opt/data`):

```bash
export HERMES_HOME="${HERMES_HOME:-/opt/data}"
PY="/opt/hermes/.venv/bin/python"
WL="$PY ${HERMES_HOME}/skills/productivity/workout-log/scripts/log_workout.py"
GAPI="$PY ${HERMES_HOME}/skills/productivity/google-workspace/scripts/google_api.py"
# Set WORKOUT_SHEET_ID in ~/.hermes/.env or Fly secrets (see .env.example)
```

On local Mac, same paths with `HERMES_HOME=~/.hermes` and `PY=~/.hermes/hermes-agent/venv/bin/python`.

**WhatsApp reply rules:**
- Keep under ~500 chars; Kapso truncates at 4096.
- No markdown tables — use plain text bullets if needed.
- After logging, one-line confirmation: day, exercises, sets.
- Voice notes = same parse rules (text may start with `[Voice note]`).

**Auth on Fly:** requires `${HERMES_HOME}/google_token.json` (rsync'd from local OAuth). If missing, tell the user auth is not on the server yet — do not fake log data.

## Config

| Key | Value |
|---|---|
| Sheet ID | `WORKOUT_SHEET_ID` env var (from Google Sheet URL) |
| Daily Log tab | `Daily Log` — append-only workout rows |
| Workout Split tab | `Workout Split` — read-only reference for today's plan |
| Monthly Progress tab | `Monthly Progress` — update only when user explicitly asks |

## Prerequisites

```bash
$PY ${HERMES_HOME}/skills/productivity/google-workspace/scripts/setup.py --check
```

## Daily Log schema (one row per exercise)

| Col | Field | Example |
|---|---|---|
| A | Date | `2026-05-22` |
| B | Day | `Day 1` |
| C | Exercise | `Bench Press` |
| D–G | Set 1–4 | `80x8` |
| H | Notes | `RIR 2, good form` |

Set format: `{weight}x{reps}` — e.g. `80x8`, `60x10`. No `kg` suffix in cells.

## When to use

- **Log workout** — user reports sets/reps for one or more exercises
- **Today's plan** — "what am I training?", "what's Day 3?", "push day exercises"
- **History** — "what did I bench last week?", recent log lookup
- **Voice note** — transcribed gym recap (same parse rules)

Do **not** use for: meal tracking, bodyweight-only logging without exercises, or editing Workout Split (unless user explicitly asks to change the program).

## Workflow — log a workout

### 1. Parse the message

Extract per exercise:
- **exercise** — full name; fuzzy-match against Workout Split list when obvious (`bench` → `Bench Press`)
- **sets** — list up to 4, from patterns like `80x8x8`, `80kg x 8, 75 x 10`, `3x8 @ 80`
- **notes** — RIR, form, pain, substitutions
- **day** — only if user says "Day 2" / "pull day"; otherwise infer (see below)

`3x8 @ 80` → three sets of `80x8`. `80x8x8` → three sets `80x8`, `80x8`, `80x8`.

### 2. Infer day (if not stated)

```bash
$WL today
```

Uses the **last logged Day** in Daily Log. If empty, defaults to **Day 1**. User can override: "log this as Day 2".

### 3. Build JSON and write

Save to `/tmp/workout_log.json` (writable on Fly):

```json
{
  "day": "Day 1",
  "entries": [
    {
      "exercise": "Bench Press",
      "sets": ["80x8", "80x8", "75x10"],
      "notes": "RIR 2"
    }
  ]
}
```

Dry-run if ambiguous:

```bash
$WL log /tmp/workout_log.json --dry-run
```

Then append:

```bash
$WL log /tmp/workout_log.json
```

### 4. Confirm to user (WhatsApp)

Example: `Logged Day 1 — Bench Press 80x8/80x8/75x10. RIR 2.`

## Workflow — today's plan

```bash
$WL today
```

Summarize focus + exercise list. Mention if today is Rest / HIIT.

## Workflow — recent history

```bash
$WL history --limit 15
```

## Monthly Progress

Only update when user **explicitly** asks. Read the tab first, then use `$GAPI sheets update`.

## Rules

1. **Append only** to Daily Log — never delete or overwrite existing rows.
2. **One row per exercise** per session — all sets go in columns D–G.
3. **Confirm ambiguous parses** — if weight/reps unclear, ask once before writing.
4. **Match exercise names** to Workout Split spelling when possible.
5. **Auth errors** — say Google auth is missing on the server; do not guess sheet contents.

## Exercise aliases

| User says | Map to |
|---|---|
| bench, flat bench | Bench Press |
| incline | Incline Press |
| lat pull, pulldown | Lat Pulldown |
| OHP, shoulder press | Shoulder Press (or DB Press on Day 5) |
| RDL | RDL |
| leg press | Leg Press |
| curls | DB Curl (or Hammer Curl if specified) |

## Troubleshooting

| Problem | Fix |
|---|---|
| `NOT_AUTHENTICATED` | Rsync `google_token.json` + `google_client_secret.json` to Fly `/opt/data` |
| `403` on sheet | Share sheet with OAuth Google account |
| Script not found | Redeploy or check `${HERMES_HOME}/skills/productivity/workout-log/` |
| Wrong day inferred | Pass explicit `"day"` in JSON |
