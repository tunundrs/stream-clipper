from __future__ import annotations

import json
import re
import urllib.request

TWITCH_GQL = "https://gql.twitch.tv/gql"
# public web client id used by twitch.tv itself
TWITCH_CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"


def _post_json(url: str, payload: dict, headers: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", UA)
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, method="GET")
    req.add_header("User-Agent", UA)
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _clean_login(value: str) -> str:
    value = (value or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{2,40}", value):
        raise ValueError(f"invalid channel name: {value!r}")
    return value


def twitch_clips(login: str, limit: int = 5) -> list[dict]:
    login = _clean_login(login)
    limit = max(1, min(50, int(limit)))
    query = (
        "query{user(login:\"%s\"){clips(first:%d){edges{node{"
        "slug title durationSeconds viewCount createdAt game{name}"
        "}}}}}" % (login, limit)
    )
    data = _post_json(
        TWITCH_GQL, {"query": query}, {"Client-ID": TWITCH_CLIENT_ID}
    )
    if data.get("errors"):
        raise RuntimeError(f"twitch gql: {data['errors'][0].get('message')}")
    user = (data.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"twitch channel not found: {login}")

    clips = []
    for edge in (user.get("clips") or {}).get("edges") or []:
        node = edge.get("node") or {}
        slug = node.get("slug")
        if not slug:
            continue
        clips.append(
            {
                "platform": "twitch",
                "id": slug,
                "url": f"https://clips.twitch.tv/{slug}",
                "title": node.get("title") or "",
                "duration": node.get("durationSeconds") or 0,
                "views": node.get("viewCount") or 0,
                "created_at": node.get("createdAt"),
                "game": ((node.get("game") or {}).get("name")) or "",
                "channel": login,
            }
        )
    clips.sort(key=lambda c: c["views"], reverse=True)
    return clips[:limit]


def kick_clips(channel: str, limit: int = 5) -> list[dict]:
    channel = _clean_login(channel)
    limit = max(1, min(50, int(limit)))
    data = _get_json(
        f"https://kick.com/api/v2/channels/{channel}/clips?limit={limit}"
    )
    clips = []
    for item in data.get("clips") or []:
        url = item.get("clip_url") or item.get("video_url")
        if not url:
            continue
        clips.append(
            {
                "platform": "kick",
                "id": item.get("id") or "",
                "url": url,
                "title": item.get("title") or "",
                "duration": item.get("duration") or 0,
                "views": item.get("view_count") or 0,
                "created_at": item.get("created_at"),
                "game": ((item.get("category") or {}).get("name")) or "",
                "channel": channel,
            }
        )
    clips.sort(key=lambda c: c["views"], reverse=True)
    return clips[:limit]


def fetch(platform: str, channel: str, limit: int = 5) -> list[dict]:
    platform = platform.lower()
    if platform == "twitch":
        return twitch_clips(channel, limit)
    if platform == "kick":
        return kick_clips(channel, limit)
    raise ValueError(f"unknown platform: {platform}")
