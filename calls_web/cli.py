from classes.console import configure_utf8_stdio

configure_utf8_stdio()

import json
import logging
from pathlib import Path

import typer
from sqlalchemy import text, update
from sqlmodel import select

from calls_web.database import create_db_and_tables, session_scope
from calls_web.migrations_runner import run_migrations
from calls_web.models import Call
from database.database import write_session
from entities.dictionary_entity import DictionaryEntity
from entities.enums.recording_task_status import RecordingTaskStatus
from entities.recording_entity import RecordingEntity
from entities.term_entity import TermEntity
from calls_web.services import ldap as ldap_service
from calls_web.services.bitrix import BitrixClient, BitrixError
from calls_web.services.import_legacy import import_legacy
from calls_web.services.novofon_api import sync_all
from calls_web.services.notifications import process_due_notifications, retry_failed_notifications
from calls_web.services.reports import send_operator_workload, send_search_reports
from calls_web.services.speech import sync_call_speech_data
from calls_web.services.unique_lost import check_unique_lost
from calls_web.scheduler import (
    list_jobs,
    pause_job,
    resume_job,
    run_job,
    run_scheduler,
    update_job,
)
from classes.dictionary_transfer import export_dictionaries

logging.basicConfig(level=logging.INFO)

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DICTIONARIES_FILE = ROOT_DIR / "data" / "dictionaries.json"
DEFAULT_DICTIONARIES_EXPORT_FILE = ROOT_DIR / "data" / "dictionaries.export.json"
DEFAULT_TERMS_FILE = ROOT_DIR / "data" / "terms.json"

app = typer.Typer(help="Calls application maintenance commands")


@app.command("init-db")
def init_db():
    create_db_and_tables()
    typer.echo("Database tables created")


@app.command("migrate")
def migrate():
    """Применяет Alembic-миграции calls-web (в т.ч. вне production)."""
    run_migrations(force=True)
    typer.echo("calls-web migrations applied")


@app.command("import-legacy")
def import_legacy_command(
    source_url: str = typer.Option("", "--source-url", help="MySQL DSN; defaults to CALLS_LEGACY_MYSQL_URL"),
    truncate: bool = typer.Option(False, "--truncate"),
):
    try:
        result = import_legacy(source_url or None, truncate=truncate)
    except ValueError as exc:
        raise typer.Exit(code=1) from exc
    typer.echo(result)


@app.command("sync-virtual-numbers")
def sync_virtual_numbers():
    with session_scope() as session:
        result = sync_all(session)
    typer.echo(result)


@app.command("check-unique-lost")
def check_unique_lost_command():
    with session_scope() as session:
        count = check_unique_lost(session)
    typer.echo(f"Processed: {count}")


@app.command("sync-speech-tags")
def sync_speech_tags(force: bool = typer.Option(False, "--force")):
    with session_scope() as session:
        query = select(Call).where(Call.speech_id.is_not(None))
        if force:
            for call in session.exec(query).all():
                call.analyze_finished = False
                session.add(call)
            session.flush()
            query = query.where(Call.analyze_finished.is_(False))
        else:
            query = query.where(Call.analyze_finished.is_(False))

        count = 0
        for call in session.exec(query).all():
            if sync_call_speech_data(session, call):
                count += 1
    typer.echo(f"Synced: {count}")


@app.command("notify-searches")
def notify_searches():
    with session_scope() as session:
        count = send_search_reports(session)
    typer.echo(f"Queued: {count}")


@app.command("operator-workload")
def operator_workload():
    with session_scope() as session:
        count = send_operator_workload(session)
    typer.echo(f"Queued: {count}")


@app.command("notifications-process")
def notifications_process(limit: int = typer.Option(50, "--limit", min=1)):
    result = process_due_notifications(limit=limit)
    typer.echo(json.dumps(result, ensure_ascii=False))


@app.command("notifications-retry-failed")
def notifications_retry_failed():
    with session_scope() as session:
        count = retry_failed_notifications(session)
    typer.echo(f"Queued: {count}")


@app.command("scheduler")
def scheduler():
    run_scheduler()


@app.command("scheduler-jobs")
def scheduler_jobs():
    for job in list_jobs():
        typer.echo(
            f"{job['key']}: enabled={job['enabled']} running={job['running']} "
            f"cron={job['cron']} next={job['next_run_at']}"
        )


@app.command("scheduler-run")
def scheduler_run(key: str):
    run_id = run_job(key)
    if run_id is None:
        raise typer.Exit(code=1)
    typer.echo(f"run_id={run_id}")


@app.command("scheduler-pause")
def scheduler_pause(key: str):
    pause_job(key)
    typer.echo("paused")


@app.command("scheduler-resume")
def scheduler_resume(key: str):
    resume_job(key)
    typer.echo("resumed")


@app.command("scheduler-set")
def scheduler_set(key: str, cron: str, timezone: str = "Europe/Moscow"):
    update_job(key, cron=cron, timezone=timezone)
    typer.echo("updated")


