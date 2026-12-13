import os
import shutil
import unittest
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

DB_PATH = Path(f".tmp-calls-web-{uuid.uuid4().hex}.db")
LOG_DIR = Path(f".tmp-calls-web-logs-{uuid.uuid4().hex}")
os.environ["CALLS_DATABASE_URL"] = f"sqlite:///{DB_PATH.as_posix()}"
os.environ["CALLS_WEBHOOK_LOG_FILE"] = f"{LOG_DIR.as_posix()}/webhooks.log"
os.environ["CALLS_AUTH_MODE"] = "local"
os.environ["CALLS_LOCAL_ADMIN_USER"] = "admin"
os.environ["CALLS_LOCAL_ADMIN_PASSWORD"] = "admin"
os.environ["CALLS_NOVOFON_ALLOWED_IPS"] = "testclient"
os.environ["CALLS_ENABLE_SCHEDULER"] = "false"

from datetime import datetime  # noqa: E402

from sqlmodel import Session  # noqa: E402

from calls_web.database import engine  # noqa: E402
from calls_web.main import app  # noqa: E402
from calls_web.models import Call, Employee, VirtualNumber  # noqa: E402


class CallsWebTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        engine.dispose()
        DB_PATH.unlink(missing_ok=True)
        shutil.rmtree(LOG_DIR, ignore_errors=True)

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

    def test_scheduler_jobs_and_cron_validation(self):
        self.login()
        jobs = self.client.get("/admin/scheduler/jobs")
        self.assertEqual(jobs.status_code, 200)
        self.assertGreaterEqual(len(jobs.json()), 7)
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

    def test_workers_api(self):
        self.login()
        response = self.client.get("/admin/workers")
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.json(), list)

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


if __name__ == "__main__":
    unittest.main()
