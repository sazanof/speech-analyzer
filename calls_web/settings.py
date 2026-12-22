import os

from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict

from classes.settings import settings as speech_settings

_LEGACY_ENV = dotenv_values(".env")


class CallsSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CALLS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_NAME: str = "Calls"
    APP_ENV: str = "development"
    # By default the merged app shares the speech-analyzer PostgreSQL database.
    # Set CALLS_DATABASE_URL to use a separate database.
    DATABASE_URL: str = str(speech_settings.database_url)
    AUTO_CREATE_TABLES: bool = True
    ENABLE_SCHEDULER: bool = False
    LEGACY_MYSQL_URL: str = ""

    SESSION_SECRET: str = "dev-secret-change-me"
    SESSION_COOKIE: str = "calls_session"
    SESSION_MAX_AGE: int = 86400

    AUTH_MODE: str = "local"  # local | ldap
    LOCAL_ADMIN_USER: str = "admin"
    LOCAL_ADMIN_PASSWORD: str = "admin"

    LDAP_SERVER: str = ""
    LDAP_PORT: int = 389
    LDAP_USE_SSL: bool = False
    LDAP_TIMEOUT: int = 5
    LDAP_BIND_DN: str = ""
    LDAP_BIND_PASSWORD: str = ""
    LDAP_BASE_DN: str = ""
    LDAP_USER_FILTER: str = "(sAMAccountName={username})"
    # Синхронизация пользователей: где искать и кого импортировать.
    LDAP_USERS_BASE_DN: str = ""
    LDAP_SYNC_FILTER: str = "(&(objectCategory=person)(objectClass=user)(sAMAccountName=*)(!(userAccountControl:1.2.840.113556.1.4.803:=2)))"
    LDAP_SYNC_PAGE_SIZE: int = 500
    LDAP_SYNC_DEACTIVATE_MISSING: bool = True
    # Устарело: роли (is_moderator/is_admin) назначаются вручную в UI.
    LDAP_ADMIN_GROUP_DN: str = ""

    # Пусто — вычисляется из общего APP_PORT (http://127.0.0.1:<APP_PORT>).
    SPEECH_ANALYZER_URL: str = ""
    SPEECH_TIMEOUT: int = 15
    # Короткий таймаут для обогащения списка звонков статусами распознавания:
    # недоступный анализатор не должен тормозить выдачу.
    SPEECH_STATUS_TIMEOUT: float = 3.0
    SPEECH_MIN_DURATION: int = 15
    INTERNAL_TOKEN: str = ""

    NOVOFON_API_URL: str = "https://dataapi-jsonrpc.novofon.ru/v2.0"
    NOVOFON_API_KEY: str = ""
    NOVOFON_API_APP_ID: str = ""
    NOVOFON_ALLOWED_IPS: str = ""
    TRUST_PROXY_HEADERS: bool = False

    # Webhook access log (JSON lines, size rotation)
    WEBHOOK_LOG_ENABLED: bool = True
    WEBHOOK_LOG_FILE: str = "logs/webhooks.log"
    WEBHOOK_LOG_MAX_BYTES: int = 10 * 1024 * 1024
    WEBHOOK_LOG_BACKUPS: int = 10
    WEBHOOK_LOG_LIMIT: int = 500

    B24_WEBHOOK: str = ""
    B24_VERIFY_SSL: bool = False

    MAIL_FROM: str = "calls@localhost"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 25
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = False

    # Исходящие вебхуки пользователям (обычный POST JSON)
    OUTBOUND_WEBHOOK_TIMEOUT: float = 10.0
    OUTBOUND_WEBHOOK_MAX_ATTEMPTS: int = 5
    OUTBOUND_WEBHOOK_RETRY_DELAYS: str = "60,300,900,3600,21600"
    OUTBOUND_WEBHOOK_POLL_INTERVAL: float = 5.0

    UI_DIR: str = "calls_web/static"

    # Vite dev mode. When set (or when a Laravel public/hot file is found, or
    # when a running dev server is auto-detected), the UI is loaded from the
    # Vite dev server instead of the built manifest.
    VITE_DEV_SERVER: str = ""
    VITE_HOT_FILE: str = ""
    VITE_ENTRY: str = "resources/js/app.js"
    # Автоопределение запущенного `npm run dev`: TCP+HTTP проба портов.
    # Никогда не включается в production.
    VITE_DEV_AUTODETECT: bool = True
    VITE_DEV_HOST: str = "127.0.0.1"
    VITE_DEV_PORTS: str = "5173"

    @property
    def is_production(self) -> bool:
        """Production задаётся CALLS_APP_ENV или общим APP_MODE (speech-analyzer)."""
        return (
            self.APP_ENV.lower() == "production"
            or speech_settings.APP_MODE.lower() == "production"
        )

    @property
    def ldap_users_base_dn(self) -> str:
        """База для поиска пользователей: LDAP_USERS_BASE_DN или общий LDAP_BASE_DN."""
        return self.LDAP_USERS_BASE_DN or self.LDAP_BASE_DN

    @property
    def ldap_configured(self) -> bool:
        return bool(self.LDAP_SERVER and self.ldap_users_base_dn)

    def model_post_init(self, __context) -> None:
        """Accept legacy PHP-style env names during the migration."""
        aliases = {
            "NOVOFON_API_KEY": "NOVOFON_API_KEY",
            "NOVOFON_API_APP_ID": "NOVOFON_API_APP_ID",
            "NOVOFON_ALLOWED_IPS": "NOVOFON_API_ALLOWED_IPS",
            "B24_WEBHOOK": "B24_WEBHOOK",
            "SMTP_HOST": "MAIL_HOST",
            "SMTP_USER": "MAIL_USERNAME",
            "SMTP_PASSWORD": "MAIL_PASSWORD",
        }
        for field, legacy in aliases.items():
            if getattr(self, field):
                continue
            value = os.getenv(legacy) or _LEGACY_ENV.get(legacy)
            if value:
                setattr(self, field, value)
        self._apply_legacy_ldap_aliases()
        if not self.SPEECH_ANALYZER_URL:
            self.SPEECH_ANALYZER_URL = f"http://127.0.0.1:{speech_settings.APP_PORT}"

    def _apply_legacy_ldap_aliases(self) -> None:
        """Подхватывает LDAP_* из старого Laravel-конфига (без префикса CALLS_)."""

        def legacy(name: str) -> str | None:
            value = os.getenv(name) or _LEGACY_ENV.get(name)
            if value is None:
                return None
            value = str(value).strip()
            return value or None

        def as_bool(value: str) -> bool:
            return value.strip().lower() in {"1", "true", "yes", "on"}

        if not self.LDAP_SERVER:
            hosts = legacy("LDAP_DEFAULT_HOSTS")
            if hosts:
                self.LDAP_SERVER = hosts.replace(";", ",").split(",")[0].strip()
        if not self.LDAP_BIND_DN:
            value = legacy("LDAP_DEFAULT_USERNAME")
            if value:
                self.LDAP_BIND_DN = value
        if not self.LDAP_BIND_PASSWORD:
            value = legacy("LDAP_DEFAULT_PASSWORD")
            if value:
                self.LDAP_BIND_PASSWORD = value
        if not self.LDAP_BASE_DN:
            value = legacy("LDAP_DEFAULT_BASE_DN")
            if value:
                self.LDAP_BASE_DN = value
        if not self.LDAP_USERS_BASE_DN:
            value = legacy("LDAP_USERS_BASE_DN")
            if value:
                self.LDAP_USERS_BASE_DN = value
        if not self.LDAP_ADMIN_GROUP_DN:
            value = legacy("LDAP_ADMIN_BASE")
            if value:
                self.LDAP_ADMIN_GROUP_DN = value
        if self.LDAP_PORT == 389:
            value = legacy("LDAP_DEFAULT_PORT")
            if value:
                try:
                    self.LDAP_PORT = int(value)
                except ValueError:
                    pass
        if self.LDAP_TIMEOUT == 5:
            value = legacy("LDAP_DEFAULT_TIMEOUT")
            if value:
                try:
                    self.LDAP_TIMEOUT = int(value)
                except ValueError:
                    pass
        if not self.LDAP_USE_SSL:
            value = legacy("LDAP_DEFAULT_SSL")
            if value:
                self.LDAP_USE_SSL = as_bool(value)


settings = CallsSettings()
