from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .util import ROOT

ACCOUNTS_PATH = ROOT / "accounts.json"
STATE_PATH = ROOT / "out" / "account_state.json"


def load() -> dict:
    if not ACCOUNTS_PATH.exists():
        return {"profiles": []}
    try:
        return json.loads(ACCOUNTS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"profiles": []}


def save(data: dict) -> None:
    ACCOUNTS_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def for_streamer(streamer: str, platform: str | None = None) -> list[dict]:
    result = []
    for profile in load().get("profiles", []):
        if profile.get("streamer", "").casefold() != streamer.casefold():
            continue
        if platform and profile.get("platform", "").casefold() != platform.casefold():
            continue
        if profile.get("enabled", True):
            result.append(profile)
    return result


def _state() -> dict:
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pick(streamer: str, platform: str | None = None) -> dict | None:
    """Round-robin over accounts of one streamer, respecting dedicated rules."""
    profiles = for_streamer(streamer, platform)
    if not profiles:
        return None
    state = _state()
    key = f"{streamer.casefold()}/{platform.casefold() if platform else 'any'}"
    index = int(state.get(key, 0)) % len(profiles)
    state[key] = index + 1
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return profiles[index]


def credential(profile: dict) -> str:
    """Resolve a credential by env var name or file path. Never logs the value."""
    ref = profile.get("credential_ref", "")
    if not ref:
        return ""
    if ref in os.environ:
        return os.environ[ref]
    path = Path(ref)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def describe(profile: dict) -> str:
    return (
        f"{profile.get('id', '?')} [{profile.get('platform', '?')}] "
        f"{profile.get('login', '?')} dedicated={bool(profile.get('dedicated'))}"
    )


def add(streamer: str, platform: str, login: str, credential_ref: str = "",
        dedicated: bool = True) -> dict:
    data = load()
    profile = {
        "id": f"{streamer.casefold()}-{platform.casefold()}-{login.casefold()}",
        "streamer": streamer,
        "platform": platform,
        "login": login,
        "credential_ref": credential_ref,
        "dedicated": bool(dedicated),
        "enabled": True,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    data.setdefault("profiles", []).append(profile)
    save(data)
    return profile
