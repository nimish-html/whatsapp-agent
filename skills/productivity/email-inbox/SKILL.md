---
name: email-inbox
description: >
  Gmail inbox triage and reply drafting. Use when the user asks to
  check email, review inbox, find emails needing replies, draft a reply, or
  mentions mail/messages from the last day. NEVER send email directly — use
  create_draft.py and wait for user approval via send_draft.py.
version: 1.0.0
author: hermes-kapso-fly
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [gmail, email, inbox, replies, whatsapp, kapso]
    related_skills: [google-workspace]
---

# Email Inbox — Gmail via Hermes

Triage Gmail and draft replies. **Sending requires explicit user approval** — never call `google_api.py gmail send` or `gmail reply` directly.

## WhatsApp / Kapso (Fly.io)

```bash
export HERMES_HOME="${HERMES_HOME:-/opt/data}"
PY="/opt/hermes/.venv/bin/python"
EI="${HERMES_HOME}/skills/productivity/email-inbox/scripts"
GAPI="$PY ${HERMES_HOME}/skills/productivity/google-workspace/scripts/google_api.py"
```

## Scripts

| Script | Purpose |
|---|---|
| `list_inbox.py` | Fetch last N days of inbox as JSON |
| `create_draft.py` | Save pending reply draft (does NOT send) |
| `send_draft.py` | Send draft — **only after user says approve** |

## Inbox check flow

1. Run `$PY $EI/list_inbox.py --days 1`
2. Read messages JSON — identify which need replies (direct To: you, questions, deadlines, not noreply/newsletters)
3. Reply with numbered list (max 5 needing action). Include message `id` internally for drafting.

Default search: `newer_than:1d in:inbox -category:promotions -category:social`

## Draft reply flow

1. User picks a message (by number or "reply to Alice about budget")
2. `$GAPI gmail get MESSAGE_ID` — read full thread if needed
3. Write reply body
4. `$PY $EI/create_draft.py --message-id MESSAGE_ID --body "..."` 
5. Show draft to user with draft ID:

```
Draft abc12345:
To: alice@example.com
Re: Q2 budget
---
Hi Alice, I'll send numbers tomorrow.
---
Reply "approve abc12345" to send, or "edit abc12345: new text"
```

## Send flow (approval only)

**Do NOT run send_draft.py yourself.** The Kapso bridge handles `approve DRAFT_ID` messages directly.

If user says approve/send and you're in CLI (not WhatsApp bridge), only then:

```bash
$PY $EI/send_draft.py DRAFT_ID --approved
```

## Edit draft

```bash
$PY $EI/create_draft.py --draft-id abc12345 --body "Updated reply text"
```

## Rules

1. **NEVER** run `gmail send` or `gmail reply` — only `create_draft.py` and (on approval) the bridge runs `send_draft.py`
2. Keep WhatsApp replies under ~500 chars for summaries; show full draft text when user is reviewing
3. Auth: requires `${HERMES_HOME}/google_token.json` with Gmail scopes
4. For complex Gmail queries, `skill_view('google-workspace', file_path='references/gmail-search-syntax.md')`

## Auth check

```bash
$PY ${HERMES_HOME}/skills/productivity/google-workspace/scripts/setup.py --check
```
