from __future__ import annotations

import json
import sys
from pathlib import Path

from .util import ROOT

PAYOUTS_PATH = ROOT / "payouts.json"
RULES_PATH = ROOT / "rules.md"
CHANNELS_PATH = ROOT / "channels.json"

STATUS_MARK = {
    "active": "активно",
    "promo": "акция/уточнить",
    "inactive": "НЕ АКТИВНО",
    "unknown": "нет данных",
}


def load() -> dict:
    return json.loads(PAYOUTS_PATH.read_text(encoding="utf-8"))


def by_name(name: str) -> dict | None:
    target = (name or "").strip().casefold()
    for entry in load()["streamers"]:
        if entry["name"].casefold() == target:
            return entry
    return None


def by_login(login: str) -> dict | None:
    """Map a Twitch/Kick login to a payout entry, via channels.json if needed."""
    target = (login or "").strip().casefold()
    data = load()
    for entry in data["streamers"]:
        if entry.get("login", "").casefold() == target:
            return entry
    if CHANNELS_PATH.exists():
        channels = json.loads(CHANNELS_PATH.read_text(encoding="utf-8"))
        for streamer in channels.get("streamers", []):
            for acc in streamer.get("accounts", []):
                if (acc.get("login") or "").casefold() == target:
                    return by_name(streamer["name"])
    return None


def tier_text(entry: dict) -> str:
    parts = []
    for tier in entry.get("tiers") or []:
        views = tier.get("views") or 0
        if tier.get("place"):
            label = f"{tier['place']} место"
        elif views >= 1_000_000:
            label = f"{views // 1_000_000} млн"
        elif views >= 1000:
            label = f"{views // 1000}к"
        else:
            label = str(views)
        if tier.get("platform") == "shorts_reels":
            label += " Shorts/Reels"
        elif tier.get("platform") == "tiktok":
            label += " TikTok"
        elif tier.get("platform") == "other":
            label += " др. сети"
        symbol = "₽" if tier["currency"] == "RUB" else "$"
        parts.append(f"{label} → {tier['amount']}{symbol}")
    return "; ".join(parts) or "—"


def caption_for(entry: dict) -> str:
    if entry.get("caption"):
        return entry["caption"]
    if entry.get("status") in ("active", "promo") and entry.get("login"):
        return f"twitch: {entry['login']}"
    return ""


def markdown() -> str:
    data = load()
    lines = [
        "# Условия выплат за нарезки (СНГ-стримеры)",
        "",
        f"Обновлено: {data.get('updated')}. Источник — посты в Telegram-каналах "
        "(собраны через RSS-зеркала) и тексты, присланные пользователем. "
        "Сырые данные: `rules_digest.txt`, `tg_feed.json`, `tg_missing.json`; "
        "исходники скопированы в `rules_sources/` и перечислены в `payouts.json`.",
        "",
        "## Быстрая таблица",
        "",
        "| Стример | Статус | Выплаты | Первой строкой описания | Сдача |",
        "|---|---|---|---|---|",
    ]
    for entry in data["streamers"]:
        lines.append(
            "| {name} | {status} | {tiers} | {caption} | {submit} |".format(
                name=entry["name"],
                status=STATUS_MARK.get(entry["status"], entry["status"]),
                tiers=tier_text(entry).replace("|", "/"),
                caption=(caption_for(entry) or "—").replace("|", "/"),
                submit=entry.get("submit") or "—",
            )
        )

    lines += [
        "",
        "## Общий чек-лист перед публикацией",
        "",
        "- Twitch-канал стримера — **первой строкой описания** (у большинства: "
        "`twitch: <логин>`), у некоторых каналов ещё и в кадре.",
        "- Хештеги из правил — сразу после упоминания канала, не в конце.",
        "- Видео свежее (обычно ≤7 дней), момент — с нового стрима.",
        "- Без накруток просмотров/лайков, без перезаливов чужих роликов.",
        "- Рекламные баннеры стримера заблюрить, если прямо запрещено.",
        "- 1 видео = 1 выплата; просмотры обычно не суммируются.",
        "",
        "## Детали по стримерам",
        "",
    ]
    for entry in data["streamers"]:
        lines.append(f"### {entry['name']}")
        lines.append("")
        lines.append(f"- Источник: {entry.get('source')}")
        if entry.get("source_file"):
            lines.append(f"- Исходный текст: Desktop/{entry['source_file']}")
        lines.append(f"- Аккаунт для клипов: {entry.get('platform') or '?'}/{entry.get('login') or '?'}")
        lines.append(f"- Выплаты: {tier_text(entry)}")
        lines.append(f"- Описание: `{caption_for(entry)}`")
        if entry.get("submit"):
            lines.append(f"- Сдача: {entry['submit']}")
        lines.append(f"- {entry.get('notes') or '—'}")
        lines.append("")

    lines += [
        "## Источники и оговорки",
        "",
        "Покрыты все 19 стримеров. У Мафаня конкурс прямо закрыт — не публиковать. "
        "У Эвелона и Мокривского в ленте были акции x2, в таблице указаны базовые "
        "тарифы. Ставки и требования меняются: перед массовым постингом стоит "
        "перепроверить актуальный пост в канале. Исходные тексты всех правил "
        "приложены пользователем и сохранены в `rules_sources/`.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    RULES_PATH.write_text(markdown(), encoding="utf-8")
    print(f"written {RULES_PATH.name} ({RULES_PATH.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
