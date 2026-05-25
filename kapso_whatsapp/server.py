"""Async HTTP webhook: Kapso signature verification → Hermes /v1/responses → Kapso send API."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import uuid
import urllib.error
import urllib.request
from collections import OrderedDict
from typing import Any, Iterator

LOGGER = logging.getLogger("kapso_whatsapp")


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    if v is None or v.strip() == "":
        return default
    return v


def verify_hmac_sha256(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not signature_header or not secret:
        return False
    sig = signature_header.strip()
    if sig.lower().startswith("sha256="):
        sig = sig.split("=", 1)[1].strip()
    try:
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    except Exception:
        return False
    return hmac.compare_digest(sig.lower(), expected.lower())


def _normalize_events(payload: Any) -> Iterator[tuple[str | None, dict[str, Any]]]:
    """Yield (event_name_or_none, data_dict) per Kapso webhook delivery."""
    if isinstance(payload, list):
        for item in payload:
            yield from _normalize_events(item)
        return

    if not isinstance(payload, dict):
        return

    evt = payload.get("event")
    data = payload.get("data")
    if evt is not None and isinstance(data, dict):
        yield (str(evt), data)
        return

    if "message" in payload and isinstance(payload.get("message"), dict):
        hdr_evt = payload.get("_webhook_event")
        yield (hdr_evt if isinstance(hdr_evt, str) else None, payload)
        return

    nested = payload.get("events") or payload.get("batch")
    if isinstance(nested, list):
        for item in nested:
            yield from _normalize_events(item)


def _parse_transcript_from_kapso_content(content: str) -> str:
    marker = "Transcript:"
    idx = content.find(marker)
    if idx < 0:
        return ""
    return content[idx + len(marker) :].strip()


def _kapso_audio_transcript(kap: dict[str, Any]) -> str:
    transcript_obj = kap.get("transcript")
    if isinstance(transcript_obj, dict):
        text = transcript_obj.get("text")
        if isinstance(text, str) and text.strip():
            return text.strip()
    content = kap.get("content")
    if isinstance(content, str):
        parsed = _parse_transcript_from_kapso_content(content)
        if parsed:
            return parsed
    return ""


def extract_inbound_user_text(evt: dict[str, Any]) -> tuple[str | None, str, dict[str, Any]]:
    """Return (routing_key, user_text, meta) for inbound text or audio messages."""
    meta: dict[str, Any] = {}
    msg = evt.get("message")
    if not isinstance(msg, dict):
        return None, "", meta

    kap = msg.get("kapso") if isinstance(msg.get("kapso"), dict) else {}
    if kap.get("direction") == "outbound":
        return None, "", meta

    msg_type = msg.get("type")
    if msg_type not in ("text", "audio"):
        LOGGER.info("Skipping unsupported message type=%s", msg_type)
        return None, "", meta

    meta["msg_type"] = msg_type
    user_text = ""

    if msg_type == "text":
        body = ""
        text_obj = msg.get("text")
        if isinstance(text_obj, dict) and isinstance(text_obj.get("body"), str):
            body = text_obj["body"]
        elif isinstance(kap.get("content"), str):
            body = kap["content"]
        user_text = body.strip()
        if not user_text:
            return None, "", meta
    elif msg_type == "audio":
        user_text = _kapso_audio_transcript(kap)
        audio_obj = msg.get("audio")
        if isinstance(audio_obj, dict) and audio_obj.get("id") is not None:
            meta["media_id"] = str(audio_obj["id"]).strip()

    conv = evt.get("conversation") if isinstance(evt.get("conversation"), dict) else {}
    conv_key = conv.get("id") or conv.get("phone_number") or msg.get("from")
    conv_key = str(conv_key).strip() if conv_key not in (None, "") else None

    recipient = msg.get("from")
    recipient = str(recipient).strip() if recipient is not None else None
    meta["recipient"] = recipient

    if not recipient:
        LOGGER.warning("Inbound %s without message.from — cannot reply", msg_type)
        return conv_key or None, "", meta

    routing = conv_key or recipient or None

    LOGGER.debug(
        "Extracted inbound %s text_len=%s routing=%s recipient=%s media_id=%s",
        msg_type,
        len(user_text),
        routing,
        recipient,
        meta.get("media_id"),
    )

    return routing, user_text, meta


def _voice_note_prefix_enabled() -> bool:
    v = _env("KAPSO_VOICE_NOTE_PREFIX", "1") or "1"
    return v.strip().lower() not in ("0", "false", "no", "off")


def stable_conversation_name(routing_key: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in routing_key[:200])
    return f"kapso-wa-{safe}"


async def hermes_complete_responses(
    *,
    base: str,
    api_key: str,
    model: str,
    user_text: str,
    conversation: str,
    instructions: str | None = None,
) -> str:
    url = base.rstrip("/") + "/v1/responses"
    payload_obj: dict[str, Any] = {
        "model": model,
        "input": user_text,
        "store": True,
        "conversation": conversation,
    }
    if instructions:
        payload_obj["instructions"] = instructions
    body = json.dumps(payload_obj).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "X-Hermes-Session-Key": conversation,
    }

    def _post() -> dict[str, Any]:
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=float(_env("HERMES_HTTP_TIMEOUT_SECONDS", "600"))) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Hermes HTTP {e.code}: {detail}") from e
        return json.loads(raw)

    resp_obj = await asyncio.to_thread(_post)
    reply = extract_response_output_text(resp_obj)
    status = resp_obj.get("status")
    if status and status != "completed":
        LOGGER.warning("Hermes response status=%s id=%s", status, resp_obj.get("id"))
    return reply


def extract_response_output_text(resp: dict[str, Any]) -> str:
    chunks: list[str] = []
    for item in resp.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "message" and item.get("role") == "assistant":
            for part in item.get("content") or []:
                if isinstance(part, dict) and part.get("type") == "output_text":
                    txt = part.get("text") or ""
                    if isinstance(txt, str) and txt:
                        chunks.append(txt)
            continue
        if item.get("type") == "message":
            raw = item.get("content")
            if isinstance(raw, str) and raw:
                chunks.append(raw)
            elif isinstance(raw, list):
                for segment in raw:
                    if isinstance(segment, dict):
                        tx = segment.get("text") or segment.get("content")
                        if isinstance(tx, str) and tx:
                            chunks.append(tx)
    combined = "\n".join(chunks).strip()
    if combined:
        return combined
    if isinstance(resp.get("error"), dict):
        return f"[hermes-error] {resp['error'].get('message', resp['error'])}"
    return ""


async def kapso_send_text(*, api_key: str, phone_number_id: str, to_e164_digits: str, text: str) -> None:
    url = (
        (_env("KAPSO_MESSAGES_BASE_URL", "https://api.kapso.ai/meta/whatsapp/v24.0").rstrip("/"))
        + "/"
        + phone_number_id
        + "/messages"
    )
    payload_obj = {
        "messaging_product": "whatsapp",
        "to": to_e164_digits,
        "type": "text",
        "text": {"body": text[:4096]},
    }
    body = json.dumps(payload_obj).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "hermes-kapso-bridge/1.0",
        "X-API-Key": api_key,
    }

    def _post() -> None:
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                _ = resp.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Kapso send HTTP {e.code}: {detail}") from e

    await asyncio.to_thread(_post)


async def kapso_send_typing(*, api_key: str, phone_number_id: str, message_id: str) -> None:
    """Mark the inbound message as read and activate the typing indicator bubble."""
    url = (
        (_env("KAPSO_MESSAGES_BASE_URL", "https://api.kapso.ai/meta/whatsapp/v24.0").rstrip("/"))
        + "/"
        + phone_number_id
        + "/messages"
    )
    payload_obj = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator": {"type": "text"},
    }
    body = json.dumps(payload_obj).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "hermes-kapso-bridge/1.0",
        "X-API-Key": api_key,
    }

    def _post() -> None:
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                _ = resp.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            LOGGER.warning("Kapso typing indicator HTTP %s: %s", e.code, detail)
        except Exception as exc:
            LOGGER.warning("Kapso typing indicator failed: %s", exc)

    await asyncio.to_thread(_post)


async def kapso_get_media_download_url(*, api_key: str, media_id: str, phone_number_id: str) -> str:
    base = (_env("KAPSO_MESSAGES_BASE_URL", "https://api.kapso.ai/meta/whatsapp/v24.0") or "").rstrip("/")
    url = f"{base}/{media_id}?phone_number_id={urllib.request.quote(phone_number_id, safe='')}"
    headers = {
        "Accept": "application/json",
        "User-Agent": "hermes-kapso-bridge/1.0",
        "X-API-Key": api_key,
    }

    def _get() -> str:
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Kapso media URL HTTP {e.code}: {detail}") from e
        obj = json.loads(raw)
        download_url = obj.get("download_url") or obj.get("url")
        if not isinstance(download_url, str) or not download_url.strip():
            raise RuntimeError(f"Kapso media URL response missing download_url: {raw[:500]}")
        return download_url.strip()

    return await asyncio.to_thread(_get)


async def kapso_download_media_bytes(download_url: str) -> bytes:
    def _get() -> bytes:
        req = urllib.request.Request(
            download_url,
            method="GET",
            headers={"User-Agent": "hermes-kapso-bridge/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120.0) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Kapso media download HTTP {e.code}: {detail}") from e

    return await asyncio.to_thread(_get)


def _build_multipart_form(
    *,
    fields: dict[str, str],
    file_field: str,
    filename: str,
    mime_type: str,
    file_bytes: bytes,
) -> tuple[bytes, str]:
    boundary = f"----KapsoWhisper{uuid.uuid4().hex}"
    parts: list[bytes] = []

    for name, value in fields.items():
        parts.append(f"--{boundary}\r\n".encode())
        parts.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        parts.append(value.encode("utf-8"))
        parts.append(b"\r\n")

    parts.append(f"--{boundary}\r\n".encode())
    parts.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'.encode()
    )
    parts.append(f"Content-Type: {mime_type}\r\n\r\n".encode())
    parts.append(file_bytes)
    parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())

    body = b"".join(parts)
    return body, f"multipart/form-data; boundary={boundary}"


async def transcribe_audio_whisper(
    audio_bytes: bytes,
    *,
    filename: str,
    mime_type: str,
) -> str:
    api_key = _env("WHISPER_API_KEY") or _env("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY/WHISPER_API_KEY unset")

    base = (_env("OPENAI_BASE_URL", "https://api.openai.com/v1") or "https://api.openai.com/v1").rstrip("/")
    model = _env("WHISPER_MODEL", "whisper-1") or "whisper-1"
    url = base + "/audio/transcriptions"

    def _post() -> str:
        body, content_type = _build_multipart_form(
            fields={"model": model},
            file_field="file",
            filename=filename,
            mime_type=mime_type,
            file_bytes=audio_bytes,
        )
        headers = {
            "Content-Type": content_type,
            "Authorization": f"Bearer {api_key}",
        }
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120.0) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Whisper HTTP {e.code}: {detail}") from e
        obj = json.loads(raw)
        text = obj.get("text")
        if not isinstance(text, str):
            raise RuntimeError(f"Whisper response missing text: {raw[:500]}")
        return text

    return await asyncio.to_thread(_post)


async def resolve_audio_to_text(
    *,
    evt: dict[str, Any],
    api_key: str,
    phone_number_id: str,
) -> str | None:
    _, user_text, meta = extract_inbound_user_text(evt)
    if user_text:
        return user_text

    media_id = meta.get("media_id")
    if not media_id:
        LOGGER.warning("Audio without Kapso transcript or media_id — cannot transcribe")
        return None

    msg = evt.get("message") if isinstance(evt.get("message"), dict) else {}
    kap = msg.get("kapso") if isinstance(msg.get("kapso"), dict) else {}
    media_data = kap.get("media_data") if isinstance(kap.get("media_data"), dict) else {}
    filename = media_data.get("filename") if isinstance(media_data.get("filename"), str) else "voice.ogg"
    mime_type = media_data.get("content_type") if isinstance(media_data.get("content_type"), str) else "audio/ogg"

    try:
        download_url = await kapso_get_media_download_url(
            api_key=api_key,
            media_id=str(media_id),
            phone_number_id=phone_number_id,
        )
        audio_bytes = await kapso_download_media_bytes(download_url)
    except Exception:
        LOGGER.exception("Kapso media download failed media_id=%s", media_id)
        return None

    try:
        text = await transcribe_audio_whisper(audio_bytes, filename=filename, mime_type=mime_type)
        stripped = text.strip()
        return stripped or None
    except Exception:
        LOGGER.exception("Whisper transcription failed media_id=%s", media_id)
        return None


class IdempotencyCache:
    def __init__(self, *, max_entries: int = 10_000) -> None:
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._max = max_entries

    def first_time(self, key: str | None) -> bool:
        if not key:
            return True
        if key in self._seen:
            self._seen.move_to_end(key)
            return False
        self._seen[key] = None
        while len(self._seen) > self._max:
            self._seen.popitem(last=False)
        return True


def run_aiohttp() -> None:
    import aiohttp.web

    webhook_secret = _env("KAPSO_WEBHOOK_SECRET") or ""
    kapso_api_key = _env("KAPSO_API_KEY") or ""
    hermes_key = _env("HERMES_API_KEY") or _env("API_SERVER_KEY") or ""
    hermes_base = _env("HERMES_API_BASE", "http://127.0.0.1:8642") or ""
    model = _env("HERMES_MODEL_NAME") or _env("API_SERVER_MODEL_NAME") or "hermes-agent"
    default_phone_number_id = _env("KAPSO_PHONE_NUMBER_ID")

    route_path = (_env("KAPSO_WEBHOOK_ROUTE", "/webhooks/whatsapp") or "/webhooks/whatsapp").rstrip("/") or "/"

    if not webhook_secret:
        LOGGER.warning("KAPSO_WEBHOOK_SECRET is unset — signature verification will fail")

    ids = IdempotencyCache()

    async def health(_request: aiohttp.web.Request) -> aiohttp.web.Response:
        return aiohttp.web.json_response({"status": "ok", "route": route_path})

    async def webhook(request: aiohttp.web.Request) -> aiohttp.web.StreamResponse:
        raw = await request.read()
        sig = request.headers.get("X-Webhook-Signature") or request.headers.get("x-webhook-signature")

        if not verify_hmac_sha256(webhook_secret, raw, sig):
            LOGGER.warning("Invalid or missing webhook HMAC")
            return aiohttp.web.Response(status=401, text="invalid signature")

        idem_key = request.headers.get("X-Idempotency-Key") or request.headers.get("x-idempotency-key")
        header_event = request.headers.get("X-Webhook-Event") or request.headers.get("x-webhook-event")

        if not ids.first_time(idem_key):
            return aiohttp.web.Response(status=200, text="OK")

        try:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        except json.JSONDecodeError:
            LOGGER.exception("Non-JSON body")
            return aiohttp.web.Response(status=400, text="bad json")

        async def process_events() -> None:
            kap_key = kapso_api_key
            hk = hermes_key
            pn_default = default_phone_number_id
            md = model
            hb = hermes_base

            for evt_name, data in _normalize_events(payload):
                effective_event = evt_name or header_event
                if isinstance(data, dict) and isinstance(data.get("_webhook_event"), str):
                    effective_event = effective_event or data["_webhook_event"]

                combined = dict(data)
                combined["_webhook_event"] = effective_event

                if effective_event != "whatsapp.message.received":
                    LOGGER.debug("Ignoring event=%s", effective_event)
                    continue

                routing, user_text, inbound = extract_inbound_user_text(combined)
                if not routing:
                    continue

                phone_number_id = str(
                    combined.get("phone_number_id")
                    or (combined.get("conversation") or {}).get("phone_number_id")
                    or pn_default
                    or ""
                ).strip()

                recipient = inbound.get("recipient") or ""
                if not recipient:
                    mobj = combined.get("message") if isinstance(combined.get("message"), dict) else {}
                    mf = mobj.get("from") if mobj else None
                    if mf is not None:
                        recipient = str(mf).strip()

                if not kap_key or not phone_number_id or not recipient:
                    LOGGER.error(
                        "Missing Kapso send config kapso_api_key=%s phone_number_id=%s recipient=%s",
                        bool(kap_key),
                        phone_number_id,
                        bool(recipient),
                    )
                    continue

                msg_type = inbound.get("msg_type")
                mobj = combined.get("message") if isinstance(combined.get("message"), dict) else {}

                # Show typing indicator while Hermes processes the message.
                inbound_msg_id = mobj.get("id") if mobj else None
                if inbound_msg_id:
                    try:
                        await kapso_send_typing(
                            api_key=kap_key,
                            phone_number_id=phone_number_id,
                            message_id=str(inbound_msg_id),
                        )
                    except Exception:
                        LOGGER.warning("Typing indicator failed (non-fatal), continuing")

                if not user_text and msg_type == "audio":
                    user_text = await resolve_audio_to_text(
                        evt=combined,
                        api_key=kap_key,
                        phone_number_id=phone_number_id,
                    ) or ""

                if not user_text:
                    if msg_type == "audio":
                        fail_msg = (
                            _env(
                                "KAPSO_VOICE_TRANSCRIBE_FAILED_MESSAGE",
                                "I couldn't understand that voice note. Try again or send text.",
                            )
                            or "I couldn't understand that voice note. Try again or send text."
                        ).strip()
                        LOGGER.warning(
                            "Voice note transcription failed media_id=%s recipient=%s",
                            inbound.get("media_id"),
                            recipient,
                        )
                        try:
                            await kapso_send_text(
                                api_key=kap_key,
                                phone_number_id=phone_number_id,
                                to_e164_digits=recipient,
                                text=fail_msg,
                            )
                        except Exception:
                            LOGGER.exception("Kapso send failed (transcribe error) recipient=%s", recipient)
                    continue

                if msg_type == "audio" and _voice_note_prefix_enabled():
                    user_text = f"[Voice note] {user_text}"

                from kapso_whatsapp.email_bridge import (
                    augment_for_hermes as email_augment_for_hermes,
                    classify_email_message,
                    direct_approve_reply,
                    direct_edit_reply,
                    email_conversation_suffix,
                    email_instructions,
                    fetch_inbox_json,
                    parse_approve,
                    parse_edit,
                )
                from kapso_whatsapp.workout_bridge import (
                    augment_for_hermes as workout_augment_for_hermes,
                    classify_workout_message,
                    direct_sheet_reply,
                    workout_conversation_suffix,
                    workout_instructions,
                )

                direct_reply: str | None = None
                hermes_input = user_text
                extra_instructions: str | None = None
                workout_kind: str | None = None
                email_kind: str | None = None

                approve_id = parse_approve(user_text)
                if approve_id:
                    direct_reply = await direct_approve_reply(approve_id)
                    LOGGER.info("Email approve draft_id=%s", approve_id)
                else:
                    edit = parse_edit(user_text)
                    if edit:
                        draft_id, new_body = edit
                        direct_reply = await direct_edit_reply(draft_id, new_body)
                        LOGGER.info("Email edit draft_id=%s", draft_id)
                    else:
                        workout_kind = classify_workout_message(user_text)
                        if not workout_kind:
                            email_kind = classify_email_message(user_text)

                        if workout_kind:
                            hermes_input, direct_reply = workout_augment_for_hermes(
                                user_text, workout_kind
                            )
                            extra_instructions = workout_instructions(workout_kind)
                            if workout_kind in ("plan", "history") and direct_reply is None:
                                direct_reply = await direct_sheet_reply(workout_kind)
                            LOGGER.info(
                                "Workout message kind=%s direct=%s text=%r",
                                workout_kind,
                                bool(direct_reply),
                                user_text[:120],
                            )
                        elif email_kind:
                            inbox_data = None
                            if email_kind == "inbox":
                                inbox_data = await fetch_inbox_json(days=1)
                                if inbox_data and inbox_data.get("error"):
                                    direct_reply = (
                                        "Couldn't read Gmail — OAuth may be missing on the server. "
                                        "Sync google_token.json to Fly."
                                    )
                                    inbox_data = None
                            hermes_input = email_augment_for_hermes(
                                user_text, email_kind, inbox_data
                            )
                            extra_instructions = email_instructions(email_kind)
                            LOGGER.info(
                                "Email message kind=%s inbox_count=%s text=%r",
                                email_kind,
                                (inbox_data or {}).get("count") if inbox_data else None,
                                user_text[:120],
                            )

                suffix = workout_conversation_suffix(workout_kind) or email_conversation_suffix(
                    email_kind
                )
                conversation = stable_conversation_name(routing + suffix)

                base_instructions = (
                    "WhatsApp channel. Be concise.\n"
                    "Workout/training: skill_view('workout-log') + log_workout.py — never guess sheet data.\n"
                    "Email: skill_view('email-inbox') — NEVER gmail send/reply; drafts only until user approves."
                )
                merged_instructions = (
                    f"{base_instructions}\n\n{extra_instructions}"
                    if extra_instructions
                    else base_instructions
                )

                if direct_reply:
                    reply = direct_reply
                else:
                    try:
                        reply = await hermes_complete_responses(
                            base=hb,
                            api_key=hk,
                            model=md,
                            user_text=hermes_input,
                            conversation=conversation,
                            instructions=merged_instructions,
                        )
                    except Exception:
                        LOGGER.exception("Hermes /v1/responses failed conversation=%s", conversation)
                        continue

                msg_out = reply or _env("KAPSO_EMPTY_REPLY_MESSAGE", "").strip()
                if not msg_out:
                    msg_out = "…"

                try:
                    await kapso_send_text(
                        api_key=kap_key,
                        phone_number_id=phone_number_id,
                        to_e164_digits=recipient,
                        text=msg_out,
                    )
                except Exception:
                    LOGGER.exception("Kapso send failed recipient=%s", recipient)

            return

        asyncio.create_task(process_events())
        return aiohttp.web.Response(status=200, text="OK")

    app = aiohttp.web.Application(client_max_size=10 * 1024 * 1024)
    app.router.add_get("/health", health)
    app.router.add_post(route_path, webhook)

    host = _env("KAPSO_BIND_HOST", "0.0.0.0") or "0.0.0.0"
    port_raw = _env("KAPSO_BIND_PORT") or _env("PORT") or "8080"
    port = int(port_raw)

    LOGGER.info(
        "Kapso webhook listening on http://%s:%s POST %s (Hermes=%s)",
        host,
        port,
        route_path,
        hermes_base,
    )
    aiohttp.web.run_app(app, host=host, port=port, access_log=None)


def configure_logging() -> None:
    level = (_env("LOG_LEVEL", "INFO") or "INFO").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
