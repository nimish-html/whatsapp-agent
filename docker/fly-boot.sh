#!/usr/bin/env bash
set -euo pipefail

export HERMES_HOME="${HERMES_HOME:-/opt/data}"
export HERMES_VENV_PYTHON="/opt/hermes/.venv/bin/python"
export PYTHONPATH="/opt/kapso:${PYTHONPATH:-}"

API_PORT="${API_SERVER_PORT:-8642}"
WAIT_SECS="${STARTUP_HEALTH_WAIT_SECONDS:-180}"

if [ -f /opt/hermes/.venv/bin/activate ]; then
  # Official image normally does this in its entrypoint; we bypass that on Fly
  # because its volume chown can block startup before our HTTP server binds.
  # shellcheck disable=SC1091
  source /opt/hermes/.venv/bin/activate
fi

mkdir -p "${HERMES_HOME}"/{cron,sessions,logs,hooks,memories,skills,skins,plans,workspace,home}

# Always (re)write the .env so the OPENAI_API_KEY Fly secret is visible to Hermes.
# We do this unconditionally so a stale volume never hides the key.
{
  [ -f "${HERMES_HOME}/.env" ] && grep -v '^OPENAI_API_KEY=' "${HERMES_HOME}/.env" || true
} > "${HERMES_HOME}/.env.tmp" 2>/dev/null && mv "${HERMES_HOME}/.env.tmp" "${HERMES_HOME}/.env" || true
if [ -n "${OPENAI_API_KEY:-}" ]; then
  printf 'OPENAI_API_KEY=%s\n' "${OPENAI_API_KEY}" >> "${HERMES_HOME}/.env"
  echo "[fly-boot] OPENAI_API_KEY written to ${HERMES_HOME}/.env"
else
  echo "[fly-boot] WARNING: OPENAI_API_KEY is unset — Hermes will likely fail with 401" >&2
fi

if [ -n "${WORKOUT_SHEET_ID:-}" ]; then
  {
    [ -f "${HERMES_HOME}/.env" ] && grep -v '^WORKOUT_SHEET_ID=' "${HERMES_HOME}/.env" || true
  } > "${HERMES_HOME}/.env.tmp" 2>/dev/null && mv "${HERMES_HOME}/.env.tmp" "${HERMES_HOME}/.env" || true
  printf 'WORKOUT_SHEET_ID=%s\n' "${WORKOUT_SHEET_ID}" >> "${HERMES_HOME}/.env"
  export WORKOUT_SHEET_ID
  echo "[fly-boot] WORKOUT_SHEET_ID written to ${HERMES_HOME}/.env"
fi

# Always overwrite config.yaml so stale volume settings (e.g. old OpenRouter config)
# can't shadow the fly.toml env vars. We derive values from env vars so the config
# stays in sync with whatever is set in fly.toml / fly secrets.
_INFERENCE_PROVIDER="${HERMES_INFERENCE_PROVIDER:-custom}"
_INFERENCE_MODEL="${HERMES_INFERENCE_MODEL:-gpt-5.4-mini}"
_OPENAI_BASE_URL="${OPENAI_BASE_URL:-https://api.openai.com/v1}"

cat > "${HERMES_HOME}/config.yaml" <<HERMES_CONFIG
model:
  default: "${_INFERENCE_MODEL}"
  provider: "${_INFERENCE_PROVIDER}"
  base_url: "${_OPENAI_BASE_URL}"

agent:
  # gpt-4o rejects include=reasoning.encrypted_content (Hermes #23450).
  reasoning_effort: none
HERMES_CONFIG
echo "[fly-boot] config.yaml written (provider=${_INFERENCE_PROVIDER} model=${_INFERENCE_MODEL} base_url=${_OPENAI_BASE_URL})"

if [ -f /opt/kapso/SOUL.md ]; then
  cp /opt/kapso/SOUL.md "${HERMES_HOME}/SOUL.md"
  echo "[fly-boot] wrote SOUL.md (workout WhatsApp prompts)"
elif [ -f /opt/kapso/SOUL.workout.md ]; then
  if [ ! -f "${HERMES_HOME}/SOUL.md" ]; then
    cp /opt/kapso/SOUL.workout.md "${HERMES_HOME}/SOUL.md"
  elif ! grep -q "workout-log" "${HERMES_HOME}/SOUL.md" 2>/dev/null; then
    printf '\n' >> "${HERMES_HOME}/SOUL.md"
    cat /opt/kapso/SOUL.workout.md >> "${HERMES_HOME}/SOUL.md"
  fi
fi

mkdir -p "${HERMES_HOME}/skills/productivity" "${HERMES_HOME}/email_drafts"

if [ -d /opt/kapso/skills/productivity/workout-log ]; then
  rm -rf "${HERMES_HOME}/skills/productivity/workout-log"
  cp -r /opt/kapso/skills/productivity/workout-log "${HERMES_HOME}/skills/productivity/"
  chmod +x "${HERMES_HOME}/skills/productivity/workout-log/scripts/log_workout.py" 2>/dev/null || true
  echo "[fly-boot] installed workout-log skill → ${HERMES_HOME}/skills/productivity/workout-log"
fi

if [ -d /opt/kapso/skills/productivity/email-inbox ]; then
  rm -rf "${HERMES_HOME}/skills/productivity/email-inbox"
  cp -r /opt/kapso/skills/productivity/email-inbox "${HERMES_HOME}/skills/productivity/"
  chmod +x "${HERMES_HOME}/skills/productivity/email-inbox/scripts/"*.py 2>/dev/null || true
  echo "[fly-boot] installed email-inbox skill → ${HERMES_HOME}/skills/productivity/email-inbox"
fi

if [ ! -d "${HERMES_HOME}/skills/productivity/google-workspace" ] && [ -d /opt/hermes/skills/productivity/google-workspace ]; then
  cp -r /opt/hermes/skills/productivity/google-workspace "${HERMES_HOME}/skills/productivity/"
  echo "[fly-boot] installed google-workspace skill from image → ${HERMES_HOME}/skills/productivity/google-workspace"
fi

if [ -d /opt/hermes/skills ] && [ -f /opt/hermes/tools/skills_sync.py ]; then
  python /opt/hermes/tools/skills_sync.py || true
fi

if [ ! -f "${HERMES_HOME}/google_token.json" ]; then
  echo "[fly-boot] WARNING: ${HERMES_HOME}/google_token.json missing — workout logging needs OAuth tokens (rsync from ~/.hermes)" >&2
fi

_health() {
  curl -sf "http://127.0.0.1:${API_PORT}/health" >/dev/null 2>&1
}

echo "[fly-boot] starting hermes gateway in background..."
hermes gateway run &
GW_PID=$!

_cleanup() {
  echo "[fly-boot] stopping gateway pid=${GW_PID}"
  kill "${GW_PID}" 2>/dev/null || true
}
trap _cleanup EXIT

elapsed=0
while ! _health; do
  sleep 1
  elapsed=$((elapsed + 1))
  if [ "${elapsed}" -ge "${WAIT_SECS}" ]; then
    echo "[fly-boot] timeout waiting for Hermes /health on port ${API_PORT}" >&2
    exit 1
  fi
done

echo "[fly-boot] Hermes /health OK; starting Kapso webhook (python -m kapso_whatsapp)"

python -m kapso_whatsapp
