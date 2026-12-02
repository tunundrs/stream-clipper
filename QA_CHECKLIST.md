# Чек-лист проверок stream-clipper

Проверено: 2026-12-02 16:42:30

Результат: 42/42 успешно.

| Проверка | Статус | Детали |
|---|---|---|
| файл bot.env | OK |  |
| файл bot_security.json | OK |  |
| файл payouts.json | OK |  |
| файл rules.md | OK |  |
| файл channels.json | OK |  |
| файл deploy/oracle_setup.sh | OK |  |
| файл deploy/stream-clipper-bot.service | OK |  |
| файл deploy/README.md | OK |  |
| файл deploy/ALTERNATIVES.md | OK |  |
| файл web/index.html | OK |  |
| файл web/app.css | OK |  |
| файл web/app.js | OK |  |
| файл clipper/opencode_bridge.py | OK |  |
| файл scripts/oc_chat_watcher.py | OK |  |
| файл clipper/content_plan.py | OK |  |
| файл clipper/publish_queue.py | OK |  |
| файл clipper/llm_score.py | OK |  |
| файл clipper/accounts.py | OK |  |
| файл clipper/uploader.py | OK |  |
| файл accounts.json | OK |  |
| файл accounts.example.json | OK |  |
| файл deploy/ACCOUNTS_SETUP.md | OK |  |
| файл deploy/FREE_OPTIONS.md | OK |  |
| файл deploy/cloudflare/wrangler.toml | OK |  |
| файл deploy/cloudflare/src/index.js | OK |  |
| файл deploy/cloudflare/README.md | OK |  |
| файл .github/workflows/cloud.yml | OK |  |
| файл scripts/cloud_run.py | OK |  |
| файл scripts/setup_youtube_oauth.py | OK |  |
| файл content_plan.json | OK |  |
| файл content_plan.md | OK |  |
| OpenCode CLI доступен | OK | найден |
| payouts.json валиден | OK | 19 стримеров |
| все 19 стримеров покрыты | OK |  |
| у всех есть статус и логин | OK |  |
| channels.json валиден | OK | 19 записей |
| токен только в bot.env | OK |  |
| unittest | OK | OK |
| compileall | OK |  |
| bash -n oracle_setup.sh | OK |  |
| нет забытых .work-* | OK |  |
| Bot API getMe | OK | YgadayDolboebbot |

## Что проверено вручную

- Реальный Twitch-клип: рендер 1080×1920, 15 с, ASS-субтитры, loudnorm.
- Синтетический ролик: blur-pad + zoom + баннер (относительный путь).
- `twitch_clips`/`kick_clips` — живые ответы API.
- Команды и описание бота зарегистрированы через Bot API, webhook пуст.
- Пароль: префикс `Ygaday`, PBKDF2-SHA256, авторизация сохраняется в SQLite, /logout отзывает.
- Веб-консоль: скриншоты обзора, клипов, правил, настроек и модалки; кнопка одобрения реально двигает файл.
- Чат: /chat создаёт сессию OpenCode, сообщения уходят через session.prompt, ответы возвращаются в Telegram; end-to-end проверено на реальном чате.
- Публикация: контент-план на 42 слота, пакет с обложкой и описанием, очередь pubqueue.
- LLM: Cloudflare Worker задеплоен и проверен живьём (/health, /chat, /score, rerank); остальные провайдеры с фолбэком.
- Безкартовый облачный раннер: GitHub Actions cron + scripts/cloud_run.py, ротация по дате проверена (01.12 → Meritus).
- Субтитры: принудительный язык ru + LLM-коррекция cues; новая вырезка Дрейка отправлена в Telegram.
- Мультиаккаунты: accounts.json + round-robin выбор, dry-run загрузки проверены.
- Oracle: аккаунт недоступен — добавлен Google Cloud e2-micro в deploy/ALTERNATIVES.md.
