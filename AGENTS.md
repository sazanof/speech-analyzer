# AGENTS.md

FastAPI + SQLModel + PostgreSQL сервис: принимает URL стереозаписей звонков, распознаёт каналы faster-whisper (CPU), сохраняет реплики и размечает их по словарям фраз. Вся обработка — фоновые потоки внутри процесса, без Celery/Redis.

## Запуск и окружение

- Docker: `make build && make up` (web :8000, postgres:17). `make logs`, `make down`, `make migrate`.
- `docker-compose.yml` монтирует `./init.sql`, которого нет в репозитории — создайте файл или уберите mount, иначе `up` падает.
- Локально: Python 3.13, `ffmpeg` в PATH (нужен pydub), `pip install -r requirements.txt`, `.env` по `.env.example`, `uvicorn main:app --port 8000`.
- Alembic автоматически применяется только при `APP_MODE=production` (`database/migrations.py`); `create_all` отключён. В development схему создавайте вручную: `alembic upgrade head`.
- Настройки — `classes/settings.py`, только `DB_*` (DSN собирается из них, `case_sensitive`). `DATABASE_URL` из compose игнорируется.
- `requirements.txt` в **UTF-16 LE**; обычный edit-инструмент может отказаться его менять. Правьте через PowerShell/.NET с `[Text.Encoding]::Unicode`.
- Тесты: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (на Linux/macOS — `python -m unittest discover -s tests -v`).
- `/docs` доступен только при `APP_MODE != production`; роуты в корне (`/recordings`, `/conversations`, `/build`, `/admin`). Не задавайте `root_path` на FastAPI-приложении: Starlette mount `/build` из-за него отдаёт 404. За прокси используйте `uvicorn --root-path /api`.

## Пайплайн

1. `POST /recordings {path}` создаёт строку; повторный POST с тем же `path` перезапускает её, только если оба статуса = 2 (FINISHED).
2. `RecognizeThread` (4 воркера, опрос 10 с): `recognize_status=0` → 1/PENDING → скачать URL → pydub stereo split, **левый канал = client, правый = operator** → два независимых прохода Whisper → `recordings.conversation` (JSON) → `analysis_status=0`.
3. `TaskProcessor` (4 воркера, опрос 30 с): `recognize_status=2 AND analysis_status=0` → pymorphy3/RapidFuzz по словарям → DELETE + INSERT строк `conversations`.
4. Статусы: 0 NEW, 1 PENDING, 2 FINISHED, 3 FAILED (`entities/enums/recording_task_status.py`).

## Переанализ

- Полный (ASR + словари):
  `UPDATE recordings SET recognize_status=0, analysis_status=0 WHERE created >= '...' AND recognize_status IN (1,2,3);`
- Только словари (без повторного ASR):
  `UPDATE recordings SET analysis_status=0 WHERE recognize_status=2 AND analysis_status IN (1,2,3);`
  Строки `conversations` пересоздаются сами.
- `created` — время вставки строки, не дата звонка; отдельного поля даты звонка нет. Время naive, локальное.
- `TaskCleanup` при старте сбрасывает PENDING и FAILED → NEW для обоих статусов: FAILED не терминален, упавшие задачи ретраятся при каждом рестарте.
- CRUD словарей НЕ помечает записи на переанализ (код в `routes/dictionaries.py` закомментирован) — используйте SQL или `PUT /conversations/{id}`.

## Whisper

- Модель и параметры задаются через env: `WHISPER_MODEL`, `WHISPER_DEVICE`, `WHISPER_COMPUTE_TYPE`, `WHISPER_LANGUAGE`, `WHISPER_BEAM_SIZE`, `WHISPER_VAD`, `WHISPER_CPU_THREADS`, `WHISPER_DOWNLOAD_ROOT`.
- Модель кэшируется на поток в `classes/conversation_analyzer.py`; не создавайте `WhisperModel` вручную в обход `ConversationAnalyzer`.
- `WHISPER_CACHE_DIR` не используется faster-whisper. Кэш — Hugging Face, в Docker `HF_HOME=/app/whisper-cache`, volume `whisper-cache` смонтирован.
- Язык по умолчанию `ru`, VAD включён, `condition_on_previous_text=False`. Транскрипт в логи не пишется — только в БД; `print_conversation()` не вызывается.

## Подводные камни

- `write_session()` (`database/database.py`) больше не «ретраит»: раньше цикл не переисполнял тело `with` и терял изменения. Повтор операции — на уровне вызывающего кода.
- `TaskProcessor._process_task` держит одну сессию/транзакцию на весь анализ (минуты); в `except` может закоммитить частичные изменения. Разделяйте чтение/анализ/запись.
- Оба watcher'а не учитывают id, уже стоящие в очереди, — возможны дубли (гасится проверкой статуса в воркере).
- Матчинг фраз: exact → normalized → contextual; contextual только для анализа, без подсветки; порог 0.9 (0.95 для 1–2 слов).
- `IPWhitelistMiddleware` доверяет `X-Real-IP`/`X-Forwarded-For` при непустом `TRUSTED_PROXIES`, не проверяя источник.
- Тестов, CI, линтеров нет. Комментарии, логи и сообщения — на русском.
- Целевая миграция PHP-приложения `calls.it.mosgortur.loc`: Vue SPA остаётся как есть и отдаётся Python-сервисом статикой; backend переносится поэтапно. План: `C:\Users\Sazanof\.opencode\plan\php-to-python-migration.md`.

## calls-web (перенос Laravel-приложения)

