import atexit
import logging
import os
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

# Артефакты тестов держим в системном temp, а не в корне репозитория.
TMP_ROOT = Path(tempfile.mkdtemp(prefix="calls-web-test-"))
DB_PATH = TMP_ROOT / "test.db"
LOG_DIR = TMP_ROOT / "logs"
os.environ["CALLS_DATABASE_URL"] = f"sqlite:///{DB_PATH.as_posix()}"
os.environ["CALLS_WEBHOOK_LOG_FILE"] = f"{(LOG_DIR / 'webhooks.log').as_posix()}"
os.environ["CALLS_AUTH_MODE"] = "local"
os.environ["CALLS_LOCAL_ADMIN_USER"] = "admin"
os.environ["CALLS_LOCAL_ADMIN_PASSWORD"] = "admin"
# Тесты не должны ходить в реальный LDAP из .env.
os.environ["CALLS_LDAP_SERVER"] = ""
os.environ["CALLS_LDAP_BASE_DN"] = ""
os.environ["CALLS_LDAP_USERS_BASE_DN"] = ""
os.environ["CALLS_LDAP_BIND_DN"] = ""
os.environ["CALLS_LDAP_BIND_PASSWORD"] = ""
os.environ["CALLS_NOVOFON_ALLOWED_IPS"] = "testclient"
os.environ["CALLS_ENABLE_SCHEDULER"] = "false"
os.environ["CALLS_VITE_DEV_AUTODETECT"] = "false"

from datetime import datetime  # noqa: E402

from sqlmodel import Session, select  # noqa: E402

from calls_web.auth import get_current_user  # noqa: E402
from calls_web.database import engine  # noqa: E402
from calls_web.main import app  # noqa: E402
from calls_web.models import Call, Employee, Notification, User, VirtualNumber  # noqa: E402
from calls_web.services import ldap as ldap_service  # noqa: E402


def _close_file_handlers() -> None:
    """Закрывает файловые handler'ы: на Windows открытый лог блокирует удаление."""
    loggers = [logging.getLogger("calls_web.webhooks")]
    loggers.extend(
        item
        for item in logging.Logger.manager.loggerDict.values()
        if isinstance(item, logging.Logger) and item.name.startswith("calls_web")
    )
    for log in loggers:
        for handler in list(log.handlers):
            log.removeHandler(handler)
            try:
                handler.close()
            except Exception:  # noqa: BLE001 - закрытие не должно ломать тесты
                pass


def _cleanup_temp() -> None:
    _close_file_handlers()
    engine.dispose()
    shutil.rmtree(TMP_ROOT, ignore_errors=True)


atexit.register(_cleanup_temp)


class CallsWebTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def login(self):
        response = self.client.post(
            "/auth/login", json={"username": "admin", "password": "admin"}
        )
        self.assertEqual(response.status_code, 200)

    def test_health_and_auth(self):
        self.client.get("/auth/logout")
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/admin/dashboards").status_code, 401)
        self.login()
        self.assertTrue(self.client.get("/auth/check").json()["authenticated"])

    def test_login_modes(self):
        self.client.get("/auth/logout")
        local_admin = self.client.post(
            "/auth/login",
            json={"username": "admin", "password": "admin", "auth_mode": "local"},
        )
        self.assertEqual(local_admin.status_code, 200)
        self.assertTrue(self.client.get("/auth/check").json()["authenticated"])

        self.client.get("/auth/logout")
        not_local = self.client.post(
            "/auth/login",
            json={"username": "someone", "password": "secret", "auth_mode": "local"},
        )
        self.assertEqual(not_local.status_code, 401)

        self.client.get("/auth/logout")
        ldap_only = self.client.post(
            "/auth/login",
            json={"username": "admin", "password": "admin", "auth_mode": "ldap"},
        )
        # LDAP в тестах не настроен.
        self.assertEqual(ldap_only.status_code, 503)

    def test_webhook_is_idempotent_and_creates_call(self):
        call_session_id = int(uuid.uuid4().int % 1_000_000_000)
        payload = {
            "call_session_id": call_session_id,
            "direction": "in",
            "virtual_phone_number": "88000000000",
            "scenario_id": 42,
            "start_time": "2026-12-13 10:00:00",
            "contact_info": {"contact_phone_number": "+79990000000"},
        }
        first = self.client.post("/novofon/webhook/incoming", json=payload)
        second = self.client.post("/novofon/webhook/incoming", json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json().get("duplicate"))

    def test_outbound_webhooks_settings_and_delivery_history(self):
        self.client.get("/auth/logout")
        self.assertEqual(self.client.get("/webhooks/settings").status_code, 401)
        self.login()

        invalid = self.client.put(
            "/webhooks/settings",
            json={"url": "ftp://example.com", "events": ["incoming"], "is_active": True},
        )
        self.assertEqual(invalid.status_code, 422)

        saved = self.client.put(
            "/webhooks/settings",
            json={
                "url": "http://127.0.0.1:9/hook",
                "events": ["incoming"],
                "is_active": True,
            },
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["url"], "http://127.0.0.1:9/hook")
        self.assertEqual(saved.json()["events"], ["incoming"])

        call_session_id = int(uuid.uuid4().int % 1_000_000_000)
        payload = {
            "call_session_id": call_session_id,
            "direction": "in",
            "virtual_phone_number": "88000000001",
            "scenario_id": 42,
            "start_time": "2026-12-22 11:00:00",
            "contact_info": {"contact_phone_number": "+79990000001"},
        }
        self.assertEqual(
            self.client.post("/novofon/webhook/incoming", json=payload).status_code, 200
        )
        self.assertEqual(
            self.client.post("/novofon/webhook/incoming", json=payload).status_code, 200
        )

        history = self.client.get(
            "/webhooks/deliveries",
            params={"event_type": "incoming", "limit": 100},
        )
        self.assertEqual(history.status_code, 200)
        matching = [
            item
            for item in history.json()["items"]
            if item["call_session_id"] == call_session_id
        ]
        self.assertEqual(len(matching), 1)
        delivery_id = matching[0]["id"]
        self.assertNotIn("payload", matching[0])

        detail = self.client.get(f"/webhooks/deliveries/{delivery_id}")
        self.assertEqual(detail.status_code, 200)
        document = detail.json()["payload"]
        self.assertEqual(document["delivery_id"], delivery_id)
        self.assertEqual(document["event"], "incoming")
        self.assertEqual(document["call_session_id"], call_session_id)
        self.assertEqual(document["call"]["contact_phone_number"], "+79990000001")
        self.assertEqual(document["data"]["call_session_id"], call_session_id)

    def test_scheduler_jobs_and_cron_validation(self):
        self.login()
        jobs = self.client.get("/admin/scheduler/jobs")
        self.assertEqual(jobs.status_code, 200)
        self.assertGreaterEqual(len(jobs.json()), 7)
        by_key = {job["key"]: job for job in jobs.json()}
        self.assertIn("ldap.sync_users", by_key)
        # В local-режиме LDAP-синхронизация создаётся выключенной.
        self.assertFalse(by_key["ldap.sync_users"]["enabled"])
        key = "novofon.sync"

        invalid = self.client.put(f"/admin/scheduler/jobs/{key}", json={"cron": "not-a-cron"})
        self.assertEqual(invalid.status_code, 422)

        valid = self.client.put(
            f"/admin/scheduler/jobs/{key}",
            json={"cron": "0 */6 * * *", "timezone": "Europe/Moscow"},
        )
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()["cron"], "0 */6 * * *")

        paused = self.client.post(f"/admin/scheduler/jobs/{key}/pause")
        self.assertEqual(paused.status_code, 200)
        self.assertFalse(paused.json()["enabled"])

        resumed = self.client.post(f"/admin/scheduler/jobs/{key}/resume")
        self.assertEqual(resumed.status_code, 200)
        self.assertTrue(resumed.json()["enabled"])

    def test_manual_job_run_and_history(self):
        self.login()
        key = "calls.unique_lost"
        started = self.client.post(f"/admin/scheduler/jobs/{key}/run")
        self.assertEqual(started.status_code, 200)
        self.assertTrue(started.json()["success"])

        import time

        time.sleep(0.5)
        runs = self.client.get(f"/admin/scheduler/jobs/{key}/runs")
        self.assertEqual(runs.status_code, 200)
        self.assertTrue(runs.json())
        self.assertEqual(runs.json()[0]["trigger"], "manual")

    def test_webhook_logs_api(self):
        self.login()
        response = self.client.get("/admin/logs/webhooks?limit=50")
        self.assertEqual(response.status_code, 200)
        self.assertIn("items", response.json())
        self.assertIn("files", response.json())

    def test_migrations_do_not_disable_webhook_logger(self):
        from calls_web.migrations_runner import get_alembic_config, run_migrations
        from calls_web.services import webhook_log

        config = get_alembic_config()
        self.assertFalse(config.attributes.get("configure_logger", True))

        run_migrations(force=True)
        self.assertFalse(webhook_log.logger.disabled)
        webhook_log._ensure_handler()
        self.assertTrue(webhook_log.logger.handlers)

    def test_workers_api(self):
        self.login()
        response = self.client.get("/admin/workers")
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.json(), list)

    def test_notifications_api(self):
        self.login()
        suffix = uuid.uuid4().hex[:8]
        with Session(engine) as session:
            item = Notification(
                channel="email",
                event_type="search_report",
                recipient=f"notify.{suffix}@example.com",
                subject="Отчёт",
                body="Текст отчёта",
                status="sent",
                attempts=1,
                max_attempts=5,
                sent_at=datetime.now(),
            )
            session.add(item)
            session.commit()
            session.refresh(item)
            item_id = item.id

        response = self.client.get("/admin/notifications", params={"q": suffix})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["items"][0]["id"], item_id)
        self.assertEqual(payload["items"][0]["status"], "sent")
        self.assertIn("smtp", payload)
        self.assertIn("stats", payload)

        not_found = self.client.post("/admin/notifications/999999/retry")
        self.assertEqual(not_found.status_code, 404)
        conflict = self.client.post(f"/admin/notifications/{item_id}/retry")
        self.assertEqual(conflict.status_code, 409)

    def test_employee_only_search_model(self):
        self.login()
        employee_id = int(uuid.uuid4().int % 1_000_000)
        with Session(engine) as session:
            employee = Employee(employee_id=employee_id, full_name="Test Employee", transcribe=True)
            session.add(employee)
            session.commit()
            session.refresh(employee)
            number = VirtualNumber(virtual_number_id=employee_id, number=f"7495{employee_id}")
            session.add(number)
            session.commit()
            session.refresh(number)
            session.add(
                Call(
                    call_session_id=employee_id,
                    direction="out",
                    employee_id=employee.id,
                    is_internal=False,
                    contact_phone_number="+79990000000",
                    start_time=datetime.now(),
                    virtual_phone_number_id=number.id,
                )
            )
            session.commit()
            employee_db_id = employee.id

        search = self.client.post(
            "/admin/search",
            json={
                "name": "employee only",
                "employees": [employee_db_id],
                "numbers": [],
                "scenarios": [],
                "operations": [],
                "direction": "out",
                "is_internal": False,
            },
        )
        self.assertEqual(search.status_code, 200)
        calls = self.client.post(
            "/admin/calls",
            json={"active_search_id": search.json()["id"], "range": [None, None], "page": 1, "limit": 25},
        )
        self.assertEqual(calls.status_code, 200)
        self.assertEqual(calls.json()["total"], 1)

    def test_search_and_calls_api(self):
        self.login()
        search = self.client.post(
            "/admin/search",
            json={"name": "test", "numbers": [], "scenarios": [], "operations": []},
        )
        self.assertEqual(search.status_code, 200)
        search_id = search.json()["id"]

        calls = self.client.post(
            "/admin/calls",
            json={"active_search_id": search_id, "range": [None, None], "page": 1, "limit": 25},
        )
        self.assertEqual(calls.status_code, 200)
        self.assertEqual(calls.json()["current_page"], 1)
        self.assertIn("data", calls.json())

    def test_speech_conversation_details_without_transcript(self):
        self.login()
        session_id = int(uuid.uuid4().int % 1_000_000_000)
        with Session(engine) as session:
            call = Call(
                call_session_id=session_id,
                direction="in",
                contact_phone_number="+79990000001",
                start_time=datetime.now(),
            )
            session.add(call)
            session.commit()
            session.refresh(call)
            call_id = call.id

        response = self.client.get(f"/admin/speech/conversations/{call_id}")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["data"]["call"]["id"], call_id)
        self.assertEqual(payload["data"]["conversation"], [])
        self.assertFalse(payload["data"]["has_conversation"])
        self.assertEqual(payload["data"]["speech_status"], "not_queued")

    def test_users_api_role_management(self):
        self.login()
        suffix = uuid.uuid4().hex[:8]
        target_name = f"role.target.{suffix}"
        with Session(engine) as session:
            target = User(
                username=target_name,
                firstname="Role",
                lastname="Target",
                department="IT",
            )
            session.add(target)
            session.commit()
            session.refresh(target)
            target_id = target.id

        listing = self.client.get(
            "/admin/users", params={"term": target_name, "include_deleted": True}
        )
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["total"], 1)
        self.assertEqual(listing.json()["data"][0]["id"], target_id)

        promoted = self.client.patch(
            f"/admin/users/{target_id}",
            json={"is_moderator": True, "is_admin": True},
        )
        self.assertEqual(promoted.status_code, 200)
        self.assertTrue(promoted.json()["is_moderator"])
        self.assertTrue(promoted.json()["is_admin"])

        demoted = self.client.patch(
            f"/admin/users/{target_id}", json={"is_admin": False}
        )
        self.assertEqual(demoted.status_code, 200)
        self.assertFalse(demoted.json()["is_admin"])
        self.assertTrue(demoted.json()["is_moderator"])

        me = self.client.get("/auth/check").json()["user"]
        protected = self.client.patch(
            f"/admin/users/{me['id']}", json={"is_moderator": False}
        )
        self.assertEqual(protected.status_code, 422)

        with Session(engine) as session:
            target = session.get(User, target_id)
            target.deleted_at = datetime.now()
            session.add(target)
            session.commit()
        restored = self.client.post(f"/admin/users/{target_id}/restore")
        self.assertEqual(restored.status_code, 200)
        self.assertFalse(restored.json()["deleted"])

        self.assertEqual(self.client.get("/admin/users/sync").status_code, 200)
        self.assertFalse(self.client.get("/admin/users/sync").json()["configured"])
        # В тестах LDAP не настроен — запуск синхронизации запрещён.
        self.assertEqual(self.client.post("/admin/users/sync").status_code, 400)

    def test_reports_quality_and_coverage(self):
        self.login()
        suffix = uuid.uuid4().hex[:8]
        with Session(engine) as session:
            user = User(
                username=f"report.user.{suffix}",
                firstname="Report",
                lastname="User",
                department="Sales",
            )
            session.add(user)
            session.commit()
            session.refresh(user)

            employee = Employee(
                employee_id=int(uuid.uuid4().int % 1_000_000),
                full_name="Report Employee",
                user_id=user.id,
            )
            session.add(employee)
            session.commit()
            session.refresh(employee)

            session.add(
                Call(
                    call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                    direction="out",
                    employee_id=employee.id,
                    is_internal=False,
                    call_status="received",
                    contact_phone_number="+79990000002",
                    start_time=datetime.now(),
                    talk_time_duration=120,
                    total_time_duration=150,
                    call_record_file="https://example.com/record.mp3",
                    analyze_finished=True,
                    tags=[
                        {
                            "dictionary_id": 1,
                            "dictionary_name": "Test problem",
                            "dictionary_type": "operator",
                            "problem_score": 8,
                        }
                    ],
                )
            )
            session.add(
                Call(
                    call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                    direction="in",
                    employee_id=employee.id,
                    is_internal=False,
                    call_status="received",
                    contact_phone_number="+79990000003",
                    start_time=datetime.now(),
                    talk_time_duration=60,
                    total_time_duration=80,
                    analyze_finished=True,
                    tags=[
                        {
                            "dictionary_id": 2,
                            "dictionary_name": "Test positive",
                            "dictionary_type": "operator",
                            "problem_score": 0,
                        }
                    ],
                )
            )
            session.commit()
            employee_db_id = employee.id

        search = self.client.post(
            "/admin/search",
            json={
                "name": f"report search {suffix}",
                "employees": [employee_db_id],
                "numbers": [],
                "scenarios": [],
                "operations": [],
            },
        )
        self.assertEqual(search.status_code, 200)
        payload = {
            "active_search_id": search.json()["id"],
            "range": [ None, None ],
            "granularity": "day",
        }

        quality = self.client.post("/admin/reports/quality", json=payload)
        self.assertEqual(quality.status_code, 200)
        data = quality.json()
        self.assertEqual(data["summary"]["calls_total"], 2)
        self.assertEqual(data["summary"]["calls_analyzed"], 2)
        self.assertEqual(data["summary"]["problem_calls"], 1)
        self.assertEqual(data["summary"]["critical_calls"], 0)
        self.assertEqual(data["summary"]["high_calls"], 1)
        self.assertEqual(len(data["managers"]), 1)
        manager = data["managers"][0]
        self.assertEqual(manager["calls_analyzed"], 2)
        self.assertEqual(manager["problem_pct"], 50.0)
        self.assertEqual(manager["department"], "Sales")
        self.assertEqual(manager["top_tags"][0]["name"], "Test problem")

        coverage = self.client.post("/admin/reports/coverage", json=payload)
        self.assertEqual(coverage.status_code, 200)
        coverage_data = coverage.json()
        self.assertEqual(coverage_data["summary"]["calls_total"], 2)
        self.assertEqual(coverage_data["summary"]["with_tags"], 2)
        self.assertEqual(coverage_data["summary"]["no_employee"], 0)

        standards = self.client.post("/admin/reports/standards", json=payload)
        self.assertEqual(standards.status_code, 200)
        self.assertEqual(standards.json()["summary"]["calls_analyzed"], 2)

        workload = self.client.post("/admin/reports/workload", json=payload)
        self.assertEqual(workload.status_code, 200)
        self.assertEqual(workload.json()["summary"]["incoming"], 1)
        self.assertEqual(workload.json()["summary"]["outgoing"], 1)

        lost = self.client.post("/admin/reports/lost", json=payload)
        self.assertEqual(lost.status_code, 200)
        self.assertEqual(lost.json()["summary"]["lost"], 0)

    def test_lost_report_counts_only_incoming(self):
        self.login()
        suffix = uuid.uuid4().hex[:8]
        now = datetime.now()
        with Session(engine) as session:
            employee = Employee(
                employee_id=int(uuid.uuid4().int % 1_000_000),
                full_name="Lost Employee",
            )
            session.add(employee)
            session.commit()
            session.refresh(employee)
            session.add_all(
                [
                    Call(
                        call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                        direction="in",
                        employee_id=employee.id,
                        call_status="lost",
                        contact_phone_number=f"+7999{suffix}",
                        start_time=now,
                        wait_time_duration=30,
                        finish_reason="no_success_operator_call",
                    ),
                    Call(
                        call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                        direction="in",
                        employee_id=employee.id,
                        call_status="lost",
                        contact_phone_number=f"+7998{suffix}",
                        start_time=now,
                        wait_time_duration=10,
                        finish_reason="subscriber_disconnects",
                        is_unique=True,
                    ),
                    Call(
                        call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                        direction="out",
                        employee_id=employee.id,
                        call_status="lost",
                        contact_phone_number=f"+7997{suffix}",
                        start_time=now,
                        finish_reason="no_success_subscriber_call",
                    ),
                ]
            )
            session.commit()
            employee_db_id = employee.id

        search = self.client.post(
            "/admin/search",
            json={
                "name": f"lost search {suffix}",
                "employees": [employee_db_id],
                "numbers": [],
                "scenarios": [],
                "operations": [],
            },
        )
        self.assertEqual(search.status_code, 200)
        payload = {
            "active_search_id": search.json()["id"],
            "range": [ None, None ],
            "granularity": "day",
        }

        lost = self.client.post("/admin/reports/lost", json=payload)
        self.assertEqual(lost.status_code, 200)
        summary = lost.json()["summary"]
        self.assertEqual(summary["lost"], 2)
        self.assertEqual(summary["unique_lost"], 1)
        self.assertAlmostEqual(summary["unique_lost_pct"], 50.0)

        workload = self.client.post("/admin/reports/workload", json=payload)
        self.assertEqual(workload.status_code, 200)
        workload_summary = workload.json()["summary"]
        self.assertEqual(workload_summary["lost"], 2)
        self.assertEqual(workload_summary["unique_lost"], 1)

    def test_lost_notification_only_for_incoming(self):
        from unittest.mock import patch

        from calls_web.services.novofon import handle_event

        suffix = uuid.uuid4().hex[:8]
        payload = {
            "contact_info": {"contact_phone_number": f"+7999{suffix}"},
            "call_info": {"call_status": "lost"},
            "finish_reason": "no_success_subscriber_call",
        }
        with Session(engine) as session:
            with patch("calls_web.services.novofon.notify_lost_call") as notify:
                handle_event(
                    session,
                    "end",
                    {
                        **payload,
                        "call_session_id": int(uuid.uuid4().int % 1_000_000_000),
                        "direction": "out",
                    },
                )
                session.commit()
                self.assertFalse(notify.called)

            with patch("calls_web.services.novofon.notify_lost_call") as notify:
                handle_event(
                    session,
                    "end",
                    {
                        **payload,
                        "call_session_id": int(uuid.uuid4().int % 1_000_000_000),
                        "direction": "in",
                        "finish_reason": "no_success_operator_call",
                    },
                )
                session.commit()
                self.assertTrue(notify.called)

    def test_manager_cannot_access_settings_or_users(self):
        self.login()
        suffix = uuid.uuid4().hex[:8]
        with Session(engine) as session:
            manager = User(username=f"test.manager.{suffix}", is_moderator=True)
            session.add(manager)
            session.commit()
            session.refresh(manager)
            manager_id = manager.id

        def manager_dependency():
            with Session(engine) as session:
                return session.get(User, manager_id)

        app.dependency_overrides[get_current_user] = manager_dependency
        try:
            self.assertEqual(self.client.get("/admin/departments").status_code, 200)
            self.assertEqual(self.client.get("/admin/users").status_code, 403)
            self.assertEqual(self.client.get("/admin/scheduler/jobs").status_code, 403)
            self.assertEqual(self.client.get("/admin/notifications").status_code, 403)
            self.assertEqual(self.client.post("/admin/users/sync").status_code, 403)
        finally:
            app.dependency_overrides.pop(get_current_user, None)

    def test_regular_user_login_is_denied(self):
        from unittest.mock import patch

        suffix = uuid.uuid4().hex[:8]
        with Session(engine) as session:
            regular = User(username=f"test.user.{suffix}")
            session.add(regular)
            session.commit()
            session.refresh(regular)
            regular_id = regular.id

        with Session(engine) as session:
            regular = session.get(User, regular_id)

        self.client.get("/auth/logout")
        with patch("calls_web.api.auth.authenticate", return_value=regular):
            response = self.client.post(
                "/auth/login", json={"username": "regular", "password": "secret"}
            )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.client.get("/auth/check").json().get("authenticated", False))

    def test_index_uses_dev_server(self):
        from unittest.mock import patch

        with patch("calls_web.app._dev_server_url", return_value="http://localhost:5173"), patch(
            "calls_web.app._dev_server_for_request", side_effect=lambda url, _request: url
        ):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("http://localhost:5173/@vite/client", response.text)
        self.assertNotIn("/build/", response.text)


    def test_analytics_dashboards_and_widgets(self):
        self.login()
        suffix = uuid.uuid4().hex[:8]
        from datetime import timedelta

        with Session(engine) as session:
            employee = Employee(
                employee_id=int(uuid.uuid4().int % 1_000_000),
                full_name=f"Analytics Employee {suffix}",
            )
            session.add(employee)
            session.commit()
            session.refresh(employee)
            session.add(
                Call(
                    call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                    direction="in",
                    employee_id=employee.id,
                    is_internal=False,
                    call_status="lost",
                    finish_reason="no_answer",
                    contact_phone_number="+79990000010",
                    start_time=datetime.now() - timedelta(minutes=5),
                    wait_time_duration=30,
                    analyze_finished=True,
                    tags=[
                        {
                            "dictionary_id": 77,
                            "dictionary_name": "Analytics problem",
                            "dictionary_type": "operator",
                            "problem_score": 9,
                        }
                    ],
                )
            )
            session.add(
                Call(
                    call_session_id=int(uuid.uuid4().int % 1_000_000_000),
                    direction="out",
                    employee_id=employee.id,
                    is_internal=False,
                    call_status="received",
                    contact_phone_number="+79990000011",
                    start_time=datetime.now() - timedelta(minutes=3),
                    talk_time_duration=90,
                    total_time_duration=120,
                    call_record_file="https://example.com/record.mp3",
                    analyze_finished=True,
                    tags=[
                        {
                            "dictionary_id": 78,
                            "dictionary_name": "Analytics positive",
                            "dictionary_type": "operator",
                            "problem_score": 0,
                        }
                    ],
                )
            )
            session.commit()
            employee_db_id = employee.id

        search = self.client.post(
            "/admin/search",
            json={
                "name": f"analytics search {suffix}",
                "employees": [employee_db_id],
                "numbers": [],
                "scenarios": [],
                "operations": [],
            },
        )
        self.assertEqual(search.status_code, 200)
        search_id = search.json()["id"]

        catalog = self.client.get("/admin/analytics/catalog")
        self.assertEqual(catalog.status_code, 200)
        groups = catalog.json()["groups"]
        self.assertGreaterEqual(len(groups), 5)
        types = [item["key"] for group in groups for item in group["types"]]
        self.assertIn("calls_kpi", types)
        self.assertIn("quality_severity", types)

        dashboard = self.client.post(
            "/admin/analytics/dashboards",
            json={"name": f"Analytics {suffix}", "is_default": True},
        )
        self.assertEqual(dashboard.status_code, 200)
        dashboard_id = dashboard.json()["id"]

        widget = self.client.post(
            "/admin/analytics/widgets",
            json={
                "dashboard_id": dashboard_id,
                "search_id": search_id,
                "widget_type": "calls_kpi",
                "period_preset": "day",
                "cols": 6,
            },
        )
        self.assertEqual(widget.status_code, 200)
        widget_id = widget.json()["id"]
        self.assertEqual(widget.json()["bucket"], "hour")
        self.assertEqual(widget.json()["rows"], 9)

        second_widget = self.client.post(
            "/admin/analytics/widgets",
            json={
                "dashboard_id": dashboard_id,
                "search_id": search_id,
                "widget_type": "calls_dynamics",
                "period_preset": "day",
                "cols": 3,
                "rows": 6,
            },
        )
        self.assertEqual(second_widget.status_code, 200)
        second_widget_id = second_widget.json()["id"]

        layout = self.client.put(
            f"/admin/analytics/dashboards/{dashboard_id}/layout",
            json={
                "widgets": [
                    {"id": second_widget_id, "order": 0, "cols": 12, "rows": 12},
                    {"id": widget_id, "order": 1, "cols": 6, "rows": 8},
                ]
            },
        )
        self.assertEqual(layout.status_code, 200)
        ordered = layout.json()["widgets"]
        self.assertEqual(ordered[0]["id"], second_widget_id)
        self.assertEqual(ordered[0]["cols"], 12)
        self.assertEqual(ordered[0]["rows"], 12)
        self.assertEqual(ordered[1]["rows"], 8)
        invalid_rows = self.client.put(
            f"/admin/analytics/widgets/{widget_id}", json={"rows": 1}
        )
        self.assertEqual(invalid_rows.status_code, 422)
        self.assertEqual(
            self.client.delete(f"/admin/analytics/widgets/{second_widget_id}").status_code,
            200,
        )

        rendered = self.client.post(
            "/admin/analytics/render", json={"dashboard_id": dashboard_id}
        )
        self.assertEqual(rendered.status_code, 200)
        widgets = rendered.json()["widgets"]
        self.assertEqual(len(widgets), 1)
        self.assertIsNone(widgets[0]["error"])
        self.assertEqual(widgets[0]["chart"], "kpi")
        total_item = next(
            item for item in widgets[0]["data"]["items"] if item["key"] == "total_calls"
        )
        self.assertGreaterEqual(total_item["value"], 2)

        # Все типы графиков должны строиться без ошибок на тестовой выборке.
        for widget_type in types:
            preview = self.client.post(
                "/admin/analytics/preview",
                json={
                    "search_id": search_id,
                    "widget_type": widget_type,
                    "period_preset": "day",
                },
            )
            self.assertEqual(preview.status_code, 200, widget_type)
            payload = preview.json()
            self.assertIsNone(payload.get("error"), widget_type)
            self.assertTrue(payload.get("chart"), widget_type)
            self.assertTrue(payload.get("data"), widget_type)

        invalid_period = self.client.put(
            f"/admin/analytics/widgets/{widget_id}",
            json={"period_preset": "days", "period_days": 0},
        )
        self.assertEqual(invalid_period.status_code, 422)
        invalid_type = self.client.post(
            "/admin/analytics/preview",
            json={
                "search_id": search_id,
                "widget_type": "unknown_type",
                "period_preset": "day",
            },
        )
        self.assertEqual(invalid_type.status_code, 422)

        self.assertEqual(
            self.client.delete(f"/admin/analytics/widgets/{widget_id}").status_code, 200
        )
        self.assertEqual(
            self.client.delete(f"/admin/analytics/dashboards/{dashboard_id}").status_code,
            200,
        )


