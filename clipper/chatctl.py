from __future__ import annotations

import argparse
import json
import sys

from . import auth, chat


def _find(message_id: int) -> dict | None:
    for record in chat._read():
        if int(record.get("id", -1)) == int(message_id):
            return record
    return None


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="clipper.chatctl",
        description="Мост между агентом и Telegram-чатом",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="активные чаты и количество непрочитанных")

    inbox = sub.add_parser("inbox", help="показать непрочитанные сообщения")
    inbox.add_argument("--all", action="store_true", help="включая отвеченные")
    inbox.add_argument("--json", action="store_true")

    send = sub.add_parser("send", help="отправить сообщение в чат")
    send.add_argument("chat_id", type=int)
    send.add_argument("text")

    reply = sub.add_parser("reply", help="ответить на сообщение из inbox")
    reply.add_argument("message_id", type=int)
    reply.add_argument("text")

    for name in ("enable", "disable"):
        cmd = sub.add_parser(name, help=f"{name} режим чата")
        cmd.add_argument("chat_id", type=int)

    args = parser.parse_args(argv)

    if args.command == "status":
        active = chat.active_chats()
        print(f"активные чаты: {active or 'нет'}")
        print(f"непрочитанные: {len(chat.pending())}")
        print(f"inbox: {chat.INBOX}")
    elif args.command == "inbox":
        records = chat._read() if args.all else chat.pending()
        if args.json:
            print(json.dumps(records, ensure_ascii=False, indent=2))
        elif not records:
            print("Сообщений нет.")
        else:
            for record in records:
                flag = "✓" if record.get("replied") else "•"
                print(
                    f"[{flag} #{record['id']}] chat {record['chat_id']} "
                    f"@{record.get('username') or '?'} {record['ts']}\n"
                    f"  {record['text']}"
                )
    elif args.command == "send":
        ok = chat.send(args.chat_id, args.text)
        print("отправлено" if ok else "ОШИБКА отправки")
        return 0 if ok else 1
    elif args.command == "reply":
        record = _find(args.message_id)
        if not record:
            print(f"Сообщение #{args.message_id} не найдено", file=sys.stderr)
            return 1
        if not chat.send(record["chat_id"], args.text):
            print("ОШИБКА отправки", file=sys.stderr)
            return 1
        chat.mark_replied(args.message_id)
        print(f"ответ на #{args.message_id} отправлен")
    elif args.command == "enable":
        chat.enable(args.chat_id)
        print(f"чат {args.chat_id} включён")
    elif args.command == "disable":
        chat.disable(args.chat_id)
        print(f"чат {args.chat_id} выключен")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
