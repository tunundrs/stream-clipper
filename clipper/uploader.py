from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import accounts, auth, chat
from .util import ROOT

SUPPORTED = ("dry-run", "local", "telegram", "postiz", "youtube")


def _meta(package: Path) -> dict:
    path = package / "meta.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def _caption(meta: dict) -> str:
    lines = [meta.get("caption", "")]
    tags = meta.get("tags") or []
    if tags and not all(tag.casefold() in (lines[0] or "").casefold() for tag in tags):
        lines.append(" ".join(tags))
    return "\n".join(line for line in lines if line).strip()[:1024]


def _telegram(video: Path, caption: str, profile: dict | None) -> bool:
    auth.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = (profile or {}).get("login") or os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN / chat id not set")
    import requests

    with video.open("rb") as fh:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            data={"chat_id": str(chat_id), "caption": caption},
            files={"video": (video.name, fh, "video/mp4")},
            timeout=600,
        )
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"sendVideo: {payload.get('description')}")
    return True


def _postiz(video: Path, caption: str, profile: dict) -> bool:
    """Postiz gateway (open-source, supports YouTube/TikTok/Reels/etc.)."""
    base = os.environ.get("POSTIZ_URL", "").rstrip("/")
    key = accounts.credential(profile) or os.environ.get("POSTIZ_API_KEY", "")
    if not base or not key:
        raise RuntimeError("POSTIZ_URL / POSTIZ_API_KEY not set")
    import requests

    with video.open("rb") as fh:
        response = requests.post(
            f"{base}/api/posts",
            headers={"Authorization": f"Bearer {key}"},
            data={
                "text": caption,
                "platform": profile.get("platform", ""),
                "account": profile.get("login", ""),
            },
            files={"media": (video.name, fh, "video/mp4")},
            timeout=300,
        )
    response.raise_for_status()
    return True


def _youtube(video: Path, caption: str, profile: dict) -> bool:
    """YouTube Data API upload; needs OAuth token per account."""
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "pip install google-api-python-client google-auth-oauthlib"
        ) from exc

    raw = accounts.credential(profile)
    if not raw:
        raise RuntimeError("no YouTube credential configured")
    info = None
    for attempt in ("json", "base64", "path"):
        try:
            if attempt == "json":
                info = json.loads(raw)
            elif attempt == "base64":
                import base64

                info = json.loads(base64.b64decode(raw).decode("utf-8"))
            else:
                info = json.loads(Path(raw).read_text(encoding="utf-8"))
            break
        except Exception:
            continue
    if not isinstance(info, dict):
        raise RuntimeError("YouTube credential is not valid JSON/base64/file")
    creds = Credentials.from_authorized_user_info(info, [
        "https://www.googleapis.com/auth/youtube.upload"
    ])
    if creds.expired and creds.refresh_token:
        from google.auth.transport.requests import Request

        creds.refresh(Request())
    service = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": caption.splitlines()[0][:100] or video.stem,
            "description": caption[:4000],
            "tags": [],
            "categoryId": "22",
        },
        "status": {"privacyStatus": "private"},
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", resumable=True)
    resp = service.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    video_id = resp.get("id", "")
    return {"ok": True, "video_id": video_id, "url": f"https://youtu.be/{video_id}" if video_id else ""}


def upload(
    package: Path,
    platform: str = "dry-run",
    streamer: str | None = None,
    account: dict | None = None,
) -> dict:
    package = package.resolve()
    meta = _meta(package)
    video = package / "video.mp4"
    caption = _caption(meta)
    streamer = streamer or meta.get("streamer") or ""

    if account is None and platform not in ("dry-run", "local", "telegram"):
        account = accounts.pick(streamer, platform)

    if platform == "dry-run":
        return {
            "ok": True,
            "dry": True,
            "platform": platform,
            "account": accounts.describe(account) if account else None,
            "caption": caption,
        }

    if not video.exists():
        raise FileNotFoundError(video)

    if platform == "local":
        return {"ok": True, "platform": "local", "path": str(video)}

    if platform == "telegram":
        return {"ok": _telegram(video, caption, account), "platform": "telegram"}

    if platform == "postiz":
        if not account:
            raise RuntimeError(f"no Postiz account configured for {streamer}")
        return {"ok": _postiz(video, caption, account), "platform": "postiz"}

    if platform == "youtube":
        if not account:
            raise RuntimeError(f"no YouTube account configured for {streamer}")
        result = _youtube(video, caption, account)
        if isinstance(result, dict):
            return {"platform": "youtube", **result}
        return {"ok": bool(result), "platform": "youtube"}

    raise ValueError(f"unknown platform: {platform}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clipper.uploader")
    parser.add_argument("package", type=Path)
    parser.add_argument("--platform", choices=SUPPORTED, default="dry-run")
    parser.add_argument("--streamer", default=None)
    args = parser.parse_args(argv)
    result = upload(args.package, args.platform, args.streamer)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
