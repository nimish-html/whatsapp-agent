# Cursor Agent Deployment Guide

Step-by-step plan: **you** do account/UI work on each platform, then **paste the prompt** into Cursor so the agent runs commands and edits files.

**Starter repo:** [github.com/nimish-html/hermes-kapso-fly](https://github.com/nimish-html/hermes-kapso-fly)

Replace placeholders like `YOUR_APP_NAME` and `sk-...`. Paste real keys only inside Cursor prompts — never commit them to GitHub.

---

## Step 0 — Create accounts (you do this manually)

| Platform | URL | What you need later |
|----------|-----|---------------------|
| **GitHub** | [github.com](https://github.com) | Optional: fork this template privately |
| **OpenAI** | [platform.openai.com](https://platform.openai.com) | API key for Hermes LLM + voice transcription |
| **Fly.io** | [fly.io](https://fly.io) | Deploy the bot (add a credit card if prompted) |
| **Kapso** | [kapso.ai](https://kapso.ai) | WhatsApp bridge — API key, webhook secret, phone number ID |
| **Google Cloud** *(optional)* | [console.cloud.google.com](https://console.cloud.google.com) | OAuth client for Sheets/Gmail skills |

Create a workspace folder on your machine:

```bash
mkdir -p ~/projects/hermes-bot
```

---

## Step 1 — Clone the starter repo

### You do (manual)

Nothing else — Cursor will clone for you.

**Optional:** GitHub → open [hermes-kapso-fly](https://github.com/nimish-html/hermes-kapso-fly) → **Use this template** → create a private repo if you want your own fork.

### Paste into Cursor

```
Clone the Hermes + Kapso + Fly.io starter template into ~/projects/hermes-bot/hermes-kapso-fly:

https://github.com/nimish-html/hermes-kapso-fly

Then:
1. Open the folder in Cursor
2. Confirm these exist: kapso_whatsapp/, fly.toml, Dockerfile, docker/fly-boot.sh, skills/, .env.example
3. Copy .env.example to ~/.hermes/.env.example-reference (do NOT put secrets in the repo)

Do not commit API keys or OAuth files.
```

### Expected outcome

| Path | Purpose |
|------|---------|
| `~/projects/hermes-bot/hermes-kapso-fly` | Deployable bot (Kapso + Fly + skills) |
| `~/.hermes/` | Hermes runtime data (created in Step 2) |

---

## Step 2 — Install Hermes Agent locally

Hermes CLI is required for local OAuth, `~/.hermes/` setup, and rsync to Fly.

### You do (manual)

Have the upstream repo URL ready: `https://github.com/NousResearch/hermes-agent`

### Paste into Cursor

```
Install Hermes Agent locally on my Mac.

1. Clone https://github.com/NousResearch/hermes-agent into ~/projects/hermes-bot/hermes-agent
2. Follow the official install instructions in that repo to install the hermes CLI and create ~/.hermes/
3. Verify: hermes --version and test -d ~/.hermes
4. Tell me the exact health-check command once the gateway is running

Do not commit API keys.
```

### Expected outcome

- `hermes` CLI works
- `~/.hermes/` exists (`HERMES_HOME`)

---

## Step 3 — OpenAI API key and local Hermes config

### You do (manual — OpenAI portal)

1. [platform.openai.com](https://platform.openai.com) → sign in
2. **Settings → Billing** → add payment method
3. **API keys → Create new secret key** → name `hermes-bot` → copy `sk-...` (shown once)
4. Do not paste the key into GitHub, Slack, or commit it

### Paste into Cursor

```
Set up Hermes to run locally with OpenAI.

Repo path: ~/projects/hermes-bot/hermes-kapso-fly
My API key: OPENAI_API_KEY=sk-PASTE_YOUR_KEY_HERE

Do the following:
1. Write OPENAI_API_KEY to ~/.hermes/.env (never commit)
2. Copy skills from the repo into ~/.hermes/skills/productivity/:
   - workout-log
   - email-inbox
3. Copy docker/SOUL.md from the repo to ~/.hermes/SOUL.md
4. Enable Hermes API Server for local testing:
   API_SERVER_ENABLED=true, API_SERVER_HOST=127.0.0.1, API_SERVER_PORT=8642
   Generate API_SERVER_KEY: openssl rand -hex 24
   Set HERMES_API_KEY to the same value
5. Start hermes gateway run in a background terminal
6. Verify: curl -sf http://127.0.0.1:8642/health

Tell me if health check passes.
```

| Key | Stored where | In git? |
|-----|--------------|---------|
| `OPENAI_API_KEY` | `~/.hermes/.env` | Never |
| `API_SERVER_KEY` | shell / Fly secrets later | Never |

---

## Step 4 — Google Workspace *(optional — Sheets + Gmail)*

Skip if you only want basic WhatsApp chat without Google.

### You do (manual — Google Cloud Console)

1. [console.cloud.google.com](https://console.cloud.google.com) → create/select project
2. **APIs & Services → Library** → enable **Google Sheets API** and **Gmail API**
3. **OAuth consent screen** → External → add yourself as **Test user**
4. **Credentials → Create → OAuth client ID → Desktop app** → download JSON
5. Save as `~/.hermes/google_client_secret.json`
6. Create a Google Sheet for workouts (tabs: `Daily Log`, `Workout Split`) → **Share** with your OAuth Google account
7. Copy **Sheet ID** from URL: `https://docs.google.com/spreadsheets/d/SHEET_ID/edit`

### Paste into Cursor

```
Connect Google Workspace to my local Hermes install.

OAuth client file: ~/.hermes/google_client_secret.json
Workout sheet ID: PASTE_SHEET_ID_HERE

Do the following:
1. Add WORKOUT_SHEET_ID=PASTE_SHEET_ID_HERE to ~/.hermes/.env
2. Run google-workspace setup:
   ~/.hermes/hermes-agent/venv/bin/python ~/.hermes/skills/productivity/google-workspace/scripts/setup.py --check
   If not authenticated, run setup.py and guide me through browser OAuth
3. Verify:
   - ~/.hermes/google_token.json exists
   - log_workout.py today (with WORKOUT_SHEET_ID exported)
   - list_inbox.py --days 1
4. Confirm google_token.json and google_client_secret.json are gitignored

These files will be rsync'd to Fly later — never in the Docker image or git.
```

---

## Step 5 — Fly.io account and deploy

### You do (manual)

1. Sign up at [fly.io](https://fly.io) → verify email → add billing if prompted
2. Pick a **Fly app name**: lowercase letters, numbers, hyphens only (e.g. `my-hermes-bot`)
3. Install flyctl if needed: [fly.io/docs/hands-on/install-flyctl](https://fly.io/docs/hands-on/install-flyctl)

### Paste into Cursor

```
Deploy my Hermes + Kapso bot to Fly.io.

Repo: ~/projects/hermes-bot/hermes-kapso-fly
Fly app name: YOUR_APP_NAME
Region: iad

Secrets (paste real values — never commit):
OPENAI_API_KEY=sk-PASTE_YOUR_KEY
Generate API_SERVER_KEY with openssl rand -hex 24; use same value for HERMES_API_KEY.
WORKOUT_SHEET_ID=PASTE_IF_USING_WORKOUT_SKILL

Kapso secrets — skip if Step 6 not done yet:
KAPSO_API_KEY=
KAPSO_WEBHOOK_SECRET=
KAPSO_PHONE_NUMBER_ID=

In order:
1. fly auth login (I'll complete browser login)
2. Edit fly.toml → app = "YOUR_APP_NAME"
3. fly apps create YOUR_APP_NAME
4. fly volumes create hermes_data --region iad --size 3
5. fly secrets set OPENAI_API_KEY=... API_SERVER_KEY=... HERMES_API_KEY=... WORKOUT_SHEET_ID=...
   (Add KAPSO_* if provided)
6. fly deploy
7. Rsync local Hermes data to Fly:
   rsync -avz ~/.hermes/ fly@YOUR_APP_NAME.internal:/opt/data/
8. curl -sf https://YOUR_APP_NAME.fly.dev/health
9. fly logs --app YOUR_APP_NAME

Return the Kapso webhook URL I must register:
https://YOUR_APP_NAME.fly.dev/webhooks/whatsapp
```

### Fly secrets reference

| Secret | Required | Source |
|--------|----------|--------|
| `OPENAI_API_KEY` | yes | OpenAI portal |
| `API_SERVER_KEY` | yes | `openssl rand -hex 24` |
| `HERMES_API_KEY` | yes | same as `API_SERVER_KEY` |
| `WORKOUT_SHEET_ID` | if using workout skill | Google Sheet URL |
| `KAPSO_API_KEY` | before WhatsApp | Kapso dashboard |
| `KAPSO_WEBHOOK_SECRET` | before WhatsApp | Kapso webhook setup |
| `KAPSO_PHONE_NUMBER_ID` | recommended | Kapso WhatsApp number page |

---

## Step 6 — Kapso WhatsApp integration

Do this **after** Step 5 — you need the Fly webhook URL.

### You do (manual — Kapso dashboard)

1. Sign up / log in at [kapso.ai](https://kapso.ai)
2. Create a **project**
3. **Connect WhatsApp** → link your number → copy **`phone_number_id`**
4. **Project settings / API keys** → copy **`KAPSO_API_KEY`**
5. Generate webhook secret: `openssl rand -hex 32` (use same value in Kapso + Fly)
6. **WhatsApp → your number → Webhooks → Add webhook**:
   - Kind: **Kapso**
   - URL: `https://YOUR_APP_NAME.fly.dev/webhooks/whatsapp`
   - Event: **`whatsapp.message.received`**
   - Secret: same as `KAPSO_WEBHOOK_SECRET`

### Paste into Cursor

```
Integrate Kapso WhatsApp with my Fly deployment.

Fly app: YOUR_APP_NAME
Webhook URL: https://YOUR_APP_NAME.fly.dev/webhooks/whatsapp

KAPSO_API_KEY=paste_here
KAPSO_WEBHOOK_SECRET=paste_here
KAPSO_PHONE_NUMBER_ID=paste_here

1. fly secrets set KAPSO_API_KEY=... KAPSO_WEBHOOK_SECRET=... KAPSO_PHONE_NUMBER_ID=... --app YOUR_APP_NAME
2. Confirm fly.toml has KAPSO_WEBHOOK_ROUTE=/webhooks/whatsapp
3. fly deploy --app YOUR_APP_NAME
4. Watch fly logs while I send WhatsApp "hello"
5. Tell me if webhook returned 200 and bot replied
```

---

## Step 7 — End-to-end smoke test

### Paste into Cursor

```
Smoke test my Hermes + Kapso + Fly deployment.

App: YOUR_APP_NAME

1. curl https://YOUR_APP_NAME.fly.dev/health
2. fly logs --app YOUR_APP_NAME (last 50 lines)
3. If Google OAuth configured:
   fly ssh console -a YOUR_APP_NAME -C '/opt/hermes/.venv/bin/python /opt/data/skills/productivity/workout-log/scripts/log_workout.py today'
4. List any missing files under /opt/data (google_token.json, SOUL.md)

I'll send these WhatsApp messages — tell me expected replies:
- "What's my workout today?"
- "Check my inbox"
- "Log bench 80x8 RIR 2"
```

---

## Secret storage cheat sheet

| Secret | Get from | Local | Fly |
|--------|----------|-------|-----|
| OpenAI | platform.openai.com/api-keys | `~/.hermes/.env` | `fly secrets set` |
| Hermes bearer | `openssl rand -hex 24` | shell env | `API_SERVER_KEY` + `HERMES_API_KEY` |
| Workout sheet | Google Sheet URL | `~/.hermes/.env` | `fly secrets set WORKOUT_SHEET_ID` |
| Kapso API key | Kapso project settings | — | `fly secrets set` |
| Kapso webhook secret | Kapso webhook setup | — | `fly secrets set` |
| Kapso phone ID | Kapso number page | — | `fly secrets set` |
| Google OAuth | Google Cloud Console | `~/.hermes/google_*.json` | rsync → `/opt/data/` |

**Never:** commit secrets, put them in `fly.toml`, or push to GitHub.

---

## Troubleshooting prompts

**Fly app name invalid:**
```
Fly deploy failed: app name must be lowercase letters, numbers, hyphens only.
Fix fly.toml app name and redeploy. Current: PASTE_NAME
```

**Webhook 401:**
```
Kapso webhooks return 401. Verify KAPSO_WEBHOOK_SECRET on Fly matches Kapso dashboard for https://YOUR_APP.fly.dev/webhooks/whatsapp
```

**Google auth missing on Fly:**
```
OAuth error on Fly. Rsync ~/.hermes/google_token.json and google_client_secret.json to fly@YOUR_APP.internal:/opt/data/ and re-test.
```

**Workout sheet error:**
```
log_workout.py fails with WORKOUT_SHEET_ID unset. Set fly secrets set WORKOUT_SHEET_ID=... and ensure fly-boot wrote it to /opt/data/.env
```

**Hermes 401:**
```
Hermes 401 on Fly. Check OPENAI_API_KEY Fly secret and fly logs for [fly-boot] OPENAI_API_KEY written
```

---

## Optional: private fork

GitHub → [hermes-kapso-fly](https://github.com/nimish-html/hermes-kapso-fly) → **Use this template** → create private repo → clone your fork instead in Step 1.

See also: [DEPLOY.md](DEPLOY.md) for operational details and webhook curl examples.
