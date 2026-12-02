from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from clipper import chat, opencode_bridge as bridge


class FakeResult:
    def __init__(self, payload: dict, code: int = 0):
        self.stdout = json.dumps(payload, ensure_ascii=False)
        self.stderr = ""
        self.returncode = code


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db, self.old_inbox = bridge.DB_PATH, chat.INBOX
        self.old_run = bridge.subprocess.run
        self.old_cli = os.environ.get(bridge.CLI_ENV)
        bridge.DB_PATH = Path(self.tmp.name) / "bot.db"
        chat.INBOX = Path(self.tmp.name) / "inbox.jsonl"
        bridge.init_db()
        chat.init_db()
        os.environ[bridge.CLI_ENV] = sys.executable

        self.calls: list[list[str]] = []

        def fake_run(args, **kwargs):
            self.calls.append(args)
            joined = " ".join(args)
            if "prompt" in joined:
                return FakeResult({"data": {"id": "msg_user1"}})
            if "/api/session" in joined and args[2] == "POST" and joined.count("/api/session") == 1:
                return FakeResult({"data": {"id": "ses_test123"}})
            if "/message" in joined:
                return FakeResult({"data": [{
                    "id": "msg_assistant1",
                    "type": "assistant",
                    "time": {"created": 2000},
                    "finish": "stop",
                    "content": [{"type": "text", "text": "Привет из OpenCode"}],
                }]})
            if args[2] == "GET":
                return FakeResult({"data": []})
            return FakeResult({"data": {}})

        bridge.subprocess.run = fake_run

    def tearDown(self):
        bridge.DB_PATH, chat.INBOX = self.old_db, self.old_inbox
        bridge.subprocess.run = self.old_run
        if self.old_cli is None:
            os.environ.pop(bridge.CLI_ENV, None)
        else:
            os.environ[bridge.CLI_ENV] = self.old_cli
        self.tmp.cleanup()

    def test_ensure_session_is_stable(self):
        first = bridge.ensure_session(42)
        second = bridge.ensure_session(42)
        self.assertEqual(first, second)
        self.assertEqual(first, "ses_test123")
        self.assertEqual(
            sum(1 for c in self.calls if len(c) > 3 and c[2] == "POST" and c[3] == "/api/session"),
            1,
        )

    def test_send_and_read_reply(self):
        message_id = bridge.send(42, "Привет")
        self.assertEqual(message_id, "msg_user1")
        replies = bridge.new_replies(42)
        self.assertEqual(len(replies), 1)
        self.assertEqual(replies[0]["text"], "Привет из OpenCode")
        bridge.mark_seen(42, replies[0]["ts"])
        self.assertEqual(bridge.new_replies(42), [])

    def test_forward_flag_prevents_duplicates(self):
        message_id = chat.append(42, "Сообщение", "tester")
        self.assertEqual(len(chat.pending()), 1)
        chat.mark_forwarded(message_id)
        self.assertTrue(chat.pending()[0].get("forwarded"))
        self.assertFalse(chat.mark_forwarded(999))

    def test_available(self):
        self.assertTrue(bridge.available())


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
