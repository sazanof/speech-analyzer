import unittest
from datetime import datetime
from types import SimpleNamespace

from classes.recording_status import (
    REANALYSIS_PRIORITY,
    derive_speech_status,
    recording_status_payload,
)
from entities.enums.recording_task_status import RecordingTaskStatus as Status


class DeriveSpeechStatusTest(unittest.TestCase):
    def test_new_recording(self):
        self.assertEqual(derive_speech_status(Status.NEW.value, Status.NEW.value), "new")

    def test_recognition_in_progress(self):
        self.assertEqual(
            derive_speech_status(Status.PENDING.value, Status.NEW.value),
            "recognizing",
        )

    def test_transcript_ready_without_analysis(self):
        self.assertEqual(
            derive_speech_status(Status.FINISHED.value, Status.NEW.value),
            "transcribed",
        )

    def test_regular_analysis(self):
        self.assertEqual(
            derive_speech_status(Status.FINISHED.value, Status.PENDING.value),
            "analyzing",
        )

    def test_reanalysis_queued(self):
        self.assertEqual(
            derive_speech_status(
                Status.FINISHED.value,
                Status.NEW.value,
                REANALYSIS_PRIORITY,
            ),
            "reanalyze_pending",
        )

    def test_reanalysis_in_progress(self):
        self.assertEqual(
            derive_speech_status(
                Status.FINISHED.value,
                Status.PENDING.value,
                REANALYSIS_PRIORITY,
            ),
            "reanalyzing",
        )

    def test_ready(self):
        self.assertEqual(
            derive_speech_status(Status.FINISHED.value, Status.FINISHED.value),
            "ready",
        )

    def test_failed_has_priority_over_other_states(self):
        self.assertEqual(
            derive_speech_status(Status.FINISHED.value, Status.FAILED.value),
            "failed",
        )
        self.assertEqual(
            derive_speech_status(Status.FAILED.value, Status.FINISHED.value),
            "failed",
        )

    def test_payload_includes_retry_state(self):
        next_at = datetime(2026, 12, 15, 12, 5, 0)
        recording = SimpleNamespace(
            id=7,
            recognize_status=Status.NEW.value,
            analysis_status=Status.NEW.value,
            analysis_priority=0,
            analysis_requested_at=None,
            recognize_attempts=2,
            recognize_next_attempt_at=next_at,
            recognize_error="Connection timed out",
        )
        payload = recording_status_payload(recording)
        self.assertEqual(payload["status"], "new")
        self.assertEqual(payload["attempts"], 2)
        self.assertEqual(payload["next_attempt_at"], next_at.isoformat())
        self.assertEqual(payload["error"], "Connection timed out")
        self.assertIn("max_attempts", payload)


if __name__ == "__main__":
    unittest.main()
