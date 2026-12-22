# AGENTS.md

FastAPI + SQLModel + PostgreSQL сервис: принимает URL стереозаписей звонков, распознаёт каналы faster-whisper (CPU), сохраняет реплики и размечает их по словарям фраз. Вся обработка — фоновые потоки внутри процесса, без Celery/Redis.

## Запуск и окружение

- Docker: `make build && make up` (web :`APP_PORT`, по умолчанию 8000; postgres:17). `make logs`, `make down`, `make migrate`.
- `docker-compose.yml` монтирует `./init.sql`, которого нет в репозитории — создайте файл или уберите mount, иначе `up` падает.
- Локально: Python 3.13, `ffmpeg` в PATH (нужен pydub), `pip install -r requirements.txt`, `.env` по `.env.example`, запуск `python main.py` (берёт `APP_HOST`/`APP_PORT` из `.env`, по умолчанию `0.0.0.0:8000`). **Не запускайте `uvicorn main:app --port 8000`** — явный `--port`/дефолт uvicorn перебивает `APP_PORT`; при запуске через CLI передавайте `--port <APP_PORT>` или задайте `UVICORN_PORT`.
- Порт приложения задаётся одной переменной `APP_PORT` (по умолчанию 8000), адрес привязки — `APP_HOST` (по умолчанию `0.0.0.0`). `CALLS_WEB_URL` и `CALLS_SPEECH_ANALYZER_URL` при незаданном/пустом значении вычисляются как `http://127.0.0.1:<APP_PORT>`; Docker CMD, healthcheck и проброс порта в compose тоже используют `APP_PORT`. Явно заданные `CALLS_WEB_URL`/`CALLS_SPEECH_ANALYZER_URL` имеют приоритет (нужны для внешних адресов).
- Alembic автоматически применяется только при `APP_MODE=production` (`database/migrations.py`); `create_all` отключён. В development схему создавайте вручную: `alembic upgrade head`.
- Настройки — `classes/settings.py`, только `DB_*` (DSN собирается из них, `case_sensitive`). `DATABASE_URL` из compose игнорируется.
- `requirements.txt` в **UTF-16 LE**; обычный edit-инструмент может отказаться его менять. Правьте через PowerShell/.NET с `[Text.Encoding]::Unicode`.
- Русский текст в консоли/логах Windows: `main.py`, `calls_web/main.py` и `calls_web/cli.py` принудительно переводят `stdout`/`stderr` в UTF-8 (`classes/console.py::configure_utf8_stdio`) — без этого при перенаправлении вывода Python использует cp1251/cp866 и текст ломается. Для тестов и произвольных `python -m ...` запускайте с `-X utf8` (или `PYTHONUTF8=1`); в PowerShell 5.1 для чтения UTF-8-файлов используйте `Get-Content -Encoding UTF8`.
- Тесты: `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v` (на Linux/macOS — `python -m unittest discover -s tests -v`).
- `/docs` доступен только при `APP_MODE != production`; роуты в корне (`/recordings`, `/conversations`, `/build`, `/admin`). Не задавайте `root_path` на FastAPI-приложении: Starlette mount `/build` из-за него отдаёт 404. За прокси используйте `uvicorn --root-path /api`.

## Пайплайн

1. `POST /recordings {path}` создаёт строку; повторный POST с тем же `path` перезапускает её, только если оба статуса = 2 (FINISHED).
2. `RecognizeThread` (4 воркера, опрос 10 с): `recognize_status=0` → 1/PENDING → скачать URL → pydub stereo split, **левый канал = client, правый = operator** → два независимых прохода Whisper → `recordings.conversation` (JSON) → `analysis_status=0`.
3. `TaskProcessor` (4 воркера, опрос 30 с): `recognize_status=2 AND analysis_status=0` → pymorphy3/RapidFuzz по словарям → DELETE + INSERT строк `conversations`.
4. Статусы: 0 NEW, 1 PENDING, 2 FINISHED, 3 FAILED (`entities/enums/recording_task_status.py`).

## Повтор распознавания

