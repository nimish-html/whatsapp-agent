# Kapso WhatsApp ↔ Hermes on [Fly.io](http://Fly.io)

This repo bundles a Kapso-signed webhook adapter with Hermes Agent inside the official `nousresearch/hermes-agent` image.

## Architecture


| Component                  | Role                                                                                                                                                                                                                                                                                                                               |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `hermes gateway run`       | Hermes daemon; exposes OpenAI-compatible **API Server** when `API_SERVER_ENABLED=true`.                                                                                                                                                                                                                                            |
| `python -m kapso_whatsapp` | `POST /webhooks/whatsapp`: verifies `X-Webhook-Signature` (HMAC-SHA256 of **raw body** per Kapso security docs), accepts `whatsapp.message.received`, calls Hermes `**POST /v1/responses`** with `conversation` + `store: true` (multi-turn chain + stored tool history), replies via `**POST …/messages`** on Kapso’s Meta proxy. |


Hermes wiring is documented in Hermes upstream [API Server](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/api-server.md).

**Latency / Kapso 10s window:** Hermes replies can exceed Kapso’s quick-ack guidance. This service **responds `200 OK` immediately** after verifying HMAC, then finishes Hermes send + outbound WhatsApp in a background asyncio task—do not rely on HTTP response timing.

## Prerequisites (user checklist)