@app.command("sync-bitrix-users")
def sync_bitrix_users():
    with session_scope() as session:
        try:
            result = BitrixClient().sync_users(session)
        except BitrixError as exc:
            raise typer.Exit(code=1) from exc
    typer.echo(result)


@app.command("sync-ldap-users")
def sync_ldap_users(
    deactivate_missing: bool | None = typer.Option(
        None,
        "--deactivate-missing/--keep-missing",
        show_default=False,
        help="Помечать отсутствующих в LDAP как удалённых (по умолчанию из env)",
    ),
):
    with session_scope() as session:
        try:
            result = ldap_service.sync_users(
                session, deactivate_missing=deactivate_missing
            )
        except ldap_service.LdapError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from exc
    typer.echo(result)


def _clean_phrases(values) -> list[str]:
    result: list[str] = []
    seen = set()
    for value in values or []:
        phrase = str(value).strip()
        if not phrase:
            continue
        key = phrase.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(phrase)
    return result


def _clean_aliases(values) -> list[str]:
    result = _clean_phrases(values)
    # Все сравнения в TermNormalizer идут без учёта регистра, храним как ввели.
    return result


def _mark_reanalysis(session, recording_ids: list[int] | None = None) -> int:
    statement = update(RecordingEntity).where(
        RecordingEntity.recognize_status == RecordingTaskStatus.FINISHED.value,
        RecordingEntity.analysis_status.in_([
            RecordingTaskStatus.PENDING.value,
            RecordingTaskStatus.FINISHED.value,
            RecordingTaskStatus.FAILED.value,
        ]),
    )
    if recording_ids:
        statement = statement.where(RecordingEntity.id.in_(recording_ids))
    result = session.execute(
        statement.values(analysis_status=RecordingTaskStatus.NEW.value)
    )
    return result.rowcount or 0


def _parse_recording_ids(value: str) -> list[int]:
    ids: list[int] = []
    for raw in str(value or "").replace(";", ",").split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            ids.append(int(raw))
        except ValueError as exc:
            raise typer.BadParameter(f"Некорректный id записи: {raw}") from exc
    return ids


def _restart_identity(session, table: str) -> None:
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    session.execute(text(
        "SELECT setval("
        f"pg_get_serial_sequence('{table}', 'id'), "
        f"COALESCE((SELECT MAX(id) FROM {table}), 1)"
        ")"
    ))


@app.command("export-dictionaries")
def export_dictionaries_command(
    file: Path = typer.Option(
        DEFAULT_DICTIONARIES_EXPORT_FILE,
        "--file",
        "-f",
        help="Куда сохранить JSON",
    ),
):
    """Экспортирует все словари в JSON (ключ переноса — name)."""
    with write_session() as session:
        payload = export_dictionaries(session)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    typer.echo(f"Экспортировано словарей: {len(payload)} -> {file}")