- Временные ошибки скачивания/сети (таймауты, обрывы, HTTP 408/425/429/5xx) повторяются автоматически: `RECOGNIZE_MAX_ATTEMPTS` (4) и `RECOGNIZE_RETRY_DELAYS` (60,300,900 сек). Между попытками запись остаётся `NEW` с `recognize_next_attempt_at`; watcher берёт только наступившие попытки. `recognize_attempts` и `recognize_error` хранятся в `recordings`.
- Ошибки формата/декодирования и прочие не-сетевые ошибки сразу `FAILED`. После исчерпания попыток — тоже `FAILED`.
- Ручной повтор упавшей записи: `POST /recordings/{id}/retry` (speech-analyzer) / `POST /admin/speech/conversations/{call_id}/retry` (calls-web) / кнопка «Повторить распознавание» в карточке звонка; сбрасывает счётчик, ошибку и ставит `recognize_status=NEW, analysis_status=NEW`.
- CLI: `python -m calls_web.cli reanalyze --failed [--ids 1,2]`, либо `--recognize --ids ...`.
- `TaskCleanup` при старте сбрасывает только `PENDING → NEW` для распознавания; `FAILED` остаётся терминальным. Для `analysis_status` по-прежнему сбрасываются `PENDING` и `FAILED`.

## Переанализ

- Кнопка «Переанализировать диалог» → `PUT /conversations/{id}`: атомарно ставит `analysis_status=NEW` и `analysis_priority=REANALYSIS_PRIORITY` (10), только если `recognize_status=FINISHED` и разбор не выполняется (`analysis_status` ∈ NEW/FINISHED/FAILED). Ответ содержит `data.queued` и `data.reason` (`already_pending`, `not_recognized`, `not_queued`).
- `TaskProcessor` использует `PriorityQueue`: задача с `analysis_priority > 0` обгоняет обычную очередь и кладётся воркерам сразу (`enqueue_priority_task`, без ожидания 30-секундного опроса БД). После успешного разбора приоритет сбрасывается.
- Статусы для UI считает `classes/recording_status.py`: `new`, `recognizing`, `transcribed`, `analyzing`, `reanalyze_pending`, `reanalyzing`, `ready`, `failed`. Пакетно — `POST /recordings/statuses`, по одной — `GET /recordings/{id}/status`.

- Полный (ASR + словари):
  `UPDATE recordings SET recognize_status=0, analysis_status=0 WHERE created >= '...' AND recognize_status IN (1,2,3);`
- Только словари (без повторного ASR):
  `UPDATE recordings SET analysis_status=0 WHERE recognize_status=2 AND analysis_status IN (1,2,3);`
  Строки `conversations` пересоздаются сами.
