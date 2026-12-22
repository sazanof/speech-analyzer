import unittest
from datetime import datetime, timedelta

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from calls_web.models import Call, Employee
from calls_web.services.unique_lost import check_unique_lost


class UniqueLostTestCase(unittest.TestCase):
    """Проверки алгоритма уникальных потерь на отдельной in-memory БД."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.employee = Employee(employee_id=1001, full_name="Оператор")
        self.session.add(self.employee)
        self.session.commit()
        self.session.refresh(self.employee)
        self.employee_db_id = self.employee.id
        self._session_counter = 0

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def _add_call(
        self,
        *,
        direction: str,
        status: str | None,
        start: datetime,
        phone: str = "+79990000000",
        employee_ids: list | None = None,
        employee_db_id: int | None = None,
        checked: bool | None = False,
        is_unique: bool = False,
        answer_time: datetime | None = None,
    ) -> Call:
        self._session_counter += 1
        call = Call(
            call_session_id=self._session_counter,
            direction=direction,
            call_status=status,
            contact_phone_number=phone,
            start_time=start,
            employee_ids=employee_ids,
            employee_id=employee_db_id,
            checked=checked,
            is_unique=is_unique,
            answer_time=answer_time,
        )
        self.session.add(call)
        self.session.commit()
        self.session.refresh(call)
        return call

    def test_answered_incoming_closes_lost(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(direction="in", status="lost", start=lost_at, employee_ids=[1001])
        answered = self._add_call(direction="in", status="received", start=lost_at + timedelta(minutes=5))

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(answered)
        self.assertTrue(lost.checked)
        self.assertFalse(lost.is_unique)
        self.assertEqual(answered.related_call_id, lost.id)

    def test_inflight_answered_closes_lost(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(direction="in", status="lost", start=lost_at, employee_ids=[1001])
        # Звонок ещё не завершён (call_status = None), но оператор уже ответил.
        answered = self._add_call(
            direction="in",
            status=None,
            start=lost_at + timedelta(minutes=5),
            answer_time=lost_at + timedelta(minutes=5, seconds=30),
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(answered)
        self.assertFalse(lost.is_unique)
        self.assertEqual(answered.related_call_id, lost.id)

    def test_successful_callback_from_group_closes_lost(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(direction="in", status="lost", start=lost_at, employee_ids=[1001])
        callback = self._add_call(
            direction="out",
            status="received",
            start=lost_at + timedelta(hours=1),
            employee_db_id=self.employee_db_id,
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(callback)
        self.assertTrue(lost.checked)
        self.assertFalse(lost.is_unique)
        self.assertEqual(callback.related_call_id, lost.id)

    def test_failed_callback_does_not_close_lost(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(direction="in", status="lost", start=lost_at, employee_ids=[1001])
        failed = self._add_call(
            direction="out",
            status="lost",
            start=lost_at + timedelta(minutes=10),
            employee_db_id=self.employee_db_id,
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(failed)
        self.assertTrue(lost.checked)
        self.assertTrue(lost.is_unique)
        self.assertIsNone(failed.related_call_id)

    def test_callback_from_other_employee_does_not_close_lost(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(direction="in", status="lost", start=lost_at, employee_ids=[1001])
        other = Employee(employee_id=2002, full_name="Другой оператор")
        self.session.add(other)
        self.session.commit()
        self.session.refresh(other)
        callback = self._add_call(
            direction="out",
            status="received",
            start=lost_at + timedelta(minutes=15),
            employee_db_id=other.id,
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(callback)
        self.assertTrue(lost.is_unique)
        self.assertIsNone(callback.related_call_id)

    def test_unique_after_24_hours(self):
        lost = self._add_call(
            direction="in",
            status="lost",
            start=datetime.now() - timedelta(hours=25),
            employee_ids=[1001],
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.assertTrue(lost.checked)
        self.assertTrue(lost.is_unique)

    def test_recent_lost_stays_pending(self):
        lost = self._add_call(
            direction="in",
            status="lost",
            start=datetime.now() - timedelta(hours=1),
            employee_ids=[1001],
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.assertFalse(lost.checked)
        self.assertFalse(lost.is_unique)

    def test_null_employee_ids_still_checks_answered(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(direction="in", status="lost", start=lost_at, employee_ids=None)
        answered = self._add_call(direction="in", status="received", start=lost_at + timedelta(minutes=5))

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(answered)
        self.assertFalse(lost.is_unique)
        self.assertEqual(answered.related_call_id, lost.id)

    def test_invalid_employee_ids_are_ignored(self):
        lost_at = datetime.now() - timedelta(hours=30)
        lost = self._add_call(
            direction="in",
            status="lost",
            start=lost_at,
            employee_ids=["мусор", 1001],
        )
        callback = self._add_call(
            direction="out",
            status="received",
            start=lost_at + timedelta(minutes=5),
            employee_db_id=self.employee_db_id,
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.session.refresh(callback)
        self.assertFalse(lost.is_unique)
        self.assertEqual(callback.related_call_id, lost.id)

    def test_null_checked_lost_call_is_processed(self):
        lost = self._add_call(
            direction="in",
            status="lost",
            start=datetime.now() - timedelta(hours=25),
            employee_ids=[1001],
            checked=None,
        )

        check_unique_lost(self.session)

        self.session.refresh(lost)
        self.assertTrue(lost.checked)
        self.assertTrue(lost.is_unique)

    def test_chain_of_missed_calls_is_not_unique(self):
        first_at = datetime.now() - timedelta(hours=30)
        first = self._add_call(direction="in", status="lost", start=first_at, employee_ids=[1001])
        second = self._add_call(
            direction="in",
            status="lost",
            start=first_at + timedelta(minutes=10),
            employee_ids=[1001],
        )
        answered = self._add_call(
            direction="in",
            status="received",
            start=first_at + timedelta(minutes=20),
        )

        check_unique_lost(self.session)

        self.session.refresh(first)
        self.session.refresh(second)
        self.session.refresh(answered)
        self.assertFalse(first.is_unique)
        self.assertFalse(second.is_unique)
        self.assertEqual(answered.related_call_id, second.id)


if __name__ == "__main__":
    unittest.main()
