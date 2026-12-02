from __future__ import annotations

import sys
import unittest
from pathlib import Path

from clipper import bot, rules


class BotSmokeTest(unittest.TestCase):
    def setUp(self):
        self.calls: list[tuple[str, dict]] = []
        self.old_api = bot.api
        self.old_allowed = bot.ALLOWED
        self.old_token = bot.TOKEN
        self.old_is_authorized = bot.auth.is_authorized
        bot.TOKEN = "test:token"
        bot.ALLOWED = set()
        bot.auth.is_authorized = lambda chat_id: True
        bot.api = lambda method, **params: self.calls.append((method, params)) or []
        while not bot.JOBS.empty():
            bot.JOBS.get_nowait()

    def tearDown(self):
        bot.api = self.old_api
        bot.ALLOWED = self.old_allowed
        bot.TOKEN = self.old_token
        bot.auth.is_authorized = self.old_is_authorized

    def message(self, text: str, chat_id: int = 42) -> None:
        bot.handle_message({"chat": {"id": chat_id}, "text": text})

    def texts(self) -> str:
        return "\n".join(
            str(params.get("text", "")) for method, params in self.calls if method == "sendMessage"
        )

    def test_start_and_help(self):
        self.message("/start")
        self.assertIn("/batch", self.texts())

    def test_rules_table_and_detail(self):
        self.message("/rules")
        text = self.texts()
        self.assertIn("Mellstroy", text)
        self.assertIn("Дрейк", text)
        self.calls.clear()
        self.message("/rules Дрейк")
        self.assertIn("5000₽", self.texts())

    def test_caption(self):
        self.message("/caption Дрейк")
        self.assertIn("twitch: drakeoffc", self.texts())

    def test_clip_queues_job(self):
        self.message("/clip https://clips.twitch.tv/Abc")
        self.assertEqual(bot.JOBS.qsize(), 1)
        self.assertEqual(bot.JOBS.get_nowait()[2], "https://clips.twitch.tv/Abc")

    def test_batch_queues_job(self):
        self.message("/batch twitch xqc 3")
        self.assertEqual(bot.JOBS.qsize(), 1)
        self.assertEqual(bot.JOBS.get_nowait()[2], ("twitch", "xqc", 3))

    def test_access_denied(self):
        bot.ALLOWED = {7}
        self.message("/start", chat_id=42)
        self.assertIn("Доступ закрыт", self.texts())
        self.assertIn("42", self.texts())

    def test_callback_approve(self):
        old_move = bot.move_clip
        moved: list[tuple[int, str]] = []
        bot.move_clip = lambda clip_id, status: moved.append((clip_id, status)) or "ok"
        try:
            bot.on_callback(
                {
                    "id": "cb1",
                    "data": "ok:17",
                    "message": {"message_id": 9, "chat": {"id": 42}},
                }
            )
        finally:
            bot.move_clip = old_move
        self.assertEqual(moved, [(17, "approved")])
        methods = [m for m, _ in self.calls]
        self.assertIn("answerCallbackQuery", methods)
        self.assertIn("editMessageReplyMarkup", methods)

    def test_approve_writes_description(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            old_db, old_out = bot.DB_PATH, bot.OUT
            bot.DB_PATH = Path(tmp) / "bot.db"
            bot.OUT = Path(tmp)
            try:
                bot.init_db()
                video = Path(tmp) / "v.mp4"
                video.write_bytes(b"fake")
                with bot.db_session() as conn:
                    conn.execute(
                        "insert into clips(chat_id, source, path, title, payout_name, status, created_at) "
                        "values (1,?,?,?,?,?,?)",
                        ("", str(video), "test", "Дрейк", "pending", "now"),
                    )
                dest = bot.move_clip(1, "approved")
                self.assertIsNotNone(dest)
                description = Path(dest).with_suffix(".description.txt")
                self.assertTrue(description.exists())
                text = description.read_text(encoding="utf-8")
                self.assertIn("twitch: drakeoffc", text)
                self.assertNotIn("Правила выплаты", text)
                self.assertNotIn("Источник правил", text)
            finally:
                bot.DB_PATH, bot.OUT = old_db, old_out

    def test_rules_caption_mapping(self):
        entry = rules.by_login("kussia88")
        self.assertIsNotNone(entry)
        self.assertEqual(rules.caption_for(entry), "twitch: kussia88 #Kussia88")
        self.assertIn("4444₽", rules.tier_text(rules.by_name("Kussia")))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
