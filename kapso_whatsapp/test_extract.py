"""Unit tests for inbound message extraction (Kapso webhook payloads)."""

from __future__ import annotations

import unittest

from kapso_whatsapp.server import (
    _kapso_audio_transcript,
    _parse_transcript_from_kapso_content,
    extract_inbound_user_text,
)

KAPSO_AUDIO_EVENT = {
    "message": {
        "id": "wamid.790",
        "timestamp": "1730093100",
        "type": "audio",
        "from": "16315551181",
        "audio": {"id": "media_id_456"},
        "kapso": {
            "direction": "inbound",
            "status": "received",
            "processing_status": "pending",
            "origin": "cloud_api",
            "has_media": True,
            "content": (
                "[Audio attached] (voice.ogg) [Size: 50 KB | Type: audio/ogg] "
                "URL: https://api.kapso.ai/media/...\n"
                "Transcript: Hello, I need help with my order"
            ),
            "transcript": {"text": "Hello, I need help with my order"},
            "media_data": {
                "filename": "voice.ogg",
                "content_type": "audio/ogg",
            },
        },
    },
    "conversation": {
        "id": "conv_123",
        "phone_number": "16315551181",
        "phone_number_id": "123456789012345",
    },
    "phone_number_id": "123456789012345",
}


class TestExtractInboundUserText(unittest.TestCase):
    def test_audio_kapso_transcript(self) -> None:
        routing, text, meta = extract_inbound_user_text(KAPSO_AUDIO_EVENT)
        self.assertEqual(routing, "conv_123")
        self.assertEqual(text, "Hello, I need help with my order")
        self.assertEqual(meta["msg_type"], "audio")
        self.assertEqual(meta["media_id"], "media_id_456")
        self.assertEqual(meta["recipient"], "16315551181")

    def test_audio_transcript_from_content_only(self) -> None:
        evt = {
            **KAPSO_AUDIO_EVENT,
            "message": {
                **KAPSO_AUDIO_EVENT["message"],
                "kapso": {
                    **KAPSO_AUDIO_EVENT["message"]["kapso"],
                    "transcript": {},
                    "content": "voice note\nTranscript: Parsed from content field",
                },
            },
        }
        routing, text, meta = extract_inbound_user_text(evt)
        self.assertEqual(routing, "conv_123")
        self.assertEqual(text, "Parsed from content field")
        self.assertEqual(meta["media_id"], "media_id_456")

    def test_audio_empty_transcript_keeps_media_id(self) -> None:
        evt = {
            **KAPSO_AUDIO_EVENT,
            "message": {
                **KAPSO_AUDIO_EVENT["message"],
                "kapso": {
                    **KAPSO_AUDIO_EVENT["message"]["kapso"],
                    "transcript": {},
                    "content": "[Audio attached] (voice.ogg)",
                },
            },
        }
        routing, text, meta = extract_inbound_user_text(evt)
        self.assertEqual(routing, "conv_123")
        self.assertEqual(text, "")
        self.assertEqual(meta["media_id"], "media_id_456")

    def test_text_message(self) -> None:
        evt = {
            "message": {
                "id": "wamid.123",
                "type": "text",
                "from": "16315551181",
                "text": {"body": "Hello"},
                "kapso": {"direction": "inbound", "content": "Hello"},
            },
            "conversation": {"id": "conv_123"},
        }
        routing, text, meta = extract_inbound_user_text(evt)
        self.assertEqual(routing, "conv_123")
        self.assertEqual(text, "Hello")
        self.assertEqual(meta["msg_type"], "text")

    def test_outbound_skipped(self) -> None:
        evt = {
            "message": {
                "type": "text",
                "from": "16315551181",
                "text": {"body": "Hi"},
                "kapso": {"direction": "outbound"},
            },
            "conversation": {"id": "conv_123"},
        }
        routing, text, meta = extract_inbound_user_text(evt)
        self.assertIsNone(routing)
        self.assertEqual(text, "")

    def test_unsupported_type_skipped(self) -> None:
        evt = {
            "message": {
                "type": "image",
                "from": "16315551181",
                "kapso": {"direction": "inbound"},
            },
            "conversation": {"id": "conv_123"},
        }
        routing, text, meta = extract_inbound_user_text(evt)
        self.assertIsNone(routing)
        self.assertEqual(text, "")


class TestTranscriptHelpers(unittest.TestCase):
    def test_parse_transcript_from_content(self) -> None:
        content = "prefix\nTranscript: Need help with billing"
        self.assertEqual(_parse_transcript_from_kapso_content(content), "Need help with billing")

    def test_kapso_audio_transcript_priority(self) -> None:
        kap = {
            "transcript": {"text": "from transcript object"},
            "content": "Transcript: from content",
        }
        self.assertEqual(_kapso_audio_transcript(kap), "from transcript object")


if __name__ == "__main__":
    unittest.main()
