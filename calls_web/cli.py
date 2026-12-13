import logging

import typer
from sqlmodel import select

from calls_web.database import create_db_and_tables, session_scope
from calls_web.models import Call
from calls_web.services.bitrix import BitrixClient, BitrixError
from calls_web.services.import_legacy import import_legacy
from calls_web.services.novofon_api import sync_all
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

logging.basicConfig(level=logging.INFO)

app = typer.Typer(help="Calls application maintenance commands")


@app.command("init-db")
def init_db():
    create_db_and_tables()
    typer.echo("Database tables created")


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
    typer.echo(f"Sent: {count}")


@app.command("operator-workload")
def operator_workload():
    with session_scope() as session:
        count = send_operator_workload(session)
    typer.echo(f"Sent: {count}")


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


if __name__ == "__main__":
    app()
