# Бесплатные серверы и LLM (проверено 30.11.2026)

Задача делится на две разные вещи:
1. **Долгоживущий процесс** — long-polling Telegram-бота и ffmpeg-рендер.
2. **Периодические задачи** — скачать клипы, нарезать, собрать пакеты.

Бесплатные «функции по запросу» не заменяют VM, но могут закрыть вторую часть.

## Серверы

| Вариант | Что даёт | Подходит нам? | Ограничение |
|---|---|---|---|
| **Oracle Always Free ARM** | 4 OCPU / 24 ГБ, 200 ГБ, 10 ТБ egress | **Идеально**, если создастся | Регистрация/капасити падают; ошибка «out of host capacity» — временная, помогает другой home region и повтор через часы/дни [FAQ](https://www.oracle.com/cloud/free/faq/) |
| **Google Cloud e2-micro** | 0.25 vCPU / 1 ГБ, 30 ГБ диск, **1 ГБ egress/мес** | Лучшая рабочая замена | Только регионы `us-west1`, `us-central1`, `us-east1`; нужен billing account (карта), free tier бессрочен [FAQ](https://cloud.google.com/free/docs/faq) |
| **GitHub Actions** | Public repo — runner бесплатно; Free plan — $12 compute/мес ≈ 2000 мин Linux | Отлично для **пачек рендера по расписанию** | Не держит long-polling; cron минимум раз в 5 мин; артефакты 500 МБ [billing](https://docs.github.com/en/billing/managing-billing-for-github-actions/about-billing-for-github-actions) |
| **Cloudflare Workers** | 100k запросов/день free | Только control-plane (вебхуки, API, шедулер) | Нет ffmpeg и нет постоянного процесса; CPU 10–50 мс на запрос |
| **Koyeb free** | 512 МБ / 0.1 vCPU / 2 ГБ SSD | Только для веб-консоли | Один инстанс на организацию, **засыпает через 1 ч без трафика**, нет volume [instances](https://www.koyeb.com/docs/reference/instances) |
| **Hugging Face Spaces CPU-basic** | 2 vCPU / 16 ГБ | Резерв, не 24/7 | Сон через 48 ч неактивности, файлы вне git теряются [docs](https://huggingface.co/docs/huggingface_hub/en/package_reference/space_runtime) |
| **IBM Cloud Lite** | 256 МБ Cloud Foundry, без карты | Слабо: сон, мало памяти | Permanent free, но авто-сон и 256 МБ — ffmpeg не потянет [pricing](https://ibm.com/nl-nl/cloud/pricing) |
| **Azure F1** | 1 ГБ RAM, 60 CPU-мин/день | Не для бота | 60 CPU-минут в сутки, общий хост [pricing](https://azure.microsoft.com/en-us/pricing/details/app-service/windows) |
| **AWS Free plan** | $100 сразу + до $100 заданий, 6 мес | Временно | Это кредиты, не бессрочный free tier [aws.amazon.com/free](https://aws.amazon.com/free/) |

**Рекомендация:** Oracle → повторить позже в другом регионе; параллельно Google
e2-micro как основной бесплатный VM. Рендер можно дополнительно вынести в GitHub
Actions по расписанию, чтобы не грузить микро-VM.

## LLM для ранжирования моментов

| Провайдер | Бесплатно | Комментарий |
|---|---|---|
| **Groq** | ~30 req/min, 1000 req/day, 8000 tokens/min, 200k tokens/day | OpenAI-совместимый API, очень быстрый; есть Whisper [limits](https://console.groq.com/docs/rate-limits) |
| **Gemini API** | Flash-Lite/Flash: ~10 RPM, 250 RPD (зависит от модели) | Без карты; ключ из AI Studio [rate limits](https://aistudio.google.com/docs/rate-limits) |
| **OpenRouter `:free`** | 20 req/min, 50 req/day (1000/day после $10 кредитов) | Один ключ на 20+ моделей, без карты [free models](https://openrouter.ai/collections/free-models) |
| **Cloudflare Workers AI** | 10 000 Neurons/день, 300 req/min | Без карты; работает и из Workers, и через REST [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing) |

Для нашей задачи хватит любого: score по транскрипту — это ~200–500 токенов на
ролик. Удобнее всего **Groq** (совместим с OpenAI SDK) или **OpenRouter**
(один ключ, много моделей).

## Что уже в коде

`clipper.llm_score` умеет ходить в Groq/Gemini/OpenRouter/Cloudflare через
`LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `CF_ACCOUNT_ID`. Без ключа остаётся
эвристика `clipper.score` — пайплайн не ломается.
