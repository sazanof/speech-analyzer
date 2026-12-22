import logging
from dataclasses import dataclass
from typing import Callable

from sqlmodel import Session, select

from calls_web.database import session_scope
from calls_web.models import Call, ScheduledJob
from calls_web.services import ldap
from calls_web.services.bitrix import BitrixClient, BitrixError
from calls_web.services.novofon_api import sync_all
from calls_web.services.reports import send_operator_workload, send_search_reports
from calls_web.services.speech import enqueue_recording, sync_call_speech_data
from calls_web.services.unique_lost import check_unique_lost
from calls_web.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class JobDefinition:
    key: str
    title: str
    description: str
    default_cron: str
    handler: Callable[[], object]
    timeout_seconds: int = 3600
    allow_manual_run: bool = True
    enabled_by_default: bool = True


def _novofon_sync():
    with session_scope() as session:
        return sync_all(session)


def _unique_lost():
    with session_scope() as session:
        return {"processed": check_unique_lost(session)}


def _sync_speech_tags():
    with session_scope() as session:
        count = 0
        for call in session.exec(
            select(Call).where(Call.speech_id.is_not(None), Call.analyze_finished.is_(False))
        ).all():
            if sync_call_speech_data(session, call):
                count += 1
        return {"synced": count}


def _enqueue_pending_speech():
    with session_scope() as session:
        count = 0
        for call in session.exec(
            select(Call).where(
                Call.speech_id.is_(None),
                Call.call_record_file.is_not(None),
                Call.analyze_finished.is_(False),
            )
        ).all():
            if enqueue_recording(session, call):
                count += 1
        return {"queued": count}


def _search_reports():
    with session_scope() as session:
        return {"sent": send_search_reports(session)}


def _operator_workload():
    with session_scope() as session:
        return {"sent": send_operator_workload(session)}


def _bitrix_sync():
    with session_scope() as session:
        try:
            return BitrixClient().sync_users(session)
        except BitrixError as exc:
            logger.warning("Bitrix sync failed: %s", exc)
            raise


def _ldap_sync():
    with session_scope() as session:
        try:
            return ldap.sync_users(session)
        except ldap.LdapError as exc:
            logger.warning("LDAP sync failed: %s", exc)
            raise


JOBS: dict[str, JobDefinition] = {
    "novofon.sync": JobDefinition(
        key="novofon.sync",
        title="Синхронизация Novofon",
        description="Номера, сценарии, операции, статусы, сотрудники и группы.",
        default_cron="0 */4 * * *",
        handler=_novofon_sync,
        timeout_seconds=1800,
    ),
    "calls.unique_lost": JobDefinition(
        key="calls.unique_lost",
        title="Уникальные пропущенные",
        description="Проверка повторных звонков и перезвонов за сутки.",
        default_cron="*/30 * * * *",
        handler=_unique_lost,
        timeout_seconds=900,
    ),
    "speech.sync_tags": JobDefinition(
        key="speech.sync_tags",
        title="Транскрипты и теги (fallback)",
        description="Резервная обратная синхронизация, если callback из speech-analyzer не дошёл.",
        default_cron="0 * * * *",
        handler=_sync_speech_tags,
        timeout_seconds=1800,
        # Основной путь — callback /internal/speech/recording-ready после анализа.
        enabled_by_default=False,
    ),
    "speech.enqueue_pending": JobDefinition(
        key="speech.enqueue_pending",
        title="Повторная постановка в распознавание",
        description="Дослать записи, для которых не создался speech_id.",
        default_cron="*/10 * * * *",
        handler=_enqueue_pending_speech,
        timeout_seconds=600,
    ),
    "reports.search_daily": JobDefinition(
        key="reports.search_daily",
        title="Ежедневный отчёт по поискам",
        description="Excel-отчёт по сохранённым поискам с уведомлениями.",
        default_cron="0 9 * * *",
        handler=_search_reports,
        timeout_seconds=1800,
    ),
    "reports.operator_workload": JobDefinition(
        key="reports.operator_workload",
        title="Нагрузка операторов",
        description="Отчёт по входящим и исходящим звонкам операторов.",
        default_cron="0 10,14,18 * * *",
        handler=_operator_workload,
        timeout_seconds=900,
    ),
    "reports.operator_workload_late": JobDefinition(
        key="reports.operator_workload_late",
        title="Нагрузка операторов (вечер)",
        description="Дополнительный вечерний отчёт.",
        default_cron="50 23 * * *",
        handler=_operator_workload,
        timeout_seconds=900,
    ),
    "bitrix.sync_users": JobDefinition(
        key="bitrix.sync_users",
        title="Синхронизация Bitrix24",
        description="Обновить bitrix_id пользователей по email.",
        default_cron="0 3 * * *",
        handler=_bitrix_sync,
        timeout_seconds=1800,
    ),
    "ldap.sync_users": JobDefinition(
        key="ldap.sync_users",
        title="Синхронизация LDAP",
        description="Импорт пользователей из Active Directory и обновление профилей. Роли не меняются.",
        default_cron="0 4 * * *",
        handler=_ldap_sync,
        timeout_seconds=1800,
        # Включается при первом создании, только если LDAP реально настроен.
        enabled_by_default=False,
    ),
}


def seed_jobs(session: Session) -> None:
    """Create missing job rows without overwriting admin edits."""
    for definition in JOBS.values():
        job = session.exec(
            select(ScheduledJob).where(ScheduledJob.key == definition.key)
        ).first()
        if job is None:
            enabled = definition.enabled_by_default
            if definition.key == "ldap.sync_users":
                enabled = settings.AUTH_MODE.lower() == "ldap" and settings.ldap_configured
            session.add(
                ScheduledJob(
                    key=definition.key,
                    title=definition.title,
                    description=definition.description,
                    cron=definition.default_cron,
                    enabled=enabled,
                    timeout_seconds=definition.timeout_seconds,
                    allow_manual_run=definition.allow_manual_run,
                )
            )
        else:
            changed = False
            if job.title != definition.title:
                job.title = definition.title
                changed = True
            if job.description != definition.description:
                job.description = definition.description
                changed = True
            if job.allow_manual_run != definition.allow_manual_run:
                job.allow_manual_run = definition.allow_manual_run
                changed = True
            if changed:
                session.add(job)
    session.commit()
