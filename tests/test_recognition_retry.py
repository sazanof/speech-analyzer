import unittest
from datetime import datetime

import requests

from classes.recognition_retry import (
    RecognitionError,
    is_retryable_recognition_error,
    parse_retry_delays,
    plan_recognition_retry,
    retry_delay_seconds,
)


def _http_error(status_code: int) -> requests.exceptions.HTTPError:
    response = requests.Response()
    response.status_code = status_code
    return requests.exceptions.HTTPError(response=response)


class RecognitionRetryTest(unittest.TestCase):
    def test_parse_retry_delays(self):
        self.assertEqual(parse_retry_delays("60, 300, 900"), [60, 300, 900])
        self.assertEqual(parse_retry_delays(" 10 , bad, -5, 20 "), [10, 20])
        self.assertEqual(parse_retry_delays(""), [])

    def test_retry_delay_indexing_and_clamp(self):
        delays = [60, 300, 900]
        self.assertEqual(retry_delay_seconds(1, delays), 60)
        self.assertEqual(retry_delay_seconds(2, delays), 300)
        self.assertEqual(retry_delay_seconds(3, delays), 900)
        self.assertEqual(retry_delay_seconds(10, delays), 900)
        self.assertEqual(retry_delay_seconds(1, []), 0)

    def test_network_and_server_errors_are_retryable(self):
        self.assertTrue(is_retryable_recognition_error(
            requests.exceptions.ConnectTimeout("timed out")
        ))
        self.assertTrue(is_retryable_recognition_error(
            requests.exceptions.ConnectionError("reset")
        ))
        self.assertTrue(is_retryable_recognition_error(_http_error(503)))
        self.assertTrue(is_retryable_recognition_error(_http_error(429)))
        self.assertTrue(is_retryable_recognition_error(
            RecognitionError("download", retryable=True)
        ))

    def test_client_and_audio_errors_are_not_retryable(self):
        self.assertFalse(is_retryable_recognition_error(_http_error(404)))
        self.assertFalse(is_retryable_recognition_error(ValueError("not stereo")))
        self.assertFalse(is_retryable_recognition_error(
            RecognitionError("bad audio", retryable=False)
        ))

    def test_plan_returns_none_after_limit_or_non_retryable(self):
        now = datetime(2026, 12, 15, 12, 0, 0)
        error = requests.exceptions.ConnectTimeout("timed out")
        next_at = plan_recognition_retry(
            1, error, now=now, max_attempts=4, delays=[60, 300, 900]
        )
        self.assertEqual(next_at, datetime(2026, 12, 15, 12, 1, 0))
        next_at = plan_recognition_retry(
            2, error, now=now, max_attempts=4, delays=[60, 300, 900]
        )
        self.assertEqual(next_at, datetime(2026, 12, 15, 12, 5, 0))
        self.assertIsNone(plan_recognition_retry(
            4, error, now=now, max_attempts=4, delays=[60, 300, 900]
        ))
        self.assertIsNone(plan_recognition_retry(
            1, ValueError("bad audio"), now=now, max_attempts=4, delays=[60]
        ))


if __name__ == "__main__":
    unittest.main()
