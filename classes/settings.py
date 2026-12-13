import ipaddress
from typing import List
from urllib.parse import quote_plus

from pydantic import PostgresDsn
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Настройки БД с дефолтными значениями (для разработки)
    APP_MODE: str = "development"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_SERVER: str = "localhost"
    DB_PORT: int = 5432
    DB_DB: str = "speech-analyzer"
    API_ROOT: str = "/api"

    # Настройки IP-фильтрации
    ALLOWED_IPS: str = "127.0.0.1,::1,localhost"
    TRUSTED_PROXIES: str = ""
    ENABLE_IP_WHITELIST: bool = False

    # Логирование
    LOG_LEVEL: str = "DEBUG"
    WHISPER_LOG_LEVEL: str = "INFO"

    # Whisper / распознавание
    WHISPER_MODEL: str = "medium"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"
    WHISPER_LANGUAGE: str = "ru"
    WHISPER_BEAM_SIZE: int = 1
    WHISPER_VAD: bool = True
    WHISPER_CPU_THREADS: int = 0
    WHISPER_DOWNLOAD_ROOT: str | None = None

    # Загрузка аудио
    DOWNLOAD_CONNECT_TIMEOUT: int = 10
    DOWNLOAD_READ_TIMEOUT: int = 60

    # Обратный callback в calls_web после завершения анализа
    CALLS_WEB_URL: str = "http://127.0.0.1:8000"
    CALLS_WEB_TOKEN: str = ""
    CALLS_WEB_TIMEOUT: int = 10

    # Логи фоновых воркеров: logs/<channel>.log
    WORKER_LOG_ENABLED: bool = True
    WORKER_LOG_DIR: str = "logs"
    WORKER_LOG_MAX_BYTES: int = 10 * 1024 * 1024
    WORKER_LOG_BACKUPS: int = 10

    # Преобразуем строки в списки IP/сетей
    @property
    def allowed_networks(self) -> List:
        """Возвращает список разрешенных IP-адресов и сетей"""
        return self._parse_ip_list(self.ALLOWED_IPS)

    @property
    def trusted_proxies_list(self) -> List:
        """Возвращает список доверенных прокси"""
        return self._parse_ip_list(self.TRUSTED_PROXIES)

    def _parse_ip_list(self, ip_list: str) -> List:
        """Парсит строку с IP-адресами в список объектов"""
        networks = []
        for ip in ip_list.split(","):
            ip = ip.strip()
            if not ip:
                continue
            try:
                if '/' in ip:
                    networks.append(ipaddress.ip_network(ip, strict=False))
                else:
                    networks.append(ipaddress.ip_address(ip))
            except ValueError:
                networks.append(ip)  # для hostnames like localhost
        return networks

    # Автоматически создаем DSN строку
    @property
    def database_url(self) -> PostgresDsn:
        encoded_password = quote_plus(self.DB_PASSWORD)
        return PostgresDsn.build(
            scheme="postgresql",
            username=self.DB_USER,
            password=encoded_password,
            host=self.DB_SERVER,
            port=self.DB_PORT,
            path=self.DB_DB,
        )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        # .env is shared with calls_web (CALLS_* keys); ignore unrelated variables.
        extra = "ignore"


# Создаем экземпляр настроек
settings = Settings()