- `created` — время вставки строки, не дата звонка; отдельного поля даты звонка нет. Время naive, локальное.
- `TaskCleanup` при старте сбрасывает `PENDING → NEW` для распознавания (FAILED терминален); для `analysis_status` сбрасывает `PENDING` и `FAILED` → `NEW`.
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
- Запуск: `python main.py` (хост/порт из `APP_HOST`/`APP_PORT`, по умолчанию `0.0.0.0:8000`); в Docker CMD — `uvicorn main:app --host 0.0.0.0 --port ${APP_PORT:-8000}`. **Uvicorn workers = 1**: иначе каждый воркер запустит свои `RecognizeThread`, `TaskProcessor` и scheduler и задачи начнут дублироваться. Для масштабирования выносите фоновые задачи в отдельный процесс/контейнер.
- ASR выполняется в потоках (`RecognizeThread`), CTranslate2 отпускает GIL, но 4 одновременных CPU-распознавания конкурируют за CPU. Если нужен настоящий параллелизм — `ProcessPoolExecutor` или отдельный worker-процесс, а не `--workers N`.
- UI-исходники теперь в `frontend/` (Vue, Vuex, Vuetify, ECharts, i18n). PHP-репозиторий для фронта больше не нужен.
- Сборка: `cd frontend && npm ci && npm run build` → пишет в `calls_web/static/build`; FastAPI отдаёт `/` и `/build/*`, манифест читается из `manifest.json`. Путь к UI считается от корня репозитория, а не от CWD. Стек фронта: Vite 8 + Rolldown, Vue 3.5, Vuetify 4, vue-router 5, ECharts 6; нужен Node 20.19+ / 22.12+.
- Линт фронта: `cd frontend && npm run lint` (ESLint 10, flat config `frontend/eslint.config.js`: `@eslint/js` + `eslint-plugin-vue` flat/recommended, правила стиля перенесены из PHP-проекта — 4 пробела, без `;`, одинарные кавычки, `[ a, b ]`, `{ a }`). `npm run lint:fix` — автоисправление. О правилах `vue/max-attributes-per-line`, `vue/singleline-html-element-content-newline`, `vue/no-v-html` — см. комментарии в конфиге (отключены осознанно).
- Vite dev: `cd frontend && npm run dev`. FastAPI сам определяет запущенный dev-сервер (`CALLS_VITE_DEV_AUTODETECT`, порты `CALLS_VITE_DEV_PORTS`, по умолчанию 127.0.0.1:5173, проба TCP + `/@vite/client`, кэш 2 с) и отдаёт страницу с `/@vite/client` и `resources/js/app.js` с dev-сервера — собранный манифест и `/build/*.css` не подключаются, CSS приходит через HMR. Явный `CALLS_VITE_DEV_SERVER` нужен для Docker/нестандартного порта; `public/hot` больше не используется, но `CALLS_VITE_HOT_FILE` поддержан для совместимости. В production автоопределение выключено. Хост dev-сервера в HTML берётся из запроса (доступ по LAN), origin для CSS url() задаётся через `VITE_DEV_ORIGIN`.
- Настройки: env с префиксом `CALLS_` (`CALLS_DATABASE_URL`, `CALLS_AUTH_MODE=local|ldap`, `CALLS_SESSION_SECRET`, `CALLS_SPEECH_ANALYZER_URL`, `CALLS_NOVOFON_*`, `CALLS_B24_*`, `CALLS_SMTP_*`).
- Аутентификация: форма входа предлагает «Автоматически / Локально / LDAP» (`auth_mode` в `POST /auth/login`). В `auto` локальный `CALLS_LOCAL_ADMIN_USER/PASSWORD` проверяется всегда, остальные — через LDAP при `AUTH_MODE=ldap`; `local` — только локальный admin; `ldap` — только LDAP (bind по `sAMAccountName`). Сессия — HttpOnly cookie. Войти могут только `is_moderator` или `is_admin`; остальным `/auth/login` отвечает 403.
- Webhooks: `/novofon/webhook/{incoming,outgoing,start,end,finish,lost,record}`; идемпотентность по `webhook_events(call_session_id,event_type)`.
- Поток распознавания: webhook `record` ставит запись в speech-analyzer; после анализа `TaskProcessor` вызывает `POST /internal/speech/recording-ready`, и calls-web обновляет `calls.conversation`/`tags`. Часовой `speech.sync_tags` — только выключенный fallback.
- Статус распознавания в списке звонков: `POST /admin/calls` обогащает каждый звонок полем `speech_status` одним пакетным запросом `POST /recordings/statuses` (таймаут `CALLS_SPEECH_STATUS_TIMEOUT`, по умолчанию 3 с; при недоступном анализаторе — fallback по `speech_id`/`analyze_finished`). Точечно — `GET /admin/speech/conversations/{call_id}/status`.
- Карточка звонка для UI: `GET /admin/speech/conversations/{call_id}` отдаёт `data.call` (полный `serialize_call`), `data.conversation` (реплики или `[]`), `data.has_conversation`, `data.speech_status`, `data.recording_id`, `data.speech_error`. Работает и без `speech_id` — тогда `speech_status=not_queued`, диалог пустой.
- Планировщик: APScheduler + `scheduled_jobs`/`job_runs`; админ-страница `/settings/scheduler` (Vue) и API `/admin/scheduler/*`; pause/resume, run now, cron, история. Включается `CALLS_ENABLE_SCHEDULER=true`; таблицы — `alembic -c calls_alembic.ini upgrade head`.
- Логи вебхуков: JSON-lines в `CALLS_WEBHOOK_LOG_FILE` (по умолчанию `logs/webhooks.log`), `RotatingFileHandler` (`CALLS_WEBHOOK_LOG_MAX_BYTES`, `CALLS_WEBHOOK_LOG_BACKUPS`). Админ-страница `/settings/logs`, API `/admin/logs/webhooks`; UI опрашивает с интервалом 10/30/60/300 сек.
- Исходящие вебхуки пользователей: страница `/webhooks` (`WebhooksPage.vue`, пункт меню «Вебхуки»), API `/webhooks/settings` и `/webhooks/deliveries` (каждый пользователь видит только своё; `require_moderator`). Один URL на пользователя + галочки событий Новофона (`incoming/outgoing/start/end/finish/lost/record`). В `api/webhooks.py::_dispatch` после успешного `handle_event` и до commit создаются строки `webhook_deliveries` (`services/outbound_webhooks.py::enqueue_for_event`), воркер `outbound_webhooks` (`services/outbound_webhook_worker.py`) шлёт обычный POST JSON без подписи с `X-Webhook-Id`/`X-Webhook-Event`, ретраи с backoff; payload — `delivery_id`, `event`, `call_id`, `call_session_id`, `call` (снимок из БД), `data` (оригинальный payload Новофона). Таблицы `webhook_subscriptions`, `webhook_deliveries` (миграция `c2d3e4f5a6b7`); env `CALLS_OUTBOUND_WEBHOOK_*`.
- Настройки — отдельная группа роутов `/settings` (`name: settings`) с детьми `settings.scheduler`, `settings.logs`, `settings.workers`, `settings.users`. `SettingsPage.vue` содержит `VTabs` + `RouterView`; в сайдбаре один пункт `:to="{name:'settings'}"`, только для `is_admin`. Роут `/settings` защищён `meta.requiresAdmin` и guard'ом в `router.js`.
- В Vue-разметке не пишем русский текст: все подписи через `$t('key')`, переводы в `frontend/resources/lang/ru.json`. После изменения фронта — `cd frontend && npm run build` (пишет в `calls_web/static/build`).
- `ru.json` — UTF-8 без BOM. Не пропускайте его через PowerShell here-string/pipe без `-X utf8`/`-Encoding UTF8`: кириллица молча превращается в `?`. Правьте файл напрямую и проверяйте `json.loads` + отсутствие значений из одних `?`; после правки пересобирайте фронт.
- Единое оформление страниц: каждая страница роутера оборачивается в `chunks/PageWrapper.vue` — он задаёт фон рабочей области, отступы (`padding`, по умолчанию 4) и минимальную высоту под шапкой. `DefaultPage.vue` содержит только `<VMain><RouterView /></VMain>`; прокрутка — нативная (`simplebar`/perfect-scrollbar не используем). Дочерние страницы `settings.*` (Scheduler/Logs/Workers/Users) обёртку не дублируют — её даёт `SettingsPage.vue`.
- `VAppBar`/`VNavigationDrawer`/`VMain` размещайте прямо в `VApp`, без промежуточного `<VLayout>`: вложенный layout в Vuetify 4 делает его элементы `position: absolute` относительно него, и шапка/панели начинают скроллиться вместе со страницей (`VLayout` — только для вложенных раскладок). `VNavigationDrawer` с `temporary` внутри `VApp` получает `position: fixed`; если он телепортится в `body`, injection layout при этом сохраняется.
- Воркеры регистрируются универсально через `register_worker(key, title_key, description_key, log_file, status_provider)` в `main.py`. Новый фоновый сервис должен иметь метод `status()` и писать через `worker_log(channel, message)`. Логи: `logs/<channel>.log` с ротацией (`WORKER_LOG_DIR`, `WORKER_LOG_MAX_BYTES`, `WORKER_LOG_BACKUPS`). API: `/admin/workers`, `/admin/workers/{key}/logs`; UI — вкладка Workers в настройках.
- Поисковая модель: все scope-фильтры необязательны (`employees`, `departments`, `numbers`, `scenarios`, `operations`). Можно сохранить модель только с сотрудниками или только с номером; пустые массивы не фильтруют. Дополнительно: `direction`, `is_internal`, `call_status`, `only_recorded`. `employees_ids` из UI перекрывает `search.employees`; если пусто — используется сохранённый список сотрудников. Department-фильтр идёт через `Employee.user_id -> User.department`.
- Команды: `python -m calls_web.cli --help`; основные: `import-legacy`, `sync-virtual-numbers`, `check-unique-lost`, `sync-speech-tags`, `notify-searches`, `operator-workload`, `sync-bitrix-users`, `sync-ldap-users`, `scheduler`.
- `calls_web` по умолчанию использует ту же PostgreSQL, что speech-analyzer (`DB_*`); `CALLS_DATABASE_URL` задаёт отдельную БД. Alembic version table отдельная: `calls_alembic_version`.
- В production (`CALLS_APP_ENV=production` или общий `APP_MODE=production`) миграции calls-web применяются автоматически при старте приложения (`calls_web/migrations_runner.py`); `CALLS_AUTO_CREATE_TABLES` в production игнорируется. Для существующей БД без `calls_alembic_version` runner ставит baseline (`3c6ac6b5f961` или `2da51c0e8e17`) и затем `upgrade head`.
- В development схему создаёт `CALLS_AUTO_CREATE_TABLES=true` (create_all) или команда `python -m calls_web.cli migrate` (принудительный `upgrade head`).
- PDF карточки звонка: `GET /admin/calls/{id}/pdf` (`calls_web/services/pdf.py`, ReportLab); кнопка скачивания — в `CallSpeech.vue`. Шрифты с кириллицей лежат в `calls_web/static/fonts` (Noto Sans, OFL).
- Тесты: `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v`.

