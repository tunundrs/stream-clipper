from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from clipper import auth, bot

PASSWORD = "YgadayTestOnly123"


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_sec, self.old_db = auth.SECURITY_PATH, auth.DB_PATH
        self.old_api, self.old_token, self.old_allowed = bot.api, bot.TOKEN, bot.ALLOWED
        auth.SECURITY_PATH = Path(self.tmp.name) / "sec.json"
        auth.DB_PATH = Path(self.tmp.name) / "auth.db"
        auth.SECURITY_PATH.write_text(
            json.dumps(auth.make_record(PASSWORD), ensure_ascii=False), encoding="utf-8"
        )
        auth.init_db()
        bot.TOKEN = "test:token"
        bot.ALLOWED = set()
        self.calls: list[tuple[str, dict]] = []
        bot.api = lambda method, **params: self.calls.append((method, params)) or []

    def tearDown(self):
        auth.SECURITY_PATH, auth.DB_PATH = self.old_sec, self.old_db
        bot.api, bot.TOKEN, bot.ALLOWED = self.old_api, self.old_token, self.old_allowed
        self.tmp.cleanup()

    def message(self, text: str, chat_id: int = 42) -> None:
        bot.handle_message({"chat": {"id": chat_id}, "text": text})

    def texts(self) -> str:
        return "\n".join(
            str(p.get("text", "")) for m, p in self.calls if m == "sendMessage"
        )

    def test_prefix_gate(self):
        self.assertTrue(auth.check(PASSWORD))
        self.assertFalse(auth.check("ygaday" + PASSWORD[6:]))
        self.assertFalse(auth.check("Ygadaywrong"))
        self.assertFalse(auth.check("/start"))
        self.assertFalse(auth.check(""))

    def test_silent_until_password(self):
        self.message("/start")
        self.assertEqual(self.calls, [])
        self.assertFalse(auth.is_authorized(42))

        self.message("Ygadaynope")
        self.assertEqual(self.calls, [])

        self.message(PASSWORD)
        self.assertIn("Пароль принят", self.texts())
        self.assertTrue(auth.is_authorized(42))

        self.calls.clear()
        self.message("/start")
        self.assertIn("/batch", self.texts())

    def test_logout_revokes(self):
        self.message(PASSWORD)
        self.calls.clear()
        self.message("/logout")
        self.assertIn("доступ отозван", self.texts().lower())
        self.assertFalse(auth.is_authorized(42))

        self.calls.clear()
        self.message("/start")
        self.assertEqual(self.calls, [])

    def test_callback_ignored_unauthorized(self):
        bot.on_callback(
            {"id": "cb1", "data": "ok:1", "message": {"chat": {"id": 99}, "message_id": 1}}
        )
        self.assertEqual(self.calls, [])

    def test_authorized_chat_survives_reload(self):
        auth.authorize(7)
        auth.init_db()  # simulates a restart
        self.assertTrue(auth.is_authorized(7))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
