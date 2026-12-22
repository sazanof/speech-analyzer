import unittest

from classes.term_normalizer import TermNormalizer, phonetic_key
from classes.text_analyzer import TextAnalyzer
from models.recognizer_models import Utterance

TERMS = [{
    "canonical": "Мосгортур",
    "aliases": [
        "мозгадур",
        "мускуртур",
        "мосгордур",
        "Мозга тор",
        "Моск-тур",
    ],
    "auto_match": True,
    "is_active": True,
}]


class PhoneticKeyTest(unittest.TestCase):
    def test_voiced_and_vowels_are_normalized(self):
        self.assertEqual(phonetic_key("Мосгортур"), phonetic_key("мускуртур"))
        self.assertEqual(phonetic_key("мозгадур"), phonetic_key("мозгадур"))

    def test_common_words_are_far_from_company_name(self):
        self.assertLess(phonetic_key("город"), phonetic_key("мосгортур"))
        self.assertNotEqual(phonetic_key("молоко"), phonetic_key("мосгортур"))


class TermNormalizerTest(unittest.TestCase):
    def setUp(self):
        self.normalizer = TermNormalizer(TERMS)

    def test_exact_alias_replaced_and_case_preserved(self):
        result = self.normalizer.apply("это мозгадур звонит")
        self.assertEqual(result.corrected_text, "это мосгортур звонит")
        self.assertEqual(len(result.corrections), 1)
        self.assertEqual(result.corrections[0].canonical, "Мосгортур")
        self.assertEqual(result.corrections[0].match_type, "exact")

    def test_multiword_and_hyphenated_aliases(self):
        result = self.normalizer.apply("Компания Мозга тор и Моск-тур")
        self.assertEqual(result.corrected_text, "Компания Мосгортур и Мосгортур")
        self.assertEqual([item.alias for item in result.corrections], ["Мозга тор", "Моск-тур"])

    def test_phonetic_auto_match_for_unknown_word(self):
        result = self.normalizer.apply("музгуртур сказал")
        self.assertEqual(result.corrected_text, "мосгортур сказал")
        self.assertEqual(result.corrections[0].match_type, "phonetic")

    def test_common_words_are_not_replaced(self):
        text = "вчера весь день гулял по городу, купил молоко"
        result = self.normalizer.apply(text)
        self.assertEqual(result.corrected_text, text)
        self.assertEqual(result.corrections, [])

    def test_position_map_points_to_original_alias(self):
        result = self.normalizer.apply("Здравствуйте, мозгадур вас беспокоит")
        corrected_start = result.corrected_text.index("мосгортур")
        original_start, original_end = result.map_span(
            corrected_start, corrected_start + len("мосгортур")
        )
        self.assertEqual(result.text[original_start:original_end], "мозгадур")

    def test_correct_inflection_is_not_rewritten(self):
        result = self.normalizer.apply("Компания Мосгортура беспокоит")
        self.assertEqual(result.corrected_text, "Компания Мосгортура беспокоит")
        self.assertEqual(result.corrections, [])

    def test_acronym_case_is_preserved(self):
        self.assertEqual(
            TermNormalizer._case_for_surface("хттпслово", "HTTP тест"),
            "HTTP тест",
        )
        self.assertEqual(
            TermNormalizer._case_for_surface("мозгадур", "Мосгортур"),
            "мосгортур",
        )

    def test_inactive_term_is_ignored(self):
        normalizer = TermNormalizer([{**TERMS[0], "is_active": False}])
        result = normalizer.apply("мозгадур")
        self.assertEqual(result.corrected_text, "мозгадур")


class DictionaryMatchingWithTermsTest(unittest.TestCase):
    def test_highlight_uses_original_word(self):
        analyzer = TextAnalyzer()
        normalizer = TermNormalizer(TERMS)
        dictionaries = [{
            "id": 4,
            "name": "BI. Названа компания",
            "color": "#63FF3C",
            "type": "operator",
            "phrases": ["Мосгортур"],
        }]
        utterance = Utterance(
            speaker="operator",
            text="Мозгадур вас беспокоит",
            start_time=0.0,
            end_time=1.0,
        )

        result = analyzer.analyze_utterance(utterance, dictionaries, normalizer)

        self.assertIn("Мосгортур", result.matched_phrases[4][0])
        self.assertEqual(len(result.highlights), 1)
        self.assertEqual(result.highlights[0].start_pos, 0)
        self.assertEqual(result.highlights[0].end_pos, len("Мозгадур"))
        self.assertIn("Мозгадур", result.text_with_highlights)
        self.assertEqual(result.corrections[0].canonical, "Мосгортур")


if __name__ == "__main__":
    unittest.main()
