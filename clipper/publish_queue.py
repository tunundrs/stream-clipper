from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .util import ROOT

QUEUE_PATH = ROOT / "out" / "publish_queue.json"


def load() -> list[dict]:
    if not QUEUE_PATH.exists():
        return []
    try:
        return json.loads(QUEUE_PATH.read_text(encoding="utf-8")).get("items", [])
    except (OSError, ValueError):
        return []


def save(items: list[dict]) -> None:
    QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_PATH.write_text(
        json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def add(package_dir: Path) -> dict:
    package_dir = package_dir.resolve()
    meta_path = package_dir / "meta.json"
    meta = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            pass
    items = load()
    next_id = max((int(item.get("id", 0)) for item in items), default=0) + 1
    item = {
        "id": next_id,
        "path": str(package_dir),
        "streamer": meta.get("streamer", package_dir.parent.name),
        "caption": meta.get("caption", ""),
        "tags": meta.get("tags") or [],
        "submit": meta.get("submit", ""),
        "status": "ready",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted_at": "",
    }
    items.append(item)
    save(items)
    return item


def mark(item_id: int, status: str) -> bool:
    if status not in ("ready", "posted", "failed"):
        raise ValueError(f"unknown status: {status}")
    items = load()
    changed = False
    for item in items:
        if int(item.get("id", -1)) == int(item_id):
            item["status"] = status
            item["posted_at"] = (
                time.strftime("%Y-%m-%d %H:%M:%S") if status == "posted" else ""
            )
            changed = True
    if changed:
        save(items)
    return changed


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="clipper.publish_queue")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    add_cmd = sub.add_parser("add")
    add_cmd.add_argument("path", type=Path)
    mark_cmd = sub.add_parser("mark")
    mark_cmd.add_argument("id", type=int)
    mark_cmd.add_argument("status", choices=["ready", "posted", "failed"])
    args = parser.parse_args(argv)

    if args.command == "list":
        items = load()
        if not items:
            print("Очередь пуста.")
        for item in items:
            print(
                f"#{item['id']} [{item['status']}] {item['streamer']} "
                f"· {item['path']}"
            )
    elif args.command == "add":
        item = add(args.path)
        print(f"#{item['id']} добавлен: {item['path']}")
    elif args.command == "mark":
        print("обновлено" if mark(args.id, args.status) else "не найдено")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
