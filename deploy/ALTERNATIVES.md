# Если Oracle Always Free не создаётся

Ошибка регистрации Oracle чаще всего означает не «бесплатного плана нет», а проблему их бэкенда или верификации: капасити в регионе, карта, телефон, куки.
Что можно сделать:

1. Повторить через 2–24 часа в другом браузере/инкогнито, без VPN и с другим
   регионом (например, eu-frankfurt-1 вместо us-ashburn-1).
2. Заходить именно с https://www.oracle.com/cloud/free/ → «Start for free»,
   а не напрямую в консоль.
3. Если снова ошибка — используйте Google Cloud, вариант ниже.

## Вариант A: Google Cloud e2-micro (бесплатно постоянно)

Always Free: **e2-micro** (0.25 vCPU / 1 ГБ) в `us-central1-a`,
`us-west1-b` или `us-east1-b`, 30 ГБ стандартного диска, 1 ГБ трафика в месяц.
Нужны аккаунт Google и карта для верификации; при лимитах списаний нет.

1. cloud.google.com → Console → Compute Engine → Create instance.
2. Region: `us-central1`, zone `us-central1-a`, Machine: `e2-micro`.
3. Boot disk: Ubuntu 24.04 LTS, 30 ГБ Standard persistent disk.
4. Firewall: разрешить только SSH (22). Бот ходит в Telegram сам, входящих
   портов не нужно.
5. Подключиться по SSH и залить проект:

```powershell
scp -r ".\stream-clipper" USER@IP:/tmp/
ssh USER@IP "sudo mv /tmp/stream-clipper /opt/stream-clipper && sudo chown -R USER:USER /opt/stream-clipper"
```

6. Установить тот же скрипт (он универсальный для Ubuntu):

```bash
sudo bash /opt/stream-clipper/deploy/oracle_setup.sh
sudo nano /etc/stream-clipper.env
sudo systemctl restart stream-clipper-bot
```

7. Скопировать на сервер **приватные** файлы `bot.env` и `bot_security.json`
   (без них бот не авторизует вас и не запустится):

```powershell
scp "$HOME\...\stream-clipper\bot.env" "$HOME\...\stream-clipper\bot_security.json" USER@IP:/tmp/
ssh USER@IP "sudo mv /tmp/bot.env /tmp/bot_security.json /opt/stream-clipper/ && sudo chown clipper:clipper /opt/stream-clipper/bot.env /opt/stream-clipper/bot_security.json && sudo chmod 600 /opt/stream-clipper/bot.env /opt/stream-clipper/bot_security.json"
```

**Важно:** e2-micro — x86_64, поэтому вопрос с ARM-колёсами `ctranslate2`
исчезает. Ограничение 1 ГБ трафика в месяц означает примерно 50–60 клипов
по 15–20 МБ; дальше докупать трафик или резать короче/сильнее сжимать.

## Вариант B: Koyeb / Hugging Face Spaces (проще, но с оговорками)

- **Koyeb** — контейнер из `deploy/Dockerfile`, бесплатный тир на 1 сервис.
  Уточните текущие лимиты: у бесплатных сервисов может быть сон после
  неактивности, тогда long-polling бот просыпается только после запроса.
- **Hugging Face Spaces (CPU basic)** — бесплатно 2 vCPU / 16 ГБ, но free-space
  засыпает после ~48 ч без активности. Подходит как резерв, не как 24/7.

Для контейнера пробросьте `TELEGRAM_BOT_TOKEN` как секрет и смонтируйте
`bot_security.json` в `/app/bot_security.json`.

## Что уже готово в репозитории

- `deploy/oracle_setup.sh` — ставит ffmpeg, Python, venv, swap, systemd.
- `deploy/stream-clipper-bot.service` — автозапуск и перезапуск бота.
- `deploy/README.md` — пошаговая инструкция для Oracle.
- `bot.env` и `bot_security.json` — токен и хэш пароля (не добавлять в git!).

Пока сервер не создан, бот спокойно работает локально: достаточно, чтобы ПК
был включён. Все артефакты и правила при этом уже в облако-готовом виде.
