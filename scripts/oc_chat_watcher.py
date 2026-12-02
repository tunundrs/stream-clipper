from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clipper import chat, opencode_bridge as bridge  # noqa: E402

NOTICE = (
    "Модель OpenCode сейчас недоступна (лимит/баланс закончился). "
    "Сообщение сохранено в inbox — отвечу, когда лимит восстановится "
    "или вручную."
)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("[oc-chat] watcher started", flush=True)
    while True:
        try:
            if not bridge.available():
                print("[oc-chat] OpenCode API unavailable", flush=True)
                time.sleep(30)
                continue

            for chat_id in chat.active_chats():
                try:
                    bridge.ensure_session(chat_id, os.environ.get("OPENCODE_MODEL"))

                    for record in chat.pending():
                        if record.get("forwarded") or int(record.get("chat_id", -1)) != int(chat_id):
                            continue
                        bridge.send(chat_id, record["text"])
                        chat.mark_forwarded(record["id"])
                        print(f"[oc-chat] forwarded #{record['id']} from {chat_id}", flush=True)

                    if bridge.quota_problem(chat_id):
                        chat.send(chat_id, NOTICE)
                        print(f"[oc-chat] quota notice -> {chat_id}", flush=True)

                    for reply in bridge.new_replies(chat_id):
                        chat.send(chat_id, "🤖 " + reply["text"])
                        bridge.mark_seen(chat_id, reply["ts"])
                        oldest = chat.oldest_pending_for(chat_id)
                        if oldest:
                            chat.mark_replied(oldest["id"])
                        print(f"[oc-chat] reply -> {chat_id}", flush=True)
                except Exception as exc:
                    print(f"[oc-chat] chat {chat_id}: {type(exc).__name__}: {exc}", flush=True)
        except Exception as exc:
            print(f"[oc-chat] loop: {type(exc).__name__}: {exc}", flush=True)
        time.sleep(10)


if __name__ == "__main__":
    raise SystemExit(main())
