# Hermes + Kapso + Fly.io

Deploy a **WhatsApp AI assistant** powered by [Hermes Agent](https://github.com/NousResearch/hermes-agent), [Kapso](https://kapso.ai), and [Fly.io](https://fly.io).

```
WhatsApp → Kapso webhook → kapso_whatsapp bridge → Hermes API Server → skills → Kapso send → WhatsApp
```

## Start here

**New to this stack?** Follow **[AGENT-GUIDE.md](AGENT-GUIDE.md)** — step-by-step prompts to paste into Cursor while you create accounts and copy API keys.

**Already deploying?** See **[DEPLOY.md](DEPLOY.md)** for Fly secrets, webhook registration, rsync, and troubleshooting.

## What's included

| Component | Purpose |
|-----------|---------|
| [`kapso_whatsapp/`](kapso_whatsapp/) | HMAC-verified WhatsApp webhook → Hermes `/v1/responses` → Kapso send API |
| [`Dockerfile`](Dockerfile) + [`docker/fly-boot.sh`](docker/fly-boot.sh) | Hermes gateway + Kapso bridge in one Fly machine |
| [`skills/productivity/workout-log/`](skills/productivity/workout-log/) | Log workouts to Google Sheets |
| [`skills/productivity/email-inbox/`](skills/productivity/email-inbox/) | Gmail triage + draft replies (approval required before send) |
| [`fly.toml`](fly.toml) | Fly app config, volume mount, env vars |
| [`.env.example`](.env.example) | All environment variables documented |

Hermes runtime uses the official Docker image `nousresearch/hermes-agent:latest`. Install the Hermes CLI locally for OAuth and seeding `~/.hermes/` before deploy.

## Quick clone

```bash
git clone https://github.com/nimish-html/hermes-kapso-fly.git
cd hermes-kapso-fly
```

Or use **GitHub → Use this template** to create your own private fork.

## Prerequisites

- [OpenAI API key](https://platform.openai.com/api-keys) (or compatible LLM provider)
- [Fly.io](https://fly.io) account + `flyctl`
- [Kapso](https://kapso.ai) account + WhatsApp number
- *(Optional)* [Google Cloud](https://console.cloud.google.com) OAuth for Sheets/Gmail skills

## Endpoints (after deploy)

| Route | Method | Purpose |
|-------|--------|---------|
| `/webhooks/whatsapp` | POST | Kapso inbound messages |
| `/health` | GET | Bridge health check |

## License

MIT — see [LICENSE](LICENSE).

## Maintainers

- **Public template (users clone this):** [nimish-html/hermes-kapso-fly](https://github.com/nimish-html/hermes-kapso-fly)
- **Private dev copy:** [nimish-html/hermes-agent](https://github.com/nimish-html/hermes-agent) — do not merge template export into `main`

First-time publish: [PUBLISH.md](PUBLISH.md)