### Отчёты

- Страница `/reports` (`ReportsPage.vue`) и API `/admin/reports/*` (`calls_web/api/reports.py`, `calls_web/services/reporting.py`). Отчёты строятся **только в рамках выбранной поисковой модели**: используется тот же `get_calls()`, поэтому «менеджер» в отчёте — сотрудник из `search.employees`, а не пользователь с доступом.
- Отчёты: `quality` (качество по менеджерам), `standards` (стандарты разговора), `workload` (нагрузка и SLA), `lost` (потери), `coverage` (качество данных). Общий payload — как у `CallsFilter`: `active_search_id`, `range`, `direction`, `status`, `is_internal`, `employees_ids`, `granularity` (`day`/`week`).
- Проблемность тега: `problem_score = 0` — положительный, `1–3` — низкий, `4–5` — средний, `6–8` — высокий, `9–10` — критичный. Балл звонка: `100 - max_score*6 - max(0, negative_tags-1)*4`, не ниже 0. Считаются только теги типа `operator`/`both`; клиентские риски показываются отдельно.
- `problem_score` берётся из таблицы `dictionaries` при построении отчёта; при синхронизации тегов он также сохраняется в `calls.tags` (кэш словарей в `services/speech.py`). Изменение оценки в словаре меняет отчёты без миграции.
- «Проанализировано» = `analyze_finished` или непустые `tags`; «Оценено тегами» — есть хотя бы один тег с `problem_score`. Доли проблемных/положительных звонков и средний балл считаются по звонкам с оценёнными тегами. Рейтинг считается показательным при `MIN_ANALYZED_CALLS = 10` оценённых звонков; в таблицах выводится предупреждение «Мало данных».
- «Потеря» в отчётах — только неотвеченный **входящий** (`lost` + `direction=in`); неудачные исходящие и внутренние в KPI не попадают. «Уникальная потеря» — потерянный входящий, который за 24 ч не закрылся ни принятым входящим с того же номера, ни успешным перезвоном сотрудника из `employee_ids` звонка (`received` или заполненный `answer_time`). Проценты считаются от входящих потерь. Логика — `calls_web/services/unique_lost.py`, задание `calls.unique_lost` (по умолчанию включено, в UI — `/settings/scheduler`).
- Графики — ECharts через универсальный `chunks/ReportChart.vue`; таблицы — `VTable`. Подписи только через `$t`, переводы — `frontend/resources/lang/ru.json`. У каждого отчёта есть описание в `VAlert`.
- В карточке звонка `CallSpeech.vue` два таба: «Расшифровка» и «Статистика звонка» (`chunks/CallStatistics.vue`). Статистика считается на клиенте по `call.tags` и `conversation.analysis.highlights`: балл качества, уровни тегов, теги в разговоре, хронология и баланс речи. `problem_score` берётся из `getDictionaries`, при отсутствии — из снимка тега.
- Пользовательское описание всех отчётов, графиков и правил чтения — `REPORTS.md` в корне репозитория.

