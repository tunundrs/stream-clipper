# Облако: Oracle Cloud Always Free

Если аккаунт Oracle не создаётся из-за ошибки их сервера — смотрите
`deploy/ALTERNATIVES.md` (Google Cloud e2-micro и другие бесплатные варианты).

Цель — бесплатный сервер 24/7, который сам качает, режет и присылает клипы в Telegram.
Локальный ПК не участвует.

## 1. Инстанс

1. Регистрация на https://cloud.oracle.com/free (нужна карта для верификации, списаний нет).
2. Compute → Instances → Create instance.
3. Image: **Ubuntu 24.04 (aarch64)**.
4. Shape: **VM.Standard.A1.Flex**, 4 OCPU / 24 GB RAM — это лимит Always Free.
5. Boot volume: 100–200 GB (входит в 200 GB Always Free).
6. SSH-ключ: сгенерировать и сохранить приватный ключ.
7. Открывать порты не нужно: бот сам ходит в Telegram long-polling. Оставьте только SSH (22).

## 2. Залить проект

С Windows (PowerShell, OpenSSH уже есть):

```powershell
scp -r ".\stream-clipper" ubuntu@<IP>:/tmp/
ssh ubuntu@<IP> "sudo mv /tmp/stream-clipper /opt/stream-clipper && sudo chown -R ubuntu:ubuntu /opt/stream-clipper"
```

Или через git, если зальёте репозиторий.

## 3. Установка

```bash
ssh ubuntu@<IP>
sudo bash /opt/stream-clipper/deploy/oracle_setup.sh
```

Скрипт поставит ffmpeg, Python, venv, swap 2 ГБ, создаст пользователя `clipper`,
systemd-сервис и файл `/etc/stream-clipper.env`.

## 4. Токен бота

1. В Telegram: **@BotFather** → `/newbot`.
2. Если пишет «too many requests» — это лимит на аккаунт, подождите 15–60 минут
   и повторите. Другой аккаунт Telegram тоже подходит.
3. Токен вида `123456:AA...` вписать в `/etc/stream-clipper.env`:

```bash
sudo nano /etc/stream-clipper.env
# TELEGRAM_BOT_TOKEN=123456:AA...
# TELEGRAM_ALLOWED_IDS=ваш_id
sudo systemctl restart stream-clipper-bot
```

Свой id узнать у **@userinfobot** или командой `/id` в боте (если `ALLOWED_IDS` пустой,
бот ответит id и попросит вписать его).

## 5. Проверка

```bash
journalctl -u stream-clipper-bot -f
```

В Telegram:

```
/clip https://clips.twitch.tv/...
/batch twitch xqc 3
/status
```

## Ограничения и риски

- **ARM64**: `faster-whisper`/`ctranslate2` должны иметь aarch64-колёса. Если pip
  начнёт собирать из исходников и упадёт — проверьте версию:
  `pip install "ctranslate2>=4.5"`. Альтернатива: гонять транскрипцию через
  бесплатный Groq API, а на сервере оставить только ffmpeg.
- **Always Free**: 4 OCPU / 24 GB суммарно на все A1-инстансы, 200 GB диска,
  10 TB трафика в месяц. Одного инстанса хватает с запасом.
- **Ресурсы**: `small` на CPU — примерно 0.3–0.6× реального времени. Час VOD
  обрабатывается 2–3 часа. Для потока клипов это нормально, для срочного — ставьте `tiny`.
- **Диск**: исходники удаляются после рендера, но `out/` растёт. Раз в неделю
  чистите `out/rejected` и старые `out/bot`.
- **Telegram**: бот отдаёт видео до 50 МБ. Наши клипы 5–30 МБ, но при 60+ секундах
  и высоком битрейте можно упереться — тогда режьте короче или поднимите CRF.