- Единое приложение: `main:app` (`main.py`) — speech-analyzer + `calls_web` routes, UI и фоновые потоки. Отдельный `calls_web.main:app` оставлен для изолированной разработки/тестов.
- Запуск: `uvicorn main:app --host 0.0.0.0 --port 8000`. **Uvicorn workers = 1**: иначе каждый воркер запустит свои `RecognizeThread`, `TaskProcessor` и scheduler и задачи начнут дублироваться. Для масштабирования выносите фоновые задачи в отдельный процесс/контейнер.
- ASR выполняется в потоках (`RecognizeThread`), CTranslate2 отпускает GIL, но 4 одновременных CPU-распознавания конкурируют за CPU. Если нужен настоящий параллелизм — `ProcessPoolExecutor` или отдельный worker-процесс, а не `--workers N`.
- UI-исходники теперь в `frontend/` (Vue, Vuex, Vuetify, ECharts, i18n). PHP-репозиторий для фронта больше не нужен.
- Сборка: `cd frontend && npm ci && npm run build` → пишет в `calls_web/static/build`; FastAPI отдаёт `/` и `/build/*`, манифест читается из `manifest.json`. Путь к UI считается от корня репозитория, а не от CWD.
- Vite dev: `cd frontend && npm run dev`, затем `CALLS_VITE_DEV_SERVER=http://localhost:5173`. FastAPI подставит `/@vite/client` и `resources/js/app.js`; HMR работает напрямую с Vite. `public/hot` больше не используется, но `CALLS_VITE_HOT_FILE` поддержан для совместимости.
- Настройки: env с префиксом `CALLS_` (`CALLS_DATABASE_URL`, `CALLS_AUTH_MODE=local|ldap`, `CALLS_SESSION_SECRET`, `CALLS_SPEECH_ANALYZER_URL`, `CALLS_NOVOFON_*`, `CALLS_B24_*`, `CALLS_SMTP_*`).
- Аутентификация: `local` для разработки, `ldap` для production; сессия — HttpOnly cookie.
- Webhooks: `/novofon/webhook/{incoming,outgoing,start,end,finish,lost,record}`; идемпотентность по `webhook_events(call_session_id,event_type)`.
- Поток распознавания: webhook `record` ставит запись в speech-analyzer; после анализа `TaskProcessor` вызывает `POST /internal/speech/recording-ready`, и calls-web обновляет `calls.conversation`/`tags`. Часовой `speech.sync_tags` — только выключенный fallback.
- Планировщик: APScheduler + `scheduled_jobs`/`job_runs`; админ-страница `/settings/scheduler` (Vue) и API `/admin/scheduler/*`; pause/resume, run now, cron, история. Включается `CALLS_ENABLE_SCHEDULER=true`; таблицы — `alembic -c calls_alembic.ini upgrade head`.
- Логи вебхуков: JSON-lines в `CALLS_WEBHOOK_LOG_FILE` (по умолчанию `logs/webhooks.log`), `RotatingFileHandler` (`CALLS_WEBHOOK_LOG_MAX_BYTES`, `CALLS_WEBHOOK_LOG_BACKUPS`). Админ-страница `/settings/logs`, API `/admin/logs/webhooks`; UI опрашивает с интервалом 10/30/60/300 сек.
- Настройки — отдельная группа роутов `/settings` (`name: settings`) с детьми `settings.scheduler`, `settings.logs`, `settings.workers`. `SettingsPage.vue` содержит `VTabs` + `RouterView`; в сайдбаре один пункт `:to="{name:'settings'}"`, только для `is_admin`.
- В Vue-разметке не пишем русский текст: все подписи через `$t('key')`, переводы в `frontend/resources/lang/ru.json`. После изменения фронта — `cd frontend && npm run build` (пишет в `calls_web/static/build`).
- Воркеры регистрируются универсально через `register_worker(key, title_key, description_key, log_file, status_provider)` в `main.py`. Новый фоновый сервис должен иметь метод `status()` и писать через `worker_log(channel, message)`. Логи: `logs/<channel>.log` с ротацией (`WORKER_LOG_DIR`, `WORKER_LOG_MAX_BYTES`, `WORKER_LOG_BACKUPS`). API: `/admin/workers`, `/admin/workers/{key}/logs`; UI — вкладка Workers в настройках.
- Поисковая модель: все scope-фильтры необязательны (`employees`, `departments`, `numbers`, `scenarios`, `operations`). Можно сохранить модель только с сотрудниками или только с номером; пустые массивы не фильтруют. Дополнительно: `direction`, `is_internal`, `call_status`, `only_recorded`. `employees_ids` из UI перекрывает `search.employees`; если пусто — используется сохранённый список сотрудников. Department-фильтр идёт через `Employee.user_id -> User.department`.
- Команды: `python -m calls_web.cli --help`; основные: `import-legacy`, `sync-virtual-numbers`, `check-unique-lost`, `sync-speech-tags`, `notify-searches`, `operator-workload`, `sync-bitrix-users`, `scheduler`.
- `calls_web` по умолчанию использует ту же PostgreSQL, что speech-analyzer (`DB_*`); `CALLS_DATABASE_URL` задаёт отдельную БД. Alembic version table отдельная: `calls_alembic_version`. `CALLS_AUTO_CREATE_TABLES=true` только для dev, дальше `alembic -c calls_alembic.ini upgrade head`.
- Тесты: `.venv\Scripts\python.exe -m unittest discover -s tests -v`.

## Данные

- `recordings.conversation` — JSON `[{speaker,text,start_time,end_time}]`.
- `conversations` — строка на реплику, `analysis` — JSON с highlights/matched_phrases.
- Temp-файлы: системный temp + `./tmp/`, удаляются `cleanup_temp_files()`; имена с UUID.