### Аналитические дашборды

- Страница `/analytics` (`AnalyticsPage.vue`, пункт меню под «Дашбордом») и API `/admin/analytics/*` (`calls_web/api/analytics.py`). У пользователя может быть несколько дашбордов; виджет = одна поисковая модель + тип графика + период (`hour`, `day`, `week`, `days` до 365) + ширина.
- Каталог типов графиков и SQL-агрегации — `calls_web/services/analytics.py`. Условия поисковой модели берутся из общей `build_call_conditions()` в `services/calls.py`. В браузер возвращаются только сгруппированные корзины (`POST /admin/analytics/render` для всего дашборда, `POST /admin/analytics/preview` для предпросмотра).
- Периоды: час — шаг 5 минут, день — шаг час, неделя — шаг день, `X дней` — шаг день (при `X > 60` — неделя). Время локальное naive, неделя с понедельника.
- Метрики качества/тегов в PostgreSQL считаются SQL-агрегацией по JSON `tags` с join на `dictionaries`; для SQLite (тесты) — Python-fallback без поля `conversation`.
- Таблицы `analytics_dashboards` и `analytics_widgets` (миграции `9a7c3e1b2f4d` и `b1e2f3a4c5d6`, поле `rows`); старые `user_dashboards`/`dashboard_panels` не меняются. Автообновление страницы (`Выкл / 30с / 1м / 5м / 15м`) хранится в `localStorage`, при скрытой вкладке не выполняется.
- Сетка дашборда: 12 колонок, `cols` — ширина (`1..12`), `rows` — высота в шагах по 40px (`5..30`, gap 12px). Плитки перетаскиваются через `vuedraggable` (SortableJS, Vue 3) за ручку `mdi-drag`; порядок сохраняется `PUT /admin/analytics/dashboards/{id}/layout`, размер — `PUT /admin/analytics/widgets/{id}` (`cols`, `rows`) после ресайза за угол. `ReportChart` и `ChartItem` используют `ResizeObserver`, чтобы ECharts перерисовывался при изменении контейнера.

