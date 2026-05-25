# Kapso WhatsApp webhook + Hermes gateway in one machine.
# Base image: https://hub.docker.com/r/nousresearch/hermes-agent
FROM nousresearch/hermes-agent:latest

USER root

COPY requirements.txt /opt/kapso/requirements.txt
RUN uv pip install --python /opt/hermes/.venv/bin/python --no-cache -r /opt/kapso/requirements.txt

COPY kapso_whatsapp /opt/kapso/kapso_whatsapp
COPY skills /opt/kapso/skills
COPY docker/fly-boot.sh /opt/kapso/fly-boot.sh
COPY docker/SOUL.md /opt/kapso/SOUL.md
COPY docker/SOUL.workout.md /opt/kapso/SOUL.workout.md
RUN chmod 0755 /opt/kapso/fly-boot.sh && chown -R hermes:hermes /opt/kapso

USER root

# OpenAI-compatible API server (loopback only; Kapso bridge calls it from the same container).
ENV API_SERVER_ENABLED=true
ENV API_SERVER_HOST=127.0.0.1
ENV API_SERVER_PORT=8642

# Match Fly [http_service] internal_port unless you override with fly secrets / env.
ENV PORT=8080
ENV KAPSO_BIND_PORT=8080

ENTRYPOINT ["/usr/bin/tini", "-g", "--"]
CMD ["/usr/bin/bash", "/opt/kapso/fly-boot.sh"]
