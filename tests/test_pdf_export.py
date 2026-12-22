import unittest
from datetime import datetime

from sqlmodel import Session, SQLModel, create_engine

from calls_web.models import CALLS_TABLES, Call
from calls_web.services.pdf import build_call_pdf


class CallPdfExportTest(unittest.TestCase):
    def test_builds_pdf_with_cyrillic_and_tags(self):
        engine = create_engine("sqlite://")
        SQLModel.metadata.create_all(engine, tables=CALLS_TABLES)

        with Session(engine) as session:
            call = Call(
                call_session_id=123456,
                direction="in",
                contact_phone_number="79990000000",
                start_time=datetime(2026, 12, 13, 12, 30, 0),
                call_status="received",
                call_source="sip",
                call_record_duration=75,
                tags=[{
                    "dictionary_id": 1,
                    "dictionary_name": "Жалобы",
                    "dictionary_color": "#FF0000",
                    "dictionary_type": "client",
                }],
                conversation=(
                    "(К: 0-5) Здравствуйте, я недоволен.\n"
                    "(О: 5-10) Добрый день, сейчас разберёмся."
                ),
            )
            session.add(call)
            session.commit()
            session.refresh(call)

            content = build_call_pdf(session, call)

        self.assertTrue(content.startswith(b"%PDF"))
        self.assertGreater(len(content), 2000)


if __name__ == "__main__":
    unittest.main()