### Пользователи, LDAP и роли

- `calls_web/services/ldap.py` — единая интеграция: `find_user`, `authenticate` (bind от имени пользователя), `iter_users` (постраничный `paged_search`), `sync_users`, `upsert_user`.
- Логин — `sAMAccountName`. `AUTH_MODE=local` — только локальный admin; `AUTH_MODE=ldap` — локальный admin (break-glass) + LDAP. Пароли в БД не хранятся.
- Роли назначаются **вручную** супер-админом в `/settings/users` (API `/admin/users`): `is_moderator` — всё, кроме раздела «Настройки»; `is_admin` — всё, включая настройки и управление пользователями. Синхронизация и вход роли не меняют. `CALLS_LDAP_ADMIN_GROUP_DN` устарел и не используется.
- Войти могут только менеджеры и супер-админы; LDAP-пользователь без ролей получает 403 на `/auth/login` (строка в `users` при этом создаётся/обновляется).
- Задание `ldap.sync_users` в планировщике (cron по умолчанию `0 4 * * *`) и команда `python -m calls_web.cli sync-ldap-users`. При первом создании включается только если `AUTH_MODE=ldap` и LDAP настроен. Ручной запуск — кнопка в «Пользователи» или планировщик.
- Env: `CALLS_LDAP_SERVER/PORT/USE_SSL/BIND_DN/BIND_PASSWORD/BASE_DN/USERS_BASE_DN/TIMEOUT`, `CALLS_LDAP_USER_FILTER`, `CALLS_LDAP_SYNC_FILTER` (по умолчанию AD-фильтр без disabled-учёток), `CALLS_LDAP_SYNC_PAGE_SIZE`, `CALLS_LDAP_SYNC_DEACTIVATE_MISSING`. Поддержаны legacy-имена `LDAP_DEFAULT_*`/`LDAP_USERS_BASE_DN` из старого Laravel `.env`.
- Синхронизация не затирает непустые поля пустыми атрибутами AD, сохраняет `bitrix_id` и роли, снимает `deleted_at` при повторном появлении. Отсутствующие в AD (при `DEACTIVATE_MISSING=true`) помечаются `deleted_at`, но только пользователи с заполненным `dn`; локальный admin и ручные записи не трогаются. Пустой ответ LDAP — ошибка без массовой деактивации.
- Локальный admin и текущий пользователь не могут менять себе роли (защита от потери доступа).

## Термины и замена ASR-искажений

- `terms` (speech-analyzer DB, миграция `f3c1d2e4a5b6`): `canonical` + `aliases` (JSON) + `auto_match` + `is_active`.
- `classes/term_normalizer.py` приводит текст к канону до разметки: exact → normalized (pymorphy3) → phonetic (согласный скелет + RapidFuzz ≥ 85 для незнакомых слов). Позиции замен хранятся в `conversation.analysis.corrections`, подсветка указывает на оригинальное слово.
- API: `/terms` (CRUD), `POST /terms/preview`, `POST /terms/reanalyze`; в UI — пункт «Термины» (`/terms`), прокси `/admin/speech/terms`.
- `calls.conversation` заполняется исправленным текстом (`analysis.corrected_text`), оригинал остаётся в `recording.conversation`/`conversation.text`.
- Импорт: `python -m calls_web.cli import-dictionaries --replace --reanalyze`, `python -m calls_web.cli import-terms --replace --reanalyze`; данные — `data/dictionaries.json`, `data/terms.json`.
- Изменения терминов не запускают переанализ автоматически: используйте кнопку в UI или CLI `reanalyze` (по умолчанию только словари, без ASR).

## Данные

- `recordings.conversation` — JSON `[{speaker,text,start_time,end_time}]`.
- `conversations` — строка на реплику, `analysis` — JSON с highlights/matched_phrases.
- Temp-файлы: системный temp + `./tmp/`, удаляются `cleanup_temp_files()`; имена с UUID.
