# Настройка аккаунтов для публикации

## План аккаунтов

Один Google-аккаунт = несколько YouTube Brand Accounts (отдельные каналы).
TikTok — отдельный аккаунт на каждую почту/профиль.

| Почта | YouTube | TikTok | Стримеры |
|---|---:|---:|---|
| email #1 | 5 каналов | 1 аккаунт | 5 стримеров |
| email #2 | 5 каналов | 1 аккаунт | 5 стримеров |
| email #3 | 5 каналов | 1 аккаунт | 5 стримеров |
| email #4 | 1 канал | 1 аккаунт | только Zloy |
| email #5 | 1 канал | 1 аккаунт | только Meritus |

Итого: 17 YouTube каналов, 5 TikTok аккаунтов.

## YouTube Brand Accounts

1. Войти в Google-аккаунт почты.
2. YouTube → Настройки → Добавить или управлять каналами → Создать канал.
3. Создать отдельный канал под каждого стримера (название/handle по шаблону).
4. Для автозагрузки: один раз запустить `scripts/setup_youtube_oauth.py`,
   сохранить токен вне репозитория, положить base64/путь в `credential_ref`.

## TikTok / Instagram

Официального бесплатного API для загрузки нет. Варианты:
- self-hosted Postiz (бесплатно, нужен свой сервер/VPS);
- ручная выкладка из `out/publish/<streamer>/<clip>/`.

## Формат accounts.json (локально, не коммитить)

```json
{
  "profiles": [
    {
      "id": "mellstroy-youtube-main",
      "streamer": "Mellstroy",
      "platform": "youtube",
      "login": "@example",
      "credential_ref": "YT_UPLOAD_1",
      "dedicated": true,
      "enabled": true
    }
  ]
}
```

`credential_ref` — имя env/секрета или путь к файлу с токеном вне репозитория.
`dedicated=true` — канал используется только для указанного стримера.

## Правила стримеров

Перед публикацией проверяй `payouts.json`/`rules.md`: first-line mention,
обязательные теги, куда сдавать ссылку, ограничения по другим стримерам.
