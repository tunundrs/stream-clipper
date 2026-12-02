from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from clipper import accounts, uploader


class UploaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_acc, self.old_state = accounts.ACCOUNTS_PATH, accounts.STATE_PATH
        accounts.ACCOUNTS_PATH = Path(self.tmp.name) / "accounts.json"
        accounts.STATE_PATH = Path(self.tmp.name) / "state.json"
        accounts.save({"profiles": [
            {"id":"d1","streamer":"Дрейк","platform":"youtube","login":"acc1","dedicated":True,"credential_ref":"K1"},
            {"id":"d2","streamer":"Дрейк","platform":"youtube","login":"acc2","dedicated":True,"credential_ref":"K2"},
            {"id":"z1","streamer":"Zloy","platform":"tiktok","login":"zoy","dedicated":True,"credential_ref":"K3"},
        ]})

    def tearDown(self):
        accounts.ACCOUNTS_PATH, accounts.STATE_PATH = self.old_acc, self.old_state
        self.tmp.cleanup()

    def test_round_robin_and_dedicated(self):
        first = accounts.pick("Дрейк", "youtube")
        second = accounts.pick("Дрейк", "youtube")
        self.assertEqual(first["login"], "acc1")
        self.assertEqual(second["login"], "acc2")
        self.assertEqual(accounts.pick("Дрейк", "youtube")["login"], "acc1")
        self.assertEqual(accounts.pick("Zloy", "tiktok")["login"], "zoy")
        self.assertIsNone(accounts.pick("Дрейк", "tiktok"))

    def test_credential_from_env(self):
        import os
        os.environ["K1"] = "secret-value"
        try:
            profile = accounts.for_streamer("Дрейк", "youtube")[0]
            self.assertEqual(accounts.credential(profile), "secret-value")
        finally:
            os.environ.pop("K1", None)

    def test_upload_dry_run_and_local(self):
        package = Path(self.tmp.name) / "pkg"
        package.mkdir()
        (package / "meta.json").write_text(
            json.dumps({"streamer":"Дрейк","caption":"twitch: drakeoffc","tags":["#дрейк"]}),
            encoding="utf-8",
        )
        video = package / "video.mp4"
        video.write_bytes(b"fake")
        dry = uploader.upload(package, "dry-run")
        self.assertTrue(dry["ok"])
        self.assertTrue(dry["dry"])
        local = uploader.upload(package, "local")
        self.assertTrue(local["ok"])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
