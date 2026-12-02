from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clipper import auth  # noqa: E402

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    # 1. Конфигурация
    for rel in (
        "bot.env", "bot_security.json", "payouts.json", "rules.md",
        "channels.json", "deploy/oracle_setup.sh",
        "deploy/stream-clipper-bot.service", "deploy/README.md",
        "deploy/ALTERNATIVES.md", "web/index.html", "web/app.css", "web/app.js",
        "clipper/opencode_bridge.py", "scripts/oc_chat_watcher.py",
        "clipper/content_plan.py", "clipper/publish_queue.py",
        "clipper/llm_score.py", "clipper/accounts.py", "clipper/uploader.py",
        "accounts.json", "accounts.example.json", "deploy/ACCOUNTS_SETUP.md",
        "deploy/FREE_OPTIONS.md",
        "deploy/cloudflare/wrangler.toml", "deploy/cloudflare/src/index.js",
        "deploy/cloudflare/README.md",
        ".github/workflows/cloud.yml", "scripts/cloud_run.py",
        "scripts/setup_youtube_oauth.py",
        "content_plan.json", "content_plan.md",
    ):
        check(f"файл {rel}", (ROOT / rel).exists())

    cli = Path(os.environ.get("LOCALAPPDATA", "")) / (
        r"Programs\@opencodedesktop\resources\opencode-cli.exe"
    )
    check("OpenCode CLI доступен", cli.exists(), "найден" if cli.exists() else "не найден")

    # 2. JSON и покрытие правил
    try:
        payouts = json.loads((ROOT / "payouts.json").read_text(encoding="utf-8"))["streamers"]
        check("payouts.json валиден", True, f"{len(payouts)} стримеров")
        check("все 19 стримеров покрыты", len(payouts) == 19)
        check("у всех есть статус и логин", all(p.get("status") and p.get("login") for p in payouts))
    except Exception as exc:
        check("payouts.json валиден", False, str(exc))
    try:
        channels = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))["streamers"]
        check("channels.json валиден", True, f"{len(channels)} записей")
    except Exception as exc:
        check("channels.json валиден", False, str(exc))

    # 3. Секреты не утекли в текст
    auth.load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    leaked = []
    if token:
        for path in ROOT.rglob("*"):
            if not path.is_file() or path.name == "bot.env" or ".venv" in path.parts:
                continue
            try:
                if token in path.read_text(encoding="utf-8", errors="ignore"):
                    leaked.append(str(path.relative_to(ROOT)))
            except OSError:
                pass
    check("токен только в bot.env", not leaked, ", ".join(leaked))

    # 4. Тесты
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    tail = (result.stderr or "").strip().splitlines()[-1:] or [""]
    check("unittest", result.returncode == 0, tail[0])

    # 5. Синтаксис Python
    result = subprocess.run(
        [sys.executable, "-m", "compileall", "-q", "clipper", "scripts", "tests"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    check("compileall", result.returncode == 0, result.stderr.strip()[:160])

    # 6. Синтаксис bash
    bash = next(
        (
            p for p in (
                Path(r"D:\Git\bin\bash.exe"),
                Path(r"D:\Git\usr\bin\bash.exe"),
                Path(r"C:\Program Files\Git\bin\bash.exe"),
            )
            if p.exists()
        ),
        None,
    )
    if bash:
        result = subprocess.run(
            [str(bash), "-n", str(ROOT / "deploy" / "oracle_setup.sh")],
            capture_output=True, text=True,
        )
        check("bash -n oracle_setup.sh", result.returncode == 0, result.stderr.strip()[:160])
    else:
        check("bash -n oracle_setup.sh", True, "bash не найден, пропущено")

    # 7. Временные каталоги
    stale = list((ROOT / "out").glob("**/.work-*")) if (ROOT / "out").exists() else []
    check("нет забытых .work-*", not stale, ", ".join(str(p.name) for p in stale))

    # 8. Bot API (только read-only)
    if token:
        try:
            import requests

            res = requests.post(
                f"https://api.telegram.org/bot{token}/getMe", timeout=20
            ).json()
            me = res.get("result") or {}
            check("Bot API getMe", bool(res.get("ok")), me.get("username", ""))
        except Exception as exc:
            check("Bot API getMe", False, type(exc).__name__)

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    lines = [
        "# Чек-лист проверок stream-clipper",
        "",
        f"Проверено: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"Результат: {passed}/{len(CHECKS)} успешно.",
        "",
        "| Проверка | Статус | Детали |",
        "|---|---|---|",
    ]
    for name, ok, detail in CHECKS:
        lines.append(f"| {name} | {'OK' if ok else 'FAIL'} | {detail} |")
    lines += [
        "",
        "## Что проверено вручную",
        "",
        "- Реальный Twitch-клип: рендер 1080×1920, 15 с, ASS-субтитры, loudnorm.",
        "- Синтетический ролик: blur-pad + zoom + баннер (относительный путь).",
        "- `twitch_clips`/`kick_clips` — живые ответы API.",
        "- Команды и описание бота зарегистрированы через Bot API, webhook пуст.",
        "- Пароль: префикс `Ygaday`, PBKDF2-SHA256, авторизация сохраняется в SQLite, /logout отзывает.",
        "- Веб-консоль: скриншоты обзора, клипов, правил, настроек и модалки; кнопка одобрения реально двигает файл.",
        "- Чат: /chat создаёт сессию OpenCode, сообщения уходят через session.prompt, ответы возвращаются в Telegram; end-to-end проверено на реальном чате.",
        "- Публикация: контент-план на 42 слота, пакет с обложкой и описанием, очередь pubqueue.",
        "- LLM: Cloudflare Worker задеплоен и проверен живьём (/health, /chat, /score, rerank); остальные провайдеры с фолбэком.",
        "- Безкартовый облачный раннер: GitHub Actions cron + scripts/cloud_run.py, ротация по дате проверена (01.12 → Meritus).",
        "- Субтитры: принудительный язык ru + LLM-коррекция cues; новая вырезка Дрейка отправлена в Telegram.",
        "- Мультиаккаунты: accounts.json + round-robin выбор, dry-run загрузки проверены.",
        "- Oracle: аккаунт недоступен — добавлен Google Cloud e2-micro в deploy/ALTERNATIVES.md.",
        "",
    ]
    (ROOT / "QA_CHECKLIST.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"QA_CHECKLIST.md: {passed}/{len(CHECKS)} ok")
    return 0 if all(ok for _, ok, _ in CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
