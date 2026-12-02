from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from clipper import content_plan, publish, publish_queue, rules
from clipper.util import ROOT


class PublishingTest(unittest.TestCase):
    def test_content_plan(self):
        plan = content_plan.build(days=3, per_day=2)
        self.assertEqual(len(plan), 6)
        self.assertEqual(len({item["date"] for item in plan}), 3)
        self.assertTrue(all(item["streamer"] for item in plan))
        self.assertTrue(all(item["platform"] in content_plan.PLATFORMS for item in plan))
        self.assertTrue(all(item["caption"] for item in plan))

    def test_make_package(self):
        source = ROOT / "out" / "qa_source.mp4"
        if not source.exists():
            self.skipTest("no synthetic source video")
        with tempfile.TemporaryDirectory() as tmp:
            package = publish.make_package(source, rules.by_name("Дрейк"), Path(tmp))
            self.assertTrue((package / "video.mp4").exists())
            self.assertTrue((package / "description.txt").exists())
            self.assertTrue((package / "meta.json").exists())
            self.assertIn("twitch: drakeoffc", (package / "description.txt").read_text(encoding="utf-8"))
            self.assertEqual(
                (package / "meta.json").read_text(encoding="utf-8").count("streamer"), 1
            )

    def test_publish_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = publish_queue.QUEUE_PATH
            publish_queue.QUEUE_PATH = Path(tmp) / "queue.json"
            try:
                package = Path(tmp) / "streamer" / "clip"
                package.mkdir(parents=True)
                (package / "meta.json").write_text('{"streamer":"Дрейк","caption":"x"}', encoding="utf-8")
                item = publish_queue.add(package)
                self.assertEqual(item["status"], "ready")
                self.assertTrue(publish_queue.mark(item["id"], "posted"))
                self.assertEqual(publish_queue.load()[0]["status"], "posted")
                self.assertTrue(publish_queue.load()[0]["posted_at"])
            finally:
                publish_queue.QUEUE_PATH = old


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
