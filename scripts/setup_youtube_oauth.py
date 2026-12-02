from __future__ import annotations

import argparse
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="setup_youtube_oauth")
    parser.add_argument("--client-secret", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True,
                        help="Where to save token JSON (outside the repo!)")
    args = parser.parse_args(argv)

    if not args.client_secret.exists():
        parser.error(f"client secret not found: {args.client_secret}")
    flow = InstalledAppFlow.from_client_secrets_file(str(args.client_secret), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(creds.to_json(), encoding="utf-8")
    print(f"\nToken saved: {args.out}")
    print("For GitHub Actions put its base64 into a secret named in accounts.json:")
    print(
        'powershell -c "[Convert]::ToBase64String([IO.File]::ReadAllBytes(\''
        + str(args.out)
        + "'))\""
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
