# Развёртывание speech-analyzer

Документ описывает публикацию готового Docker-образа и запуск сервиса на другом сервере.

Приложение самодостаточно: FastAPI API, Vue UI, фоновые потоки распознавания/анализа, миграции, `ffmpeg` и шрифты PDF находятся в одном контейнере. Отдельные Redis/Celery/worker-контейнеры не нужны.

```
Браузер / Novofon
       │ HTTPS
       ▼
  nginx / reverse proxy
       │ 127.0.0.1:APP_PORT (по умолчанию 8000)
       ▼
┌──────────────────────────┐        ┌─────────────────────────────┐
│ speech-analyzer          │        │ PostgreSQL 17               │
│  API + UI + workers      │───────▶│ локально в Docker или       │
│  volumes: whisper-cache, │  5432  │ на другом локальном сервере │
│           logs           │        └─────────────────────────────┘
└──────────────────────────┘
```

## Требования

- Docker Engine 24+ и Docker Compose v2 (`docker compose`, не `docker-compose`).
- Linux x86_64 (`linux/amd64`).
- 4+ CPU и 8+ ГБ RAM для `WHISPER_MODEL=medium`. Каждый из 4 потоков распознавания держит свою копию модели; для `large-v3` нужен существенно больший запас RAM.
- 10+ ГБ свободного диска: образ, модель, временные аудиофайлы, логи.
- Доступ к Hugging Face при первом распознавании, если модель не была загружена заранее.
- Для приватного Docker Hub — аккаунт и access token с правом чтения.

## Публикация образа

Создайте приватный репозиторий на Docker Hub, например `<dockerhub-user>/speech-analyzer`.

Сборка и публикация с машины разработчика:

```powershell
docker login -u <dockerhub-user>

docker buildx build `
  --platform linux/amd64 `
  --build-arg APP_VERSION=1.0.0 `
  --build-arg GIT_REVISION=$(git rev-parse --short HEAD) `
  -t <dockerhub-user>/speech-analyzer:1.0.0 `
  -t <dockerhub-user>/speech-analyzer:latest `
  --push .
```

Если `buildx` ещё не настроен:

```powershell
docker buildx create --use
```

Рекомендации:

- Публикуйте неизменяемые теги (`1.0.0`, `1.0.0-<sha>`), `latest` используйте только как указатель.
- Не публикуйте образ с локальным `.env`: `.dockerignore` его исключает, но проверяйте `docker history`.
- Для offline-сервера заранее прогрейте volume с моделью (см. ниже).

## Вариант A — локальный PostgreSQL в Docker

Каталог `deploy/local` содержит приложение и контейнер `db`.

```bash
cd deploy/local
cp .env.example .env
# отредактируйте .env: пароли, CALLS_SESSION_SECRET, WHISPER_MODEL
docker login -u <dockerhub-user>
docker compose up -d
```

Что происходит:

1. Запускается `postgres:17` с volume `postgres_data`.
2. Приложение ждёт healthcheck БД.
3. При `APP_MODE=production` автоматически применяются миграции speech-analyzer и calls-web.
4. UI и API доступны на `127.0.0.1:APP_PORT` (по умолчанию `8000`; адрес привязки и порт задаются `APP_BIND`/`APP_PORT`).

Порт PostgreSQL наружу не публикуется. Для ручного подключения:

```bash
docker compose exec db psql -U speech -d speech_analyzer
```

Если нужен доступ с хоста, добавьте в `db`:

```yaml
ports:
  - "127.0.0.1:5432:5432"
```

## Вариант B — внешний PostgreSQL

Каталог `deploy/external` содержит только приложение. База должна быть создана заранее.

### Подготовка базы

На сервере PostgreSQL:

```sql
CREATE ROLE speech LOGIN PASSWORD 'strong-password';
CREATE DATABASE speech_analyzer OWNER speech;
\c speech_analyzer
GRANT ALL ON SCHEMA public TO speech;
```

`GRANT ALL ON SCHEMA public` важен для PostgreSQL 15+: в новых базах права на `public` урезаны.

В `postgresql.conf`:

```text
listen_addresses = '*'
```

В `pg_hba.conf` разрешите сеть, из которой будет подключаться Docker-хост:

```text
host all all 192.168.10.0/24 scram-sha-256
host all all 172.16.0.0/12  scram-sha-256
```

Не забудьте firewall: порт 5432 должен быть доступен только с нужных адресов.

### Запуск

```bash
cd deploy/external
cp .env.example .env
# DB_SERVER, DB_PORT, DB_USER, DB_PASSWORD, DB_DB
docker login -u <dockerhub-user>
docker compose up -d
```

Если PostgreSQL установлен **на том же сервере, но вне Docker**:

