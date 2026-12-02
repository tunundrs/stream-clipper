from __future__ import annotations

import sys
import unittest

from clipper import llm_score


class LlmScoreTest(unittest.TestCase):
    def setUp(self):
        self.old_configured = llm_score.configured
        self.old_chat = llm_score.chat

    def tearDown(self):
        llm_score.configured = self.old_configured
        llm_score.chat = self.old_chat

    def test_parse_scores_from_fenced_json(self):
        parsed = llm_score._parse_scores(
            '```json\n[{"index": 2, "score": 9.1}, {"index": 0, "score": 3}]\n```'
        )
        self.assertEqual(parsed, {2: 9.1, 0: 3.0})

    def test_rerank_selects_top_scored(self):
        llm_score.configured = lambda: True
        llm_score.chat = lambda *a, **k: '[{"index":2,"score":9},{"index":0,"score":8},{"index":1,"score":1}]'
        windows = [(1.0, 10.0, 5.0), (12.0, 20.0, 4.0), (25.0, 35.0, 3.0)]
        words = [(2.0, 3.0, "смех"), (26.0, 27.0, "орёт")]
        result = llm_score.rerank(windows, words, top_n=2)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0][0], 1.0)
        self.assertEqual(result[1][0], 25.0)

    def test_fallback_without_key(self):
        llm_score.configured = lambda: False
        windows = [(1.0, 10.0, 5.0), (12.0, 20.0, 4.0)]
        self.assertEqual(llm_score.rerank(windows, [], top_n=1), windows)

    def test_fallback_on_bad_response(self):
        llm_score.configured = lambda: True
        llm_score.chat = lambda *a, **k: "not json at all"
        windows = [(1.0, 10.0, 5.0), (12.0, 20.0, 4.0)]
        self.assertEqual(llm_score.rerank(windows, [], top_n=1), windows)

    def test_correct_cues(self):
        from clipper import transcribe

        cues = [(1.0, 2.0, "ПРИВИТ МИР"), (3.0, 4.0, "КАК ДЕЛА")]
        llm_score.configured = lambda: True
        llm_score.chat = lambda *a, **k: '["ПРИВЕТ МИР", "КАК ДЕЛА"]'
        fixed = transcribe.correct_cues(cues)
        self.assertEqual([c[2] for c in fixed], ["ПРИВЕТ МИР", "КАК ДЕЛА"])
        self.assertEqual([c[0] for c in fixed], [1.0, 3.0])

        llm_score.configured = lambda: False
        self.assertEqual(transcribe.correct_cues(cues), cues)

    def test_cloudflare_worker_provider(self):
        import os

        old = {k: os.environ.get(k) for k in ("LLM_PROVIDER", "LLM_ENDPOINT", "LLM_API_KEY")}
        old_post = llm_score.requests.post
        os.environ["LLM_PROVIDER"] = "cloudflare_worker"
        os.environ["LLM_ENDPOINT"] = "https://example.workers.dev"
        os.environ.pop("LLM_API_KEY", None)

        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {"text": '[{"index":0,"score":7}]'}

        calls = []

        def fake_post(url, **kwargs):
            calls.append((url, kwargs))
            return Response()

        llm_score.requests.post = fake_post
        try:
            self.assertTrue(llm_score.configured())
            answer = llm_score.chat([{"role": "user", "content": "привет"}])
            self.assertEqual(answer, '[{"index":0,"score":7}]')
            self.assertEqual(calls[0][0], "https://example.workers.dev/chat")
        finally:
            llm_score.requests.post = old_post
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
