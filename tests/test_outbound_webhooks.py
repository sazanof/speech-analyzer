import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel, select

from calls_web.models import (
    Call,
    User,
    WebhookDelivery,
    WebhookSubscription,
)
from calls_web.services import outbound_webhooks as service
from calls_web.services.outbound_webhooks import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    DeliveryError,
    enqueue_for_event,
    process_due_deliveries,
    retry_delivery,
    send_delivery,
)


class FakeResponse:
    def __init__(self, body: bytes = b"ok", status: int = 200):
        self.body = body
        self.status = status

    def read(self, _limit=-1):
        return self.body

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class OutboundWebhooksTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="outbound-webhooks-test-"))
        self.engine = create_engine(f"sqlite:///{(self.tmp / 'test.db').as_posix()}")
        SQLModel.metadata.create_all(
            self.engine,
            tables=[
                User.__table__,
                Call.__table__,
                WebhookSubscription.__table__,
                WebhookDelivery.__table__,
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
        patcher = patch("calls_web.services.outbound_webhooks.session_scope", scope)
        patcher.start()
        self.addCleanup(patcher.stop)

        with self.scope() as session:
            user = User(username="webhook-user", is_moderator=True)
            session.add(user)
            session.flush()
            self.user_id = user.id
            call = Call(
                call_session_id=555001,
                direction="in",
                contact_phone_number="+79990001122",
                start_time=datetime(2026, 12, 22, 10, 0, 0),
            )
            session.add(call)
            session.flush()
            self.call_id = call.id

    def tearDown(self):
        self.engine.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _add_subscription(self, events, *, is_active=True, url="https://example.com/hook"):
        with self.scope() as session:
            subscription = WebhookSubscription(
                user_id=self.user_id,
                url=url,
                events=events,
                is_active=is_active,
            )
            session.add(subscription)
            session.flush()
            return subscription.id

    def _enqueue(self, event_type, payload=None):
        with self.scope() as session:
            call = session.get(Call, self.call_id)
            return enqueue_for_event(
                session,
                event_type,
                call,
                payload or {"call_session_id": call.call_session_id, "event_marker": event_type},
            )

    def test_enqueues_only_subscribed_events_and_skips_duplicates(self):
        self._add_subscription(["finish", "lost"])
        self.assertEqual(self._enqueue("incoming"), 0)
        self.assertEqual(self._enqueue("finish"), 1)
        self.assertEqual(self._enqueue("finish"), 0)

        with self.scope() as session:
            items = session.exec(select(WebhookDelivery)).all()
            self.assertEqual(len(items), 1)
            item = items[0]
            self.assertEqual(item.status, STATUS_PENDING)
            self.assertEqual(item.event_type, "finish")
            self.assertEqual(item.call_session_id, 555001)
            self.assertEqual(item.call_id, self.call_id)
            payload = item.payload
            self.assertEqual(payload["delivery_id"], item.id)
            self.assertEqual(payload["event"], "finish")
            self.assertEqual(payload["call_id"], self.call_id)
            self.assertEqual(payload["call_session_id"], 555001)
            self.assertEqual(payload["call"]["contact_phone_number"], "+79990001122")
            self.assertEqual(payload["data"]["event_marker"], "finish")

    def test_inactive_subscription_gets_nothing(self):
        self._add_subscription(["finish"], is_active=False)
        self.assertEqual(self._enqueue("finish"), 0)

    def test_process_success_marks_sent_and_keeps_response(self):
        self._add_subscription(["finish"])
        self._enqueue("finish")
        with patch.object(
            service, "send_delivery", return_value=(200, "accepted")
        ) as sender:
            result = process_due_deliveries()
        self.assertEqual(result, {"claimed": 1, "sent": 1, "failed": 0, "retried": 0})
        self.assertEqual(sender.call_count, 1)
        with self.scope() as session:
            item = session.exec(select(WebhookDelivery)).one()
            self.assertEqual(item.status, STATUS_SENT)
            self.assertEqual(item.attempts, 1)
            self.assertEqual(item.http_status, 200)
            self.assertEqual(item.response_excerpt, "accepted")
            self.assertIsNotNone(item.delivered_at)
            self.assertIsNone(item.last_error)

    def test_retries_server_errors_until_failed(self):
        self._add_subscription(["finish"])
        self._enqueue("finish")
        error = DeliveryError("HTTP 500", http_status=500, terminal=False)
        with patch.object(service, "RETRY_DELAYS", (0, 0, 0, 0)):
            with patch.object(service, "send_delivery", side_effect=error):
                first = process_due_deliveries()
                self.assertEqual(first["retried"], 1)
                for _ in range(4):
                    process_due_deliveries()
        with self.scope() as session:
            item = session.exec(select(WebhookDelivery)).one()
            self.assertEqual(item.status, STATUS_FAILED)
            self.assertEqual(item.attempts, 5)
            self.assertEqual(item.last_error, "HTTP 500")

    def test_client_error_after_retries_is_terminal(self):
        self._add_subscription(["finish"])
        self._enqueue("finish")
        error = DeliveryError(
            "HTTP 404", http_status=404, response_excerpt="not found", terminal=True
        )
        with patch.object(service, "send_delivery", side_effect=error):
            result = process_due_deliveries()
        self.assertEqual(result["failed"], 1)
        with self.scope() as session:
            item = session.exec(select(WebhookDelivery)).one()
            self.assertEqual(item.status, STATUS_FAILED)
            self.assertEqual(item.attempts, 1)
            self.assertEqual(item.http_status, 404)
            self.assertEqual(item.response_excerpt, "not found")

    def test_manual_retry_resets_only_own_failed_delivery(self):
        self._add_subscription(["finish"])
        self._enqueue("finish")
        with patch.object(
            service, "send_delivery", side_effect=DeliveryError("boom", terminal=True)
        ):
            process_due_deliveries()
        with self.scope() as session:
            item = session.exec(select(WebhookDelivery)).one()
            delivery_id = item.id

        with self.scope() as session:
            self.assertIsNone(retry_delivery(session, delivery_id, user_id=999999))
        with self.scope() as session:
            item = retry_delivery(session, delivery_id, user_id=self.user_id)
            self.assertEqual(item.status, STATUS_PENDING)
            self.assertEqual(item.attempts, 0)
            self.assertIsNone(item.last_error)
            self.assertIsNone(item.http_status)

    def test_send_delivery_posts_plain_json(self):
        captured = {}

        def fake_urlopen(request, timeout=None):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse(b"ok", 201)

        snapshot = {
            "id": 77,
            "url": "https://example.com/hook",
            "event_type": "finish",
            "payload": {"delivery_id": 77, "event": "finish", "data": {"text": "привет"}},
        }
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            status, excerpt = send_delivery(snapshot)
        self.assertEqual(status, 201)
        self.assertEqual(excerpt, "ok")
        self.assertEqual(captured["timeout"], service.settings.OUTBOUND_WEBHOOK_TIMEOUT)
        request = captured["request"]
        self.assertEqual(request.full_url, "https://example.com/hook")
        self.assertEqual(request.get_method(), "POST")
        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertTrue(headers["content-type"].startswith("application/json"))
        self.assertEqual(headers["x-webhook-id"], "77")
        self.assertEqual(headers["x-webhook-event"], "finish")
        self.assertNotIn("x-webhook-signature", headers)
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["data"]["text"], "привет")


if __name__ == "__main__":
    unittest.main()
