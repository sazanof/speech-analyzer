import unittest

from classes.conversation_analyzer import ConversationAnalyzer
from models.recognizer_models import Utterance


class MergeAdjacentUtterancesTest(unittest.TestCase):
    def test_merges_same_speaker_with_short_pause(self):
        utterances = [
            Utterance(speaker="client", text="Здравствуйте", start_time=0.0, end_time=1.0),
            Utterance(speaker="client", text="подскажите", start_time=1.5, end_time=3.0),
        ]

        merged = ConversationAnalyzer.merge_adjacent_utterances(utterances)

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].text, "Здравствуйте подскажите")
        self.assertEqual(merged[0].start_time, 0.0)
        self.assertEqual(merged[0].end_time, 3.0)

    def test_keeps_pause_and_speaker_changes(self):
        utterances = [
            Utterance(speaker="client", text="Первый", start_time=0.0, end_time=1.0),
            Utterance(speaker="client", text="Второй", start_time=5.0, end_time=6.0),
            Utterance(speaker="operator", text="Ответ", start_time=6.2, end_time=7.0),
        ]

        merged = ConversationAnalyzer.merge_adjacent_utterances(utterances)

        self.assertEqual([u.text for u in merged], ["Первый", "Второй", "Ответ"])


class AnalyzeConversationTest(unittest.TestCase):
    def test_sorts_channels_by_time_and_calculates_duration(self):
        analysis = ConversationAnalyzer.analyze_conversation(
            client_segments=[
                {"text": "клиент 1", "start": 0.0, "end": 1.0},
                {"text": "клиент 2", "start": 4.0, "end": 5.0},
            ],
            operator_segments=[
                {"text": "оператор 1", "start": 2.0, "end": 3.0},
            ],
        )

        self.assertEqual([u.speaker for u in analysis.utterances], ["client", "operator", "client"])
        self.assertEqual(analysis.duration, 5.0)

    def test_empty_conversation(self):
        analysis = ConversationAnalyzer.analyze_conversation([], [])

        self.assertEqual(analysis.utterances, [])
        self.assertEqual(analysis.duration, 0)


if __name__ == "__main__":
    unittest.main()
