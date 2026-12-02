from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from clipper import bot, chat


class ChatBridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db, self.old_inbox = chat.DB_PATH, chat.INBOX
        self.old_api, self.old_token = bot.api, bot.TOKEN
        self.old_auth = bot.auth.is_authorized
        chat.DB_PATH = Path(self.tmp.name) / "bot.db"
        chat.INBOX = Path(self.tmp.name) / "inbox.jsonl"
        chat.init_db()
        bot.TOKEN = "test:token"
        bot.auth.is_authorized = lambda chat_id: True
        self.calls: list[tuple[str, dict]] = []
        bot.api = lambda method, **params: self.calls.append((method, params)) or []
        while not bot.JOBS.empty():
            bot.JOBS.get_nowait()

    def tearDown(self):
        chat.DB_PATH, chat.INBOX = self.old_db, self.old_inbox
        bot.api, bot.TOKEN = self.old_api, self.old_token
        bot.auth.is_authorized = self.old_auth
        self.tmp.cleanup()

    def message(self, text: str, chat_id: int = 42, username: str = "tester") -> None:
        bot.handle_message(
            {"chat": {"id": chat_id}, "text": text, "from": {"username": username}}
        )

    def texts(self) -> str:
        return "\n".join(
            str(p.get("text", "")) for m, p in self.calls if m == "sendMessage"
        )

    def test_toggle(self):
        self.assertFalse(chat.is_active(42))
        self.message("/chat")
        self.assertTrue(chat.is_active(42))
        self.assertIn("включён", self.texts())
        self.calls.clear()
        self.message("/stopchat")
        self.assertFalse(chat.is_active(42))
        self.assertIn("выключен", self.texts())

    def test_forward_and_mark(self):
        self.message("/chat")
        self.calls.clear()
        self.message("Привет, агент! Это тест.")
        pending = chat.pending()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["text"], "Привет, агент! Это тест.")
        self.assertEqual(pending[0]["chat_id"], 42)
        self.assertEqual(pending[0]["username"], "tester")
        self.assertIn("Принял", self.texts())

        self.assertTrue(chat.mark_replied(pending[0]["id"]))
        self.assertEqual(chat.pending(), [])

    def test_no_forward_when_disabled(self):
        self.message("Сообщение без чата")
        self.assertEqual(chat.pending(), [])
        self.assertIn("/batch", self.texts())

    def test_multiple_messages_get_incrementing_ids(self):
        self.message("/chat")
        for text in ("раз", "два", "три"):
            self.message(text)
        ids = [r["id"] for r in chat.pending()]
        self.assertEqual(ids, [1, 2, 3])

    def test_persists(self):
        chat.enable(77)
        chat.init_db()  # simulates restart
        self.assertTrue(chat.is_active(77))
        self.assertIn(77, chat.active_chats())


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
