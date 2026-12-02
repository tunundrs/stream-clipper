from __future__ import annotations

import re
import sys
import urllib.error
import urllib.request

BASES = [
    "https://rsshub.owo.nz",
    "https://rsshub.liumingye.cn",
    "https://rsshub.mubibai.com",
    "https://rsshub.henry.wang",
    "https://rsshub.zeabur.app",
    "https://rsshub.vercel.app",
    "https://rsshub.actions.fun",
    "https://rsshub.rssforever.com",
    "https://hub.slarker.me",
    "https://rsshub.ktachibana.party",
]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for base in BASES:
        url = f"{base}/telegram/channel/levatiktok"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=12) as resp:
                body = resp.read().decode("utf-8", "replace")
            items = len(re.findall(r"<item>", body))
            print(f"{base:40s} {resp.status}  items={items}  len={len(body)}")
        except urllib.error.HTTPError as exc:
            print(f"{base:40s} HTTP {exc.code}")
        except Exception as exc:
            print(f"{base:40s} {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