```yaml
# deploy/external/docker-compose.yml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

```dotenv
# deploy/external/.env
DB_SERVER=host.docker.internal
```

В `pg_hba.conf` при этом нужно разрешить Docker-подсеть (`172.16.0.0/12` или конкретный bridge).

### Существующая база

- Чистая база: просто запустите контейнер, схема создастся миграциями.
- Копия текущей базы: делайте `pg_dump`/`pg_restore` вместе с таблицами `alembic_version` и `calls_alembic_version`.
- Если таблицы уже есть, а `alembic_version` нет, speech-миграции упадут. Сверьте схему и выполните `alembic stamp head` в контейнере либо восстановите дамп с version-таблицами. Для calls-web baseline определяется автоматически.

## Переменные окружения

Основные значения в `deploy/*/.env`:

| Переменная | Назначение |
|---|---|
| `APP_MODE` | `production` включает миграции и отключает `/docs`. |
| `CALLS_APP_ENV` | `production` включает `Secure`-cookie. Только при HTTPS. |
| `DB_SERVER` | IP/имя PostgreSQL. В локальном варианте задаётся compose-файлом (`db`). |
| `DB_PORT` | Порт PostgreSQL. В локальном варианте принудительно `5432`. |
| `DB_USER`, `DB_PASSWORD`, `DB_DB` | Доступ к БД. |
| `TZ` | Часовой пояс контейнера. По умолчанию `Europe/Moscow`. |
| `WHISPER_MODEL` | `medium`, `large-v3`, `Systran/faster-whisper-medium` и т.п. |
| `WHISPER_CPU_THREADS` | Потоки CTranslate2 на один экземпляр модели. `0` — авто. |
| `CALLS_SESSION_SECRET` | Секрет сессий. Сгенерируйте: `openssl rand -hex 32`. |
| `CALLS_LOCAL_ADMIN_*` | Локальный администратор. Смените пароль по умолчанию. |
| `CALLS_ENABLE_SCHEDULER` | Планировщик заданий. Только один экземпляр приложения. |
| `ENABLE_IP_WHITELIST` | IP-фильтр для `/recordings`, `/dictionaries`, `/terms`, `/conversations`, `/tags`. |
| `APP_BIND` | `127.0.0.1` — только reverse proxy на этом хосте; `0.0.0.0` — прямой доступ. |
| `APP_PORT` | Порт приложения, по умолчанию `8000`. Меняет порт прослушивания внутри контейнера, публикацию в Docker, healthcheck, а также `CALLS_WEB_URL` и `CALLS_SPEECH_ANALYZER_URL`, если они не заданы явно. При смене порта обновите `proxy_pass` в reverse proxy. |

Дополнительно:

- `CALLS_DATABASE_URL` — отдельная БД для calls-web. Если не задана, используется та же PostgreSQL, что и у speech-analyzer.
- `CALLS_NOVOFON_ALLOWED_IPS` — список IP/сетей Novofon для webhook. Пусто — проверка отключена.
- `CALLS_TRUST_PROXY_HEADERS=true` — учитывать `X-Forwarded-For` в webhook при работе за reverse proxy.
- `TRUSTED_PROXIES` — доверенные прокси для `IPWhitelistMiddleware` (не для Novofon).
- `WHISPER_DOWNLOAD_ROOT` — альтернативный каталог модели. Если задан, не должен конфликтовать с `HF_HOME=/app/whisper-cache`.

Если в пароле есть `$`, экранируйте его как `$$` в `.env` — Docker Compose выполняет интерполяцию.

## Проверка после запуска

```bash
docker compose ps
docker compose logs -f speech-analyzer
curl http://127.0.0.1:${APP_PORT:-8000}/health
```

Ожидаемо:

- `speech-analyzer` — `healthy`;
- `/health` возвращает `{"status":"healthy",...}`;
- `/` отдаёт страницу входа;
- в БД есть таблицы `alembic_version` и `calls_alembic_version`;
- создание записи запускает распознавание, в `recordings.conversation` появляется JSON;
- после анализа заполняются `conversations` и теги звонка.

Первый запуск распознавания может быть долгим: модель скачивается в volume `whisper-cache`. Повторный запуск контейнера модель не скачивает.

Для прогрева модели без ожидания звонка:

```bash
docker compose run --rm speech-analyzer \
  python -c "from faster_whisper import WhisperModel; WhisperModel('medium', device='cpu', compute_type='int8')"
```

## Обновление

```bash
docker compose pull
docker compose up -d
```

В production миграции применяются при старте. Откат образа на предыдущий тег не откатывает схему БД: для этого нужен ручной `alembic downgrade`.

## Бэкап и восстановление

Локальный PostgreSQL:

```bash
# бэкап
docker compose exec -T db pg_dump -U speech -d speech_analyzer -Fc > backup.dump

# восстановление (остановите приложение)
docker compose stop speech-analyzer
cat backup.dump | docker compose exec -T db pg_restore -U speech -d speech_analyzer --clean --if-exists
docker compose start speech-analyzer
```

Внешний PostgreSQL:

```bash
pg_dump -h 192.168.10.25 -U speech -Fc speech_analyzer > backup.dump
pg_restore -h 192.168.10.25 -U speech -d speech_analyzer --clean --if-exists backup.dump
```

Volume `whisper-cache` можно не бэкапить: модель скачается заново. Логи — по желанию.

Переезд с локального варианта на внешний:

1. Сделайте дамп локальной БД.
2. Подготовьте внешнюю БД.
3. Восстановите дамп.
4. Перейдите в `deploy/external`, заполните `.env` и запустите `docker compose up -d`.
5. Убедитесь, что старый контейнер остановлен.

## Reverse proxy и HTTPS

Пример nginx на том же хосте:

```nginx
server {
    listen 443 ssl;
    server_name calls.example.ru;

    ssl_certificate     /etc/letsencrypt/live/calls.example.ru/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/calls.example.ru/privkey.pem;

    client_max_body_size 50m;

    location / {
        proxy_pass http://127.0.0.1:8000;  # замените на свой APP_PORT, если он изменён
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }
}
```

При HTTPS оставляйте `CALLS_APP_ENV=production`. Если запускаете без TLS, `Secure`-cookie сломает вход: используйте `APP_MODE=production` + `CALLS_APP_ENV=development` как временный обходной путь.

Для webhook Novofon за proxy:

```dotenv
CALLS_TRUST_PROXY_HEADERS=true
CALLS_NOVOFON_ALLOWED_IPS=<сети Novofon>
```

Для `IPWhitelistMiddleware` при включённом `ENABLE_IP_WHITELIST` задайте `TRUSTED_PROXIES` (например, IP nginx или Docker bridge). Помните, что middleware доверяет `X-Real-IP`/`X-Forwarded-For` при непустом `TRUSTED_PROXIES`, не проверяя источник.

## Особенности и ограничения

- Приложение запускается в одном процессе. Не используйте `uvicorn --workers N`: каждый воркер запустит свои `RecognizeThread`, `TaskProcessor` и scheduler.
- Локальный запуск — `python main.py` (читает `APP_HOST`/`APP_PORT` из `.env`). Если запускаете через CLI `uvicorn main:app`, не оставляйте `--port 8000`/дефолт uvicorn: передавайте `--port <APP_PORT>` или `UVICORN_PORT`.
- Не запускайте несколько реплик с `CALLS_ENABLE_SCHEDULER=true` и не выполняйте миграции параллельно.
- `TaskCleanup` при старте сбрасывает `PENDING`/`FAILED` в `NEW`: упавшие задачи ретраятся после рестарта.
- Время в БД naive и локальное. Без `TZ`/`tzdata` оно будет UTC.
- `/health` проверяет только процесс, не БД. Недоступная БД проявится в логах и запросах.
- Модель кэшируется на поток: 4 потока — до 4 копий в RAM.
- `WHISPER_CPU_THREADS=0` позволяет каждому экземпляру использовать все ядра; при 4 воркерах лучше ограничить, например `2`.
- Если монтируете `whisper-cache`/`logs` bind-mount'ом, владелец должен быть `1000:1000` (пользователь `calls`).
- PDF-шрифты и JSON словарей уже внутри образа; для импорта используйте `python -m calls_web.cli import-dictionaries` / `import-terms`.

## Типовые ошибки

| Симптом | Причина / решение |
|---|---|
| `ImportError: libgomp.so.1` | Образ собран без `libgomp1`. Пересоберите. |
| Контейнер перезапускается, в логах ошибка миграций | Нет прав у пользователя БД, неверный `DB_SERVER`, нет `GRANT ALL ON SCHEMA public`, либо старая схема без `alembic_version`. |
| `connection refused` к PostgreSQL | `listen_addresses`, `pg_hba.conf`, firewall; для локального хоста — `host.docker.internal` + `extra_hosts`. |
| Вход в UI не работает, cookie не сохраняется | `CALLS_APP_ENV=production` без HTTPS. |
| Время звонков/логов неверное | Не задан `TZ` или в образе нет `tzdata`. |
| Долгое первое распознавание | Скачивается модель в `whisper-cache`; проверьте доступ к Hugging Face. |
| `403` на `/recordings` | Включён `ENABLE_IP_WHITELIST`; добавьте IP/сеть в `ALLOWED_IPS`. |
| `403` на webhook Novofon | `CALLS_NOVOFON_ALLOWED_IPS` не содержит IP; за proxy нужен `CALLS_TRUST_PROXY_HEADERS=true`. |
| OOM / контейнер убит | 4 копии модели; уменьшите `WHISPER_MODEL`, ограничьте потоки или добавьте RAM. |
| Образ не скачивается | Приватный Docker Hub: выполните `docker login` на сервере. |

## Чек-лист перед публикацией

- [ ] `requirements.txt` в UTF-8.
- [ ] `.dockerignore` не пускает `.env`, `.git`, `node_modules`, логи.
- [ ] `docker build` проходит с нуля.
- [ ] В образе нет секретов: `docker run --rm <image> ls -la /app`.
- [ ] Локальный и внешний compose проверены на чистой БД.
- [ ] Сменены `CALLS_SESSION_SECRET`, `CALLS_LOCAL_ADMIN_PASSWORD`, пароль БД.
- [ ] Настроены HTTPS, `APP_BIND=127.0.0.1`, firewall.
- [ ] Проверены распознавание, анализ, вход, перезапуск.
- [ ] Сделан и проверен бэкап БД.
