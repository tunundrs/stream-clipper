from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clipper import auth


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="setup_security")
    parser.add_argument("--token", default=os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    parser.add_argument("--password", default=os.environ.get("TELEGRAM_PASSWORD", ""))
    args = parser.parse_args(argv)

    if not args.token or not args.password:
        parser.error("set TELEGRAM_BOT_TOKEN and TELEGRAM_PASSWORD")
    if not args.password.startswith(auth.PREFIX):
        parser.error(f"password must start with {auth.PREFIX!r}")

    auth.ENV_PATH.write_text(
        "TELEGRAM_BOT_TOKEN=" + args.token.strip() + "\nTELEGRAM_ALLOWED_IDS=\n",
        encoding="utf-8",
    )
    record = auth.make_record(args.password)
    auth.SECURITY_PATH.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"written {auth.ENV_PATH.name} and {auth.SECURITY_PATH.name}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