@app.command("import-dictionaries")
def import_dictionaries(
    file: Path = typer.Option(
        DEFAULT_DICTIONARIES_FILE,
        "--file",
        "-f",
        exists=True,
        dir_okay=False,
        help="JSON со словарями",
    ),
    replace: bool = typer.Option(
        False, "--replace", help="Удалить словари, которых нет в файле"
    ),
    preserve_ids: bool = typer.Option(
        False, "--preserve-ids", help="Вставить id из файла и поправить sequence"
    ),
    reanalyze: bool = typer.Option(
        False, "--reanalyze", help="Пометить проанализированные звонки на переанализ"
    ),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """Заполняет словари из JSON (upsert по name)."""
    payload = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise typer.Exit(code=1)

    with write_session() as session:
        existing = {
            dictionary.name: dictionary
            for dictionary in session.exec(select(DictionaryEntity)).all()
        }
        names: set[str] = set()
        used_ids = {dictionary.id for dictionary in existing.values()}
        created = updated = 0

        for item in payload:
            name = str(item.get("name") or "").strip()
            if not name:
                typer.echo("Пропущена запись без name")
                continue
            names.add(name)
            values = {
                "name": name,
                "type": item.get("type") or "both",
                "phrases": _clean_phrases(item.get("phrases")),
                "description": item.get("description"),
                "color": item.get("color") or "#CCCCCC",
                "problem_score": item.get("problem_score"),
            }
            dictionary = existing.get(name)
            if dictionary is None:
                if dry_run:
                    typer.echo(f"+ {name} ({len(values['phrases'])} фраз)")
                    created += 1
                    continue
                dictionary = DictionaryEntity(**values)
                if preserve_ids and item.get("id") is not None:
                    item_id = int(item["id"])
                    if item_id not in used_ids:
                        dictionary.id = item_id
                        used_ids.add(item_id)
                session.add(dictionary)
                created += 1
            else:
                if dry_run:
                    typer.echo(f"~ {name} ({len(values['phrases'])} фраз)")
                    updated += 1
                    continue
                for key, value in values.items():
                    setattr(dictionary, key, value)
                session.add(dictionary)
                updated += 1

        deleted = 0
        if replace:
            for name, dictionary in existing.items():
                if name in names:
                    continue
                if dry_run:
                    typer.echo(f"- {name}")
                else:
                    session.delete(dictionary)
                deleted += 1

        if dry_run:
            session.rollback()
            typer.echo(f"Создано: {created}, обновлено: {updated}, удалено: {deleted} (dry-run)")
            return

        if preserve_ids:
            session.flush()
            _restart_identity(session, "dictionaries")

        reanalyzed = _mark_reanalysis(session) if reanalyze else 0
        typer.echo(
            f"Создано: {created}, обновлено: {updated}, удалено: {deleted}, "
            f"на переанализ: {reanalyzed}"
        )


@app.command("import-terms")
def import_terms(
    file: Path = typer.Option(
        DEFAULT_TERMS_FILE,
        "--file",
        "-f",
        exists=True,
        dir_okay=False,
        help="JSON с терминами и вариантами",
    ),
    replace: bool = typer.Option(
        False, "--replace", help="Удалить термины, которых нет в файле"
    ),
    reanalyze: bool = typer.Option(
        False, "--reanalyze", help="Пометить проанализированные звонки на переанализ"
    ),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """Заполняет термины (канон + варианты ASR) из JSON."""
    payload = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise typer.Exit(code=1)

    with write_session() as session:
        existing = {
            term.canonical: term
            for term in session.exec(select(TermEntity)).all()
        }
        canonicals: set[str] = set()
        used_ids = {term.id for term in existing.values()}
        created = updated = 0

        for item in payload:
            canonical = str(item.get("canonical") or "").strip()
            if not canonical:
                typer.echo("Пропущена запись без canonical")
                continue
            canonicals.add(canonical)
            values = {
                "canonical": canonical,
                "aliases": _clean_aliases(item.get("aliases")),
                "description": item.get("description"),
                "auto_match": bool(item.get("auto_match", True)),
                "is_active": bool(item.get("is_active", True)),
            }
            term = existing.get(canonical)
            if term is None:
                if dry_run:
                    typer.echo(f"+ {canonical} ({len(values['aliases'])} вариантов)")
                    created += 1
                    continue
                term = TermEntity(**values)
                if item.get("id") is not None:
                    item_id = int(item["id"])
                    if item_id not in used_ids:
                        term.id = item_id
                        used_ids.add(item_id)
                session.add(term)
                created += 1
            else:
                if dry_run:
                    typer.echo(f"~ {canonical} ({len(values['aliases'])} вариантов)")
                    updated += 1
                    continue
                for key, value in values.items():
                    setattr(term, key, value)
                session.add(term)
                updated += 1

        deleted = 0
        if replace:
            for canonical, term in existing.items():
                if canonical in canonicals:
                    continue
                if dry_run:
                    typer.echo(f"- {canonical}")
                else:
                    session.delete(term)
                deleted += 1

        if dry_run:
            session.rollback()
            typer.echo(f"Создано: {created}, обновлено: {updated}, удалено: {deleted} (dry-run)")
            return

        # id терминов не сохраняем между импортами: на них никто не ссылается.
        if any(item.get("id") is not None for item in payload):
            session.flush()
            _restart_identity(session, "terms")

        reanalyzed = _mark_reanalysis(session) if reanalyze else 0
        typer.echo(
            f"Создано: {created}, обновлено: {updated}, удалено: {deleted}, "
            f"на переанализ: {reanalyzed}"
        )


@app.command("reanalyze")
def reanalyze(
    recognize: bool = typer.Option(
        False, "--recognize", help="Полный переанализ с повторным ASR"
    ),
    failed: bool = typer.Option(
        False, "--failed", help="Только записи с ошибкой распознавания (включает --recognize)"
    ),
    ids: str = typer.Option(
        "", "--ids", help="ID записей через запятую (иначе — все подходящие)"
    ),
):
    """Помечает звонки на переанализ (по умолчанию только словари)."""
    recording_ids = _parse_recording_ids(ids)
    with write_session() as session:
        if recognize or failed:
            statuses = (
                [RecordingTaskStatus.FAILED.value]
                if failed
                else [
                    RecordingTaskStatus.PENDING.value,
                    RecordingTaskStatus.FINISHED.value,
                    RecordingTaskStatus.FAILED.value,
                ]
            )
            statement = update(RecordingEntity).where(
                RecordingEntity.recognize_status.in_(statuses),
            )
            if recording_ids:
                statement = statement.where(RecordingEntity.id.in_(recording_ids))
            count = session.execute(
                statement.values(
                    recognize_status=RecordingTaskStatus.NEW.value,
                    analysis_status=RecordingTaskStatus.NEW.value,
                    recognize_attempts=0,
                    recognize_next_attempt_at=None,
                    recognize_error=None,
                    analysis_priority=0,
                    analysis_requested_at=None,
                )
            ).rowcount or 0
        else:
            count = _mark_reanalysis(session, recording_ids)
    typer.echo(f"На переанализ: {count}")


if __name__ == "__main__":
    app()
