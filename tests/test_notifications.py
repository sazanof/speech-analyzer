import shutil
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel, select

from calls_web.models import Call, Notification, Search, User
from calls_web.services import notifications as service
from calls_web.services.notifications import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    enqueue_notification,
    notify_lost_call,
    process_due_notifications,
    reset_stuck_notifications,
    retry_notification,
)
from calls_web.settings import settings


class NotificationsQueueTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="notifications-test-"))
        self.engine = create_engine(f"sqlite:///{(self.tmp / 'test.db').as_posix()}")
        SQLModel.metadata.create_all(
            self.engine,
            tables=[
                User.__table__,
                Search.__table__,
                Call.__table__,
                Notification.__table__,
            ],
        )

        test_engine = self.engine

        @contextmanager
        def scope():
            session = Session(test_engine)
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        self.scope = scope
        patcher = patch("calls_web.services.notifications.session_scope", scope)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.engine.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _enqueue(self, **kwargs):
        defaults = {
            "event_type": "lost_call",
            "recipient": "user@example.com",
            "subject": "Тема",
            "body": "Текст письма",
        }
        defaults.update(kwargs)
        with self.scope() as session:
            item = enqueue_notification(session, **defaults)
            return item.id

    def test_enqueue_dedupes_and_success_clears_attachments(self):
        attachment = {
            "filename": "calls.xlsx",
            "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "content_base64": "dGVzdA==",
        }
        first_id = self._enqueue(dedupe_key="lost_call:1", attachments=[attachment])
        second_id = self._enqueue(dedupe_key="lost_call:1", attachments=[attachment])
        self.assertEqual(first_id, second_id)

        with patch.object(service, "send_notification") as sender:
            result = process_due_notifications()
        self.assertEqual(result, {"claimed": 1, "sent": 1, "failed": 0, "retried": 0})
        self.assertEqual(sender.call_count, 1)
        with self.scope() as session:
            item = session.get(Notification, first_id)
            self.assertEqual(item.status, STATUS_SENT)
            self.assertEqual(item.attempts, 1)
            self.assertIsNotNone(item.sent_at)
            self.assertIsNone(item.attachments)
            self.assertIsNone(item.last_error)

    def test_failed_attempts_retry_and_clear_attachments_after_limit(self):
        attachment = {"filename": "a.txt", "mime_type": "text/plain", "content_base64": "dGVzdA=="}
        item_id = self._enqueue(attachments=[attachment])
        with patch.object(service, "RETRY_DELAYS", (0, 0, 0, 0)):
            with patch.object(service, "send_notification", side_effect=RuntimeError("smtp down")):
                first = process_due_notifications()
                with self.scope() as session:
                    item = session.get(Notification, item_id)
                    self.assertEqual(item.status, STATUS_PENDING)
                    self.assertEqual(item.attempts, 1)
                    self.assertIsNotNone(item.attachments)
                results = [process_due_notifications() for _ in range(4)]
                # После пятой неудачи повторов больше нет.
                result = process_due_notifications()
                self.assertEqual(result["claimed"], 0)
        self.assertEqual(first["retried"], 1)
        self.assertEqual(results[2]["retried"], 1)
        self.assertEqual(results[3]["failed"], 1)
        with self.scope() as session:
            item = session.get(Notification, item_id)
            self.assertEqual(item.status, STATUS_FAILED)
            self.assertEqual(item.attempts, 5)
            self.assertIsNone(item.attachments)
            self.assertIn("smtp down", item.last_error)
            self.assertIsNone(item.next_attempt_at)

    def test_smtp_not_configured_fails_immediately(self):
        item_id = self._enqueue()
        with patch.object(settings, "SMTP_HOST", ""):
            with patch.object(service, "send_notification", wraps=service.send_notification):
                result = process_due_notifications()
        self.assertEqual(result["failed"], 1)
        with self.scope() as session:
            item = session.get(Notification, item_id)
            self.assertEqual(item.status, STATUS_FAILED)
            self.assertEqual(item.attempts, 1)
            self.assertIn("SMTP", item.last_error)

    def test_reset_stuck_and_manual_retry(self):
        with self.scope() as session:
            stuck = Notification(
                channel="email",
                event_type="lost_call",
                recipient="user@example.com",
                subject="Тема",
                body="Текст",
                status=STATUS_SENDING,
                attempts=1,
                next_attempt_at=None,
            )
            failed = Notification(
                channel="email",
                event_type="lost_call",
                recipient="user@example.com",
                subject="Тема",
                body="Текст",
                status=STATUS_FAILED,
                attempts=5,
                last_error="old",
            )
            session.add_all([stuck, failed])
            session.commit()
            session.refresh(stuck)
            session.refresh(failed)
            stuck_id = stuck.id
            failed_id = failed.id

        self.assertEqual(reset_stuck_notifications(), 1)
        with self.scope() as session:
            item = session.get(Notification, stuck_id)
            self.assertEqual(item.status, STATUS_PENDING)
            self.assertIsNotNone(item.next_attempt_at)

            retried = retry_notification(session, failed_id)
            self.assertEqual(retried.status, STATUS_PENDING)
            self.assertEqual(retried.attempts, 0)
            self.assertIsNone(retried.last_error)

        with patch.object(service, "send_notification"):
            result = process_due_notifications()
        self.assertEqual(result["sent"], 2)

    def test_lost_call_enqueues_one_email_per_search_and_call(self):
        with self.scope() as session:
            user = User(username="u1", email="u1@example.com")
            session.add(user)
            session.commit()
            session.refresh(user)
            search = Search(user_id=user.id, name="Поиск", notifications=True)
            session.add(search)
            call = Call(
                call_session_id=777001,
                direction="in",
                contact_phone_number="+79990000000",
                start_time=datetime.now(),
                call_status="lost",
            )
            session.add(call)
            session.commit()
            session.refresh(search)
            session.refresh(call)

            notify_lost_call(session, call)
            notify_lost_call(session, call)
            session.commit()
            items = session.exec(select(Notification)).all()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].event_type, "lost_call")
            self.assertEqual(items[0].recipient, "u1@example.com")
            self.assertEqual(items[0].dedupe_key, f"lost_call:777001:{search.id}:u1@example.com")

    def test_delayed_notification_is_not_claimed_early(self):
        future = datetime.now() + timedelta(hours=1)
        self._enqueue(next_attempt_at=future)
        with patch.object(service, "send_notification"):
            result = process_due_notifications()
        self.assertEqual(result["claimed"], 0)


if __name__ == "__main__":
    unittest.main()
