# Fuel Monitor — Оренбург

За каждый запуск collector читает сообщения из заданного окна Telegram и read-only MAX/PyMax источников, устраняет дубликаты, локально фильтрует шум и одним запросом Gemini классифицирует остаток. Структурированные FACT сохраняются в Neon с исходным timestamp сообщения. Telegram-сводка публикуется только при не менее чем двух агрегированных фактах.

Канал публикации — `@accentoren`, закреплённый по неизменяемому Telegram ID `-1002318867305`. Workflow `Fuel Telegram preflight` проверяет соответствие username, тип канала и право бота публиковать, не отправляя сообщений.

Переименовываемый Telegram-чат `Где Бензин Оренбург` и канал публикации закреплены по неизменяемым ID. Ошибка одного Telegram-источника изолируется: остальные Telegram-источники и MAX продолжают сбор, но запуск завершается ошибкой, если недоступны все Telegram-источники.

```text
GitHub Actions → Telethon → keyword filter + deduplication → Gemini Structured Output
                                                               ↓
Bot API ← formatter + aggregator ← FACT only (minimum: 2)
```

PostgreSQL, FastAPI, APScheduler и OpenAI в рабочем запуске не используются.

## Будущее shared facts storage

Опциональный persistence layer использует `NEON_COLLECTOR_DATABASE_URL` для collector. URL должен использовать `postgresql+asyncpg://` и не содержать `sslmode` или `channel_binding`: TLS включается отдельным проверяющим `SSLContext`. При отсутствии переменной рабочий запуск не создаёт Neon engine. Read-only MAX-бот использует отдельный `NEON_BOT_FACTS_DATABASE_URL` и показывает только FACT с исходным timestamp не старше трёх часов.

## Настройка

В GitHub repository secrets добавьте только `GEMINI_API_KEY`. Workflow также использует уже существующие `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `BOT_TOKEN` и `TELETHON_SESSION_B64`. Секреты и файлы `*.session` не коммитятся.

Основная модель — `gemini-3.5-flash-lite`. При временных ошибках `429`/`5xx` запрос безопасно повторяется, а после исчерпания повторов автоматически переходит на `gemini-3.1-flash-lite`, `gemini-3.5-flash`, затем `gemini-3.8-flash`. Все модели получают один и тот же structured-output контракт; переключение не меняет правила отбора FACT. Проверьте актуальные [модели](https://ai.google.dev/gemini-api/docs/models) и [лимиты](https://ai.google.dev/gemini-api/docs/pricing) перед включением регулярного запуска.

## Локальная проверка

Скопируйте `.env.example` в `.env`, задайте путь к уже авторизованной Telethon session без суффикса `.session`, затем выполните:

```bash
python -m pip install -r requirements.txt
DRY_RUN=1 python -m app.runner
```

`DRY_RUN=1` читает Telegram, вызывает Gemini и печатает готовую сводку, но не вызывает Bot API.

## GitHub Actions

[`main.yml`](.github/workflows/main.yml) запускает collector каждые 10 минут (`7,17,27,37,47,57`, UTC): эти scheduled run используют `DRY_RUN=1`, читают последние 30 минут, сохраняют свежие FACT в Neon, но не публикуют. Публикацию запускает существующий внешний часовой `workflow_dispatch` с `publish=true`; реальная отправка разрешается только в первые 15 минут каждого нечётного UTC часа, что соответствует слотам `00:00, 02:00, 04:00, ..., 22:00` по Оренбургу. В остальные часы dispatch становится безопасным collector dry-run. Публикационный запуск берёт сообщения за полные предыдущие два часа: например, сводка на 14:00 использует окно 12:00–14:00. Перед отправкой сводка вместе с CTA ограничивается 3 500 UTF-16 символами; при переполнении в неё входят только самые свежие записи. Это оставляет запас до лимитов Telegram и MAX. MAX остаётся read-only источником и указан в CTA. Опубликованный слот сохраняется в runtime state, поэтому поздние и повторные запуски не создают повторную публикацию.

## Безопасная диагностика сводок

Каждый запуск пишет только агрегаты: границы окна, обезличенные счётчики
`telegram#N` и `max#N`, удалённые дубликаты, уже опубликованные сообщения,
результат локального фильтра (`matched_keyword` или `no_fuel_keyword`), числа
Gemini и агрегации, а также явную причину пропуска при пороге. В журналы не
попадают текст сообщений, названия или идентификаторы исходных чатов, токены и
данные сессий.

Сессия Telethon декодируется из `TELETHON_SESSION_B64` только во временном runner'е GitHub Actions. SMS-авторизация не требуется.

## Проверки

```bash
python -m compileall -q app tests
pytest
```
