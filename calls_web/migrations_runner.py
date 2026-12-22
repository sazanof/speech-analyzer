"""Запуск Alembic-миграций calls-web.

В production миграции применяются автоматически при старте приложения.
В development схему по-прежнему можно создать через CALLS_AUTO_CREATE_TABLES
или командой `python -m calls_web.cli migrate`.
"""
import logging
from pathlib import Path
from typing import Optional

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from calls_web.database import engine
from calls_web.settings import settings

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "calls_alembic.ini"

VERSION_TABLE = "calls_alembic_version"
BASELINE_INITIAL = "2da51c0e8e17"
BASELINE_SCHEDULER = "3c6ac6b5f961"


def should_run_migrations() -> bool:
    return settings.is_production


def get_alembic_config() -> Config:
    config = Config(str(CONFIG_PATH))
    config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)
    # Приложение уже настроило logging: не даём Alembic переконфигурировать
    # root-логгер и отключать существующие логгеры (calls_web.webhooks и др.).
    config.attributes["configure_logger"] = False
    return config


def _detect_baseline() -> Optional[str]:
    """Определяет ревизию для БД, созданной через create_all до Alembic.

    Иначе `upgrade head` попытается создать уже существующие таблицы.
    """
    with engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())

    if VERSION_TABLE in tables:
        return None
    if "searches" not in tables:
        # Пустая БД: применяем всю цепочку с нуля.
        return None
    if {"scheduled_jobs", "job_runs"} <= tables:
        return BASELINE_SCHEDULER
    return BASELINE_INITIAL


def run_migrations(force: bool = False) -> None:
    """Применяет миграции calls-web.

    force=True — запустить независимо от APP_ENV (CLI/локальная БД).
    """
    if not force and not should_run_migrations():
        logger.debug("calls-web migrations skipped: APP_ENV=%s", settings.APP_ENV)
        return

    config = get_alembic_config()
    baseline = _detect_baseline()
    if baseline:
        logger.warning(
            "calls-web schema exists without %s; stamping baseline %s",
            VERSION_TABLE,
            baseline,
        )
        command.stamp(config, baseline)

    logger.info("Applying calls-web migrations...")
    command.upgrade(config, "head")
    logger.info("calls-web migrations applied")
