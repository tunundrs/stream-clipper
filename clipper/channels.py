from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .sources import TWITCH_CLIENT_ID, TWITCH_GQL, UA, _post_json

SEARCH_QUERY = (
    'query{searchFor(userQuery:"%s", platform:"web"){channels{edges{'
    "item{... on User{login displayName followers{totalCount}}}}}}}"
)
CLIPS_QUERY = (
    'query{user(login:"%s"){id displayName followers{totalCount} '
    "clips(first:1){edges{node{viewCount}}}}}"
)


def _clean_term(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_ ]+", "", value or "").strip()


def search_twitch(term: str, limit: int = 8) -> list[dict]:
    term = _clean_term(term)
    if not term:
        return []
    try:
        data = _post_json(
            TWITCH_GQL,
            {"query": SEARCH_QUERY % term},
            {"Client-ID": TWITCH_CLIENT_ID},
        )
    except Exception:
        return []
    edges = (((data.get("data") or {}).get("searchFor") or {}).get("channels") or {}).get("edges") or []
    out = []
    for edge in edges[:limit]:
        item = edge.get("item") or {}
        login = item.get("login")
        if not login:
            continue
        out.append(
            {
                "platform": "twitch",
                "login": login,
                "display_name": item.get("displayName") or login,
                "followers": int(((item.get("followers") or {}).get("totalCount")) or 0),
                "top_clip_views": 0,
            }
        )
    return out


def check_twitch(login: str) -> dict | None:
    try:
        data = _post_json(
            TWITCH_GQL,
            {"query": CLIPS_QUERY % login},
            {"Client-ID": TWITCH_CLIENT_ID},
        )
    except Exception:
        return None
    user = (data.get("data") or {}).get("user")
    if not user:
        return None
    clips = ((user.get("clips") or {}).get("edges") or [])
    top_views = clips[0]["node"]["viewCount"] if clips else 0
    return {
        "platform": "twitch",
        "login": user.get("displayName") or login,
        "display_name": user.get("displayName") or login,
        "followers": int(((user.get("followers") or {}).get("totalCount")) or 0),
        "top_clip_views": int(top_views or 0),
    }


def check_kick(slug: str) -> dict | None:
    req = urllib.request.Request(f"https://kick.com/api/v2/channels/{slug}")
    req.add_header("User-Agent", UA)
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
        return None
    if not data or not data.get("slug"):
        return None
    return {
        "platform": "kick",
        "login": data.get("slug") or slug,
        "display_name": ((data.get("user") or {}).get("username")) or slug,
        "followers": int(data.get("followers_count") or 0),
        "top_clip_views": 0,
    }


def resolve(entry: dict) -> dict:
    candidates = entry.get("candidates") or []
    terms: list[str] = []
    if re.fullmatch(r"[A-Za-z0-9_ ]+", entry["name"]):
        terms.append(entry["name"].replace(" ", ""))
    terms.extend(candidates)

    found: dict[tuple[str, str], dict] = {}
    for term in dict.fromkeys(terms):
        for acc in search_twitch(term):
            found.setdefault((acc["platform"], acc["login"].lower()), acc)
        time.sleep(0.25)

    for candidate in candidates:
        hit = check_kick(candidate)
        if hit:
            found.setdefault(("kick", hit["login"].lower()), hit)
        time.sleep(0.2)

    accounts = sorted(found.values(), key=lambda a: a["followers"], reverse=True)[:5]

    # enrich the winner with its top clip views
    if accounts and accounts[0]["platform"] == "twitch":
        enriched = check_twitch(accounts[0]["login"])
        if enriched:
            accounts[0] = {**accounts[0], **enriched}

    return {
        "name": entry["name"],
        "telegram": entry.get("telegram", ""),
        "accounts": accounts,
        "best": accounts[0] if accounts else None,
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="clipper.channels")
    p.add_argument("--seed", type=Path, default=Path("channels.seed.json"))
    p.add_argument("--out", type=Path, default=Path("channels.json"))
    args = p.parse_args(argv)

    seed = json.loads(args.seed.read_text(encoding="utf-8"))
    result = {"streamers": []}
    for entry in seed["streamers"]:
        print(f"[channels] {entry['name']} ...", flush=True)
        result["streamers"].append(resolve(entry))

    args.out.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("\n%-14s %-8s %-22s %10s %12s" % ("streamer", "platform", "login", "followers", "top clip"))
    for s in result["streamers"]:
        if not s["accounts"]:
            print("%-14s %-8s %-22s %10s %12s" % (s["name"], "-", "-", "-", "-"))
            continue
        for acc in s["accounts"][:3]:
            print(
                "%-14s %-8s %-22s %10s %12s"
                % (s["name"], acc["platform"], acc["login"], acc["followers"], acc["top_clip_views"])
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
