from pydantic_settings import BaseSettings, SettingsConfigDict

from classes.settings import settings as speech_settings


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
    LDAP_BIND_DN: str = ""
    LDAP_BIND_PASSWORD: str = ""
    LDAP_BASE_DN: str = ""
    LDAP_USER_FILTER: str = "(sAMAccountName={username})"
    LDAP_ADMIN_GROUP_DN: str = ""

    SPEECH_ANALYZER_URL: str = "http://127.0.0.1:8000"
    SPEECH_TIMEOUT: int = 15
    SPEECH_MIN_DURATION: int = 15

    NOVOFON_API_URL: str = "https://dataapi-jsonrpc.novofon.ru/v2.0"
    NOVOFON_API_KEY: str = ""
    NOVOFON_API_APP_ID: str = ""
    NOVOFON_ALLOWED_IPS: str = ""
    TRUST_PROXY_HEADERS: bool = False

    B24_WEBHOOK: str = ""
    B24_VERIFY_SSL: bool = False

    MAIL_FROM: str = "calls@localhost"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 25
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = False

    UI_DIR: str = "calls_web/static"

    # Vite dev mode. When set (or when a Laravel public/hot file is found),
    # the UI is loaded from the Vite dev server instead of the built manifest.
    VITE_DEV_SERVER: str = ""
    VITE_HOT_FILE: str = ""
    VITE_ENTRY: str = "resources/js/app.js"


settings = CallsSettings()