class LdapSyncTestCase(unittest.TestCase):
    """Синхронизация пользователей без реального LDAP (источник подменяется)."""

    @classmethod
    def setUpClass(cls):
        from calls_web.database import create_db_and_tables

        create_db_and_tables()

    def test_creates_updates_and_preserves_roles(self):
        suffix = uuid.uuid4().hex[:8]
        manager_name = f"ldap.manager.{suffix}"
        worker_name = f"ldap.worker.{suffix}"
        manager_dn = f"CN=manager {suffix},OU=Users,DC=test"

        with Session(engine) as session:
            session.add(
                User(
                    username=manager_name,
                    firstname="Old",
                    dn=manager_dn,
                    is_moderator=True,
                    is_admin=True,
                )
            )
            session.commit()
            result = ldap_service.sync_users(
                session,
                source=lambda: [
                    ldap_service.LdapUser(
                        dn=manager_dn,
                        username=manager_name,
                        firstname="New",
                        department="IT",
                    ),
                    ldap_service.LdapUser(
                        dn=f"CN=worker {suffix},OU=Users,DC=test",
                        username=worker_name,
                        lastname="Worker",
                    ),
                ],
                deactivate_missing=False,
            )

        self.assertEqual(result["created"], 1)
        self.assertEqual(result["updated"], 1)
        with Session(engine) as session:
            manager = session.exec(
                select(User).where(User.username == manager_name)
            ).one()
            self.assertTrue(manager.is_moderator)
            self.assertTrue(manager.is_admin)
            self.assertEqual(manager.firstname, "New")
            self.assertEqual(manager.department, "IT")

            worker = session.exec(
                select(User).where(User.username == worker_name)
            ).one()
            self.assertFalse(worker.is_moderator)
            self.assertFalse(worker.is_admin)

    def test_deactivates_missing_and_restores(self):
        suffix = uuid.uuid4().hex[:8]
        gone_name = f"ldap.gone.{suffix}"
        gone_dn = f"CN=gone {suffix},OU=Users,DC=test"
        manual_name = f"manual.{suffix}"

        with Session(engine) as session:
            session.add(User(username=gone_name, dn=gone_dn))
            session.add(User(username=manual_name, dn=None))
            session.commit()
            result = ldap_service.sync_users(
                session,
                source=lambda: [
                    ldap_service.LdapUser(
                        dn=f"CN=other {suffix},OU=Users,DC=test",
                        username=f"ldap.other.{suffix}",
                    )
                ],
                deactivate_missing=True,
            )

        self.assertGreaterEqual(result["deactivated"], 1)
        with Session(engine) as session:
            gone = session.exec(select(User).where(User.username == gone_name)).one()
            self.assertIsNotNone(gone.deleted_at)
            manual = session.exec(
                select(User).where(User.username == manual_name)
            ).one()
            self.assertIsNone(manual.deleted_at)

            restored = ldap_service.sync_users(
                session,
                source=lambda: [
                    ldap_service.LdapUser(dn=gone_dn, username=gone_name)
                ],
                deactivate_missing=True,
            )
        self.assertEqual(restored["restored"], 1)
        with Session(engine) as session:
            gone = session.exec(select(User).where(User.username == gone_name)).one()
            self.assertIsNone(gone.deleted_at)

    def test_empty_source_does_not_deactivate(self):
        with Session(engine) as session:
            with self.assertRaises(ldap_service.LdapError):
                ldap_service.sync_users(
                    session, source=lambda: [], deactivate_missing=True
                )


class ViteDevServerTestCase(unittest.TestCase):
    """Отдача UI с Vite dev server (HMR) вместо собранного манифеста."""

    def test_dev_index_html_has_no_build_assets(self):
        from calls_web.app import _dev_index_html

        html = _dev_index_html("http://localhost:5173")
        self.assertIn('src="http://localhost:5173/@vite/client"', html)
        self.assertIn('src="http://localhost:5173/resources/js/app.js"', html)
        self.assertNotIn('rel="stylesheet"', html)
        self.assertNotIn("/build/", html)

    def test_dev_url_uses_request_host(self):
        from types import SimpleNamespace

        from calls_web.app import _dev_server_for_request

        def request(hostname):
            return SimpleNamespace(url=SimpleNamespace(hostname=hostname))

        self.assertEqual(
            _dev_server_for_request("http://localhost:5173", request("192.168.1.10")),
            "http://192.168.1.10:5173",
        )
        self.assertEqual(
            _dev_server_for_request("http://localhost:5173", request("localhost")),
            "http://localhost:5173",
        )
        self.assertEqual(
            _dev_server_for_request("http://vite.lan:5173", request("192.168.1.10")),
            "http://vite.lan:5173",
        )


if __name__ == "__main__":
    unittest.main()