1. **[Kapso](https://kapso.ai)** — project API key (`X-API-Key`), webhook `secret_key`, WhatsApp Cloud number’s `phone_number_id`, and outbound send permissions.
2. **LLM backend** — whichever keys your Hermes profile needs (for example OpenAI-compatible provider). Configure through Fly secrets → environment (Hermes merges env vars with `/opt/data/.env`).
3. **Fly.io** CLI logged in (`fly auth login`), billing enabled if required.
4. **Volume** — first deploy expects a Fly volume named `hermes_data` in `primary_region` (see bootstrap commands below).

### Kapso signup & webhook checklist

- Add a **WhatsApp (Kapso)** webhook subscription for `[whatsapp.message.received](https://docs.kapso.ai/docs/platform/webhooks/event-types)` pointing at:
`https://<YOUR_FLY_APP>.fly.dev/webhooks/whatsapp`
(Kapso examples use HTTPS paths such as `/webhooks/whatsapp`; this project defaults `KAPSO_WEBHOOK_ROUTE=/webhooks/whatsapp`.)
- Save the webhook **secret_key** → `KAPSO_WEBHOOK_SECRET` Fly secret (must match Kapso dashboard/CLI registration).
- Record `phone_number_id` → optional Fly secret `**KAPSO_PHONE_NUMBER_ID`** (payloads normally include `phone_number_id`; the fallback secret helps local tests).

## Bootstrap commands

Replace placeholders. **Fly app name:** only `a-z`, `0-9`, and `-` (no underscores). Example: `my-hermes-bot`.

```bash
git checkout -b kapso/fly-deploy

fly apps create YOUR_APP_NAME
fly volumes create hermes_data --region iad --size 3

KEY="$(openssl rand -hex 24)"
fly secrets set \
  OPENAI_API_KEY="sk-..." \
  API_SERVER_KEY="$KEY" \
  HERMES_API_KEY="$KEY" \
  KAPSO_API_KEY="YOUR_KAPSO_PROJECT_KEY" \
  KAPSO_WEBHOOK_SECRET="YOUR_WEBHOOK_SECRET" \
  KAPSO_PHONE_NUMBER_ID="YOUR_PHONE_NUMBER_ID" \
  WORKOUT_SHEET_ID="YOUR_GOOGLE_SHEET_ID"
```

Then set `fly.toml → app = "YOUR_APP_NAME"` and deploy:

```bash
fly deploy
```

### Secrets / env inventory


| Variable                                   | Required    | Notes                                                                                                      |
| ------------------------------------------ | ----------- | ---------------------------------------------------------------------------------------------------------- |
| `API_SERVER_ENABLED`                       | no          | Set in image + `[env]` (`true`).                                                                           |
| `API_SERVER_HOST`                          | no          | `127.0.0.1` — API server reachable only inside the VM.                                                     |
| `API_SERVER_PORT`                          | no          | Default `8642`; keep aligned with `HERMES_API_BASE`.                                                       |
| `API_SERVER_KEY`                           | yes         | Bearer token Hermes expects (`Authorization:` on `/v1/responses`).                                         |
| `HERMES_API_KEY`                           | recommended | Duplicate of `API_SERVER_KEY` unless you deliberately split bridges.                                       |
| `HERMES_MODEL_NAME`                        | optional    | Default `hermes-agent` (advertised `/v1/models` name unless overridden upstream).                          |
| `OPENAI_API_KEY` *(or other provider env)* | depends     | Match your Hermes profile / `config.yaml`.                                                                 |
| `KAPSO_API_KEY`                            | yes         | Sent as `X-API-Key` to Kapso REST.                                                                         |
| `KAPSO_WEBHOOK_SECRET`                     | yes         | Validates `X-Webhook-Signature` ([Kapso security](https://docs.kapso.ai/docs/platform/webhooks/security)). |
| `KAPSO_PHONE_NUMBER_ID`                    | optional    | Fallback outbound path `{id}/messages` if missing from payload.                                            |
| `KAPSO_MESSAGES_BASE_URL`                  | optional    | Default `https://api.kapso.ai/meta/whatsapp/v24.0`.                                                        |
| `WORKOUT_SHEET_ID`                         | optional    | Google Sheet ID for `workout-log` skill (from sheet URL). Set via Fly secret or `fly.toml` `[env]`.       |


Never commit `.env`/keys—Fly secrets only.

### Voice notes

Inbound `type=audio` voice notes are transcribed and forwarded to Hermes as plain text (same `POST /v1/responses` flow as typed messages). Kapso’s webhook may include `message.kapso.transcript.text`; if that is missing, the bridge downloads the audio via Kapso’s media API and transcribes with OpenAI Whisper.

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `WHISPER_MODEL` | `whisper-1` | STT model for Whisper fallback |
| `WHISPER_API_KEY` | falls back to `OPENAI_API_KEY` | Separate key if needed |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Whisper API base (shared with Hermes) |
| `KAPSO_VOICE_TRANSCRIBE_FAILED_MESSAGE` | `I couldn't understand that voice note. Try again or send text.` | User-facing reply when transcription fails |
| `KAPSO_VOICE_NOTE_PREFIX` | `1` | When enabled, Hermes input is prefixed with `[Voice note]` |

Ensure `OPENAI_API_KEY` (or `WHISPER_API_KEY`) is set on Fly if you expect Whisper fallback when Kapso’s inline transcript is absent or still pending.

### Register webhook with Kapso (dashboard or HTTP)

Dashboard: Sidebar → WhatsApp → your number → **Webhooks** → add Kapso webhook with your Fly URL.

HTTP example aligned with Kapso docs:

```bash
curl -sS -X POST \
  -H "X-API-Key: ${KAPSO_API_KEY}" \
  -H "Content-Type: application/json" \
  -d @- "https://api.kapso.ai/platform/v1/whatsapp/phone_numbers/${KAPSO_PHONE_NUMBER_ID}/webhooks" <<EOF
{
  "whatsapp_webhook": {
    "kind": "kapso",
    "url": "https://YOUR_APP.fly.dev/webhooks/whatsapp",
    "events": ["whatsapp.message.received"],
    "secret_key": "${KAPSO_WEBHOOK_SECRET}"
  }
}
EOF
```

Use the Kapso CLI if you prefer (`https://docs.kapso.ai/docs/whatsapp/cli`).

## Seed Hermes `/opt/data` via Fly SSH / rsync

Persisted data lives at `/opt/data` (mounted from `hermes_data`):

```bash
fly ssh console -C 'mkdir -p /opt/data'
rsync -avz ~/.hermes/ fly@YOUR_APP.internal:/opt/data/

# Sanity check
fly ssh console -C 'ls -la /opt/data | head'
```

Optional one-off OAuth bootstrap secret: `**HERMES_AUTH_JSON_BOOTSTRAP**` (Hermes Dockerfile entrypoint writes it exactly once).

### Workout tracker (Google Sheets via WhatsApp)

The `workout-log` skill ships in the Docker image and is copied to `/opt/data/skills/` on boot. **Google OAuth tokens are not in the image** — sync them once after local setup:

```bash
fly machine start -a YOUR_APP_NAME

# Minimal sync (tokens + SOUL; skill is installed on deploy)
rsync -avz \
  ~/.hermes/google_token.json \
  ~/.hermes/google_client_secret.json \
  ~/.hermes/SOUL.md \
  fly@YOUR_APP_NAME.internal:/opt/data/

# Or full Hermes home (includes skills, memories, etc.)
rsync -avz ~/.hermes/ fly@YOUR_APP_NAME.internal:/opt/data/
```

Verify on the machine:

```bash
fly ssh console -a YOUR_APP_NAME -C \
  '/opt/hermes/.venv/bin/python /opt/data/skills/productivity/workout-log/scripts/log_workout.py today'
```

WhatsApp flow: message → Kapso webhook → Hermes `/v1/responses` → agent loads `workout-log` → runs `log_workout.py` → replies via Kapso send API.

Example messages: *"What's my workout today?"*, *"Log bench 80x8x8 RIR 2"*, or a voice note with the same content.


```bash
fly logs
curl -sf https://YOUR_APP.fly.dev/health   # aiohttp shim
```

Hermes upstream health remains on `127.0.0.1:8642` (not publicly exposed).

## Troubleshooting

### `app name must consist of only lowercase letters, numbers, and dashes`

Fly names are **DNS labels**: only `a-z`, `0-9`, and `-`. No underscores, uppercase, or `/`.

1. Open your repo’s [`fly.toml`](fly.toml) on GitHub and confirm the **`app = "..."`** line matches a valid name (copy/paste from this repo’s `main` if unsure).
2. In **Fly.io → deploy from GitHub**, find the **Application name** field. The auto-filled value is often wrong (repo slug with `_`, mixed case, etc.). **Replace it** with the exact same string as `fly.toml` → `app` (e.g. `your-hermes-bot`).
3. Prefer **`fly deploy`** from your laptop after `fly auth login` instead of the Launch wizard:

```bash
git pull
fly apps create your-hermes-bot   # once; pick another name if taken
fly deploy --app your-hermes-bot
```

(Ensure `fly.toml` `app` matches `--app`.)

## Caveats / blockers

1. **Public image paths** — The Dockerfile installs `aiohttp` into `/opt/hermes/.venv` and invokes `python -m kapso_whatsapp`; if upstream moves venv/layout, adjust `Dockerfile`.
2. **Non-text inbound** — Text and voice notes (`type=audio`) are supported; image/video/document and other types are still ignored.
3. **Idempotency cache** — In-memory only (`X-Idempotency-Key`); process restarts re-deliver logically—usually harmless Hermes duplication.
4. **Responses extraction** — `extract_response_output_text` targets current Hermes Responses `output[].type=message` + `output_text` blocks (`gateway/platforms/api_server.py` locally).

### Hermes citations (validated against local source)


| Claim                                                                                                                         | Evidence                                                                     |
| ----------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `API_SERVER_`* exposes `/v1/chat/completions`, `/v1/responses`, `/health`.                                                    | `hermes-agent/gateway/platforms/api_server.py` router registration (~L3349). |
| `conversation` stitches multi-turn Responses state via server store + `previous_response_id` resolution (`set_conversation`). | `_handle_responses` (~L2065+) and `_response_store` helpers.                 |
| Bearer auth enforced when `API_SERVER_KEY` is set (`Authorization: Bearer …`).                                                | `_check_auth` usage in `_handle_responses`.                                  |
| Named `conversation` persists tool + transcript chaining for WhatsApp threading.                                              | `website/docs/user-guide/features/api-server.md`.                            |


Sources: Kapso webhook security + event payloads ([docs.kapso.ai](https://docs.kapso.ai/docs/platform/webhooks/security)); Hermes API server docs/path above.