# services/text_analyzer.py
import logging
from typing import List, Dict, Optional, Tuple, Set
from pydantic import BaseModel, Field
import pymorphy3
from rapidfuzz import fuzz, process
import re
from functools import lru_cache
from classes.term_normalizer import TermNormalizer
from entities.dictionary_entity import DictionaryType
from models.conversation_model import (
    ConversationAnalysis,
    ConversationCorrection,
    ConversationHighlight,
    ConversationModel,
)
from models.recognizer_models import Utterance

logger = logging.getLogger(__name__)


class MatchHighlight(BaseModel):
    phrase: str
    start_pos: int
    end_pos: int
    dictionary_name: str
    match_type: str


class AnalysisResult(BaseModel):
    matched_phrases: Dict[int, List[str]] = Field(default_factory=dict)
    rude_words: List[str] = Field(default_factory=list)
    greetings: List[str] = Field(default_factory=list)
    other_matches: Dict[str, List[str]] = Field(default_factory=dict)
    highlights: List[ConversationHighlight] = Field(default_factory=list)
    corrections: List[ConversationCorrection] = Field(default_factory=list)
    corrected_text: Optional[str] = None
    text_with_highlights: Optional[str] = None

    def model_dump(self, *args, **kwargs):
        return {
            'matched_phrases': self.matched_phrases,
            'rude_words': self.rude_words,
            'greetings': self.greetings,
            'other_matches': self.other_matches,
            'highlights': [highlight.model_dump() for highlight in self.highlights],
            'corrections': [correction.model_dump() for correction in self.corrections],
            'corrected_text': self.corrected_text,
            'text_with_highlights': self.text_with_highlights
        }


class EnhancedMorphAnalyzer:
    """Улучшенный морфологический анализатор с кэшированием"""

    def __init__(self):
        self.morph = pymorphy3.MorphAnalyzer()
        self.normalize_cache = {}
        self.phrase_normalize_cache = {}
        self.stop_words = {
            "я", "мне", "меня", "ты", "тебе", "тебя", "он", "его", "ей", "она",
            "мы", "нам", "нас", "вы", "вам", "вас", "они", "им", "их",
            "в", "на", "за", "под", "над", "от", "до", "из", "к", "по", "со", "у",
            "и", "а", "но", "да", "или", "ли", "же", "бы", "вот", "всё", "все",
            "не", "ни", "как", "так", "то", "это", "что", "чтоб", "чтобы", "для",
            "о", "об", "про", "с", "со", "из-за", "из", "от", "до", "по", "под",
            "над", "перед", "при", "через", "сквозь", "между", "среди", "вокруг"
        }

    @lru_cache(maxsize=10000)
    def normalize_word(self, word: str) -> str:
        """Нормализация одного слова"""
        try:
            parsed = self.morph.parse(word)[0]
            return parsed.normal_form
        except:
            return word.lower()

    def normalize_phrase(self, phrase: str) -> str:
        """Нормализация целой фразы с кэшированием"""
        if phrase in self.phrase_normalize_cache:
            return self.phrase_normalize_cache[phrase]

        words = re.findall(r'\b\w+\b', phrase.lower())
        normalized_words = [self.normalize_word(word) for word in words]
        result = ' '.join(normalized_words)

        self.phrase_normalize_cache[phrase] = result
        return result

    def get_phrase_keywords(self, phrase: str) -> Set[str]:
        """Извлечение ключевых слов из фразы (исключая стоп-слова)"""
        words = re.findall(r'\b\w+\b', phrase.lower())
        keywords = {self.normalize_word(word) for word in words
                    if len(word) > 2 and word not in self.stop_words}
        return keywords

    def is_stop_word(self, word: str) -> bool:
        """Проверка, является ли слово стоп-словом"""
        return word.lower() in self.stop_words


class EnhancedTextAnalyzer:
    """Улучшенный анализатор текста с учетом морфологии целых фраз"""

    def __init__(self):
        self.morph = EnhancedMorphAnalyzer()
        self.word_pattern = re.compile(r'\b\w+\b')

    def find_exact_phrase_positions(self, phrase: str, text: str) -> List[Tuple[int, int]]:
        """Точный поиск позиций фразы с учетом границ слов"""
        # Используем границы слов для точного поиска
        pattern = re.compile(r'\b' + re.escape(phrase) + r'\b', re.IGNORECASE)
        return [(match.start(), match.end()) for match in pattern.finditer(text)]

    def find_normalized_phrase_positions(self, phrase: str, text: str) -> List[Tuple[int, int]]:
        """Поиск позиций нормализованной фразы с учетом границ слов"""
        norm_phrase = self.morph.normalize_phrase(phrase)
        norm_text = self.morph.normalize_phrase(text)

        # Ищем нормализованную фразу в нормализованном тексте с границами слов
        pattern = re.compile(r'\b' + re.escape(norm_phrase) + r'\b', re.IGNORECASE)
        matches = list(pattern.finditer(norm_text))

        if not matches:
            return []

        # Преобразуем позиции из нормализованного текста в оригинальный
        original_positions = []
        text_words = list(self.word_pattern.finditer(text))
        norm_text_words = list(self.word_pattern.finditer(norm_text))

        for match in matches:
            # Находим соответствующие слова в оригинальном тексте
            start_idx = len(norm_text[:match.start()].split())
            end_idx = len(norm_text[:match.end()].split())

            if start_idx < len(text_words) and end_idx <= len(text_words):
                start_pos = text_words[start_idx].start()
                end_pos = text_words[end_idx - 1].end() if end_idx > 0 else text_words[-1].end()
                original_positions.append((start_pos, end_pos))

        return original_positions

    def find_contextual_phrase_positions(self, phrase: str, text: str, threshold: float = 0.75) -> List[
        Tuple[int, int]]:
        """Поиск фраз в контексте с учетом ключевых слов (только для анализа, не для подсветки)"""
        norm_phrase = self.morph.normalize_phrase(phrase)
        norm_text = self.morph.normalize_phrase(text)

        phrase_words = norm_phrase.split()
        text_words = norm_text.split()

        if len(phrase_words) < 2:
            return []

        # Получаем ключевые слова фразы (исключая стоп-слова)
        keywords = [word for word in phrase_words if not self.morph.is_stop_word(word)]

        if not keywords:
            return []

        # Ищем позиции ключевых слов в тексте с учетом границ слов
        keyword_positions = {}
        for keyword in keywords:
            # Используем границы слов для поиска ключевых слов
            pattern = re.compile(r'\b' + re.escape(keyword) + r'\b', re.IGNORECASE)
            for match in pattern.finditer(norm_text):
                word_start = match.start()
                word_idx = len(norm_text[:word_start].split())
                if keyword not in keyword_positions:
                    keyword_positions[keyword] = []
                keyword_positions[keyword].append(word_idx)

        # Проверяем, есть ли все ключевые слова в тексте
        if len(keyword_positions) < len(keywords):
            return []

        # Ищем последовательности, где ключевые слова идут в правильном порядке
        positions = []

        # Для каждого вхождения первого ключевого слова
        first_keyword = keywords[0]
        if first_keyword in keyword_positions:
            for start_idx in keyword_positions[first_keyword]:
                current_idx = start_idx
                matched_keywords = [first_keyword]

                # Проверяем, идут ли остальные ключевые слова в правильном порядке
                for keyword in keywords[1:]:
                    if keyword in keyword_positions:
                        # Ищем следующее ключевое слово после current_idx
                        found = False
                        for next_idx in keyword_positions[keyword]:
                            if next_idx > current_idx:
                                current_idx = next_idx
                                matched_keywords.append(keyword)
                                found = True
                                break
                        if not found:
                            break

                # Если нашли все ключевые слова в правильном порядке
                if len(matched_keywords) == len(keywords):
                    # Находим позиции в оригинальном тексте
                    text_matches = list(self.word_pattern.finditer(text))
                    if start_idx < len(text_matches) and current_idx < len(text_matches):
                        start_pos = text_matches[start_idx].start()
                        end_pos = text_matches[current_idx].end()
                        positions.append((start_pos, end_pos))

        return positions

    def is_phrase_in_text(self, phrase: str, text: str, threshold: float = 0.9) -> Tuple[
        bool, str, List[Tuple[int, int]]]:
        """
        Проверка вхождения фразы с учетом морфологии
        Возвращает разные типы совпадений для анализа
        """
        # 1. Точное совпадение с границами слов
        exact_positions = self.find_exact_phrase_positions(phrase, text)
        if exact_positions:
            return True, "exact", exact_positions

        # 2. Нормализованное совпадение с границами слов
        normalized_positions = self.find_normalized_phrase_positions(phrase, text)
        if normalized_positions:
            return True, "normalized", normalized_positions

        # 3. Контекстуальное совпадение (только для анализа, не для подсветки)
        contextual_positions = self.find_contextual_phrase_positions(phrase, text, threshold)
        if contextual_positions:
            return True, "contextual", contextual_positions

        return False, "none", []

    def add_highlights_to_text(self, text: str, highlights: List[ConversationHighlight]) -> str:
        """Добавление подсветок с обработкой пересечений"""
        if not highlights:
            return text

        # Сортируем подсветки по начальной позиции
        sorted_highlights = sorted(highlights, key=lambda x: x.start_pos)

        # Обрабатываем пересекающиеся подсветки
        merged_highlights = []
        current_highlight = None

        for highlight in sorted_highlights:
            if current_highlight is None:
                current_highlight = highlight
            elif highlight.start_pos <= current_highlight.end_pos:
                # Объединяем пересекающиеся подсветки
                current_highlight = ConversationHighlight(
                    phrase=f"{current_highlight.phrase}|{highlight.phrase}",
                    start_pos=min(current_highlight.start_pos, highlight.start_pos),
                    end_pos=max(current_highlight.end_pos, highlight.end_pos),
                    dictionary_name=current_highlight.dictionary_name,
                    dictionary_id=current_highlight.dictionary_id,
                    dictionary_color=current_highlight.dictionary_color,
                    match_type="merged"
                )
            else:
                merged_highlights.append(current_highlight)
                current_highlight = highlight

        if current_highlight:
            merged_highlights.append(current_highlight)

        # Быстрое построение результата
        result_parts = []
        last_pos = 0

        for highlight in merged_highlights:
            if highlight.start_pos > last_pos:
                result_parts.append(text[last_pos:highlight.start_pos])

            highlighted_text = text[highlight.start_pos:highlight.end_pos]
            result_parts.append(
                f'<mark style="background-color:{highlight.dictionary_color or "#cccccc"}" class="match {highlight.match_type}" data-dict-name="{highlight.dictionary_name}" data-dict="{highlight.dictionary_id}">{highlighted_text}</mark>'
            )
            last_pos = highlight.end_pos

        if last_pos < len(text):
            result_parts.append(text[last_pos:])

        return ''.join(result_parts)


class TextAnalyzer:
    """Основной класс анализатора с улучшенной морфологией"""

    def __init__(self):
        self.enhanced_analyzer = EnhancedTextAnalyzer()
        self.preprocessed_dictionaries = {}

        # Кэш анализа
        self.analysis_cache = {}
        self.cache_hits = 0
        self.cache_misses = 0

    def preprocess_dictionaries(self, dictionaries: List[Dict]) -> None:
        """Предварительная обработка словарей"""
        self.preprocessed_dictionaries = {}
        for dictionary in dictionaries:
            dict_id = dictionary["id"]
            self.preprocessed_dictionaries[dict_id] = {
                'original': dictionary,
                'normalized_phrases': [self.enhanced_analyzer.morph.normalize_phrase(phrase)
                                       for phrase in dictionary["phrases"]],
                'phrase_keywords': [self.enhanced_analyzer.morph.get_phrase_keywords(phrase)
                                    for phrase in dictionary["phrases"]]
            }

    def analyze_utterance(
            self,
            utterance: Utterance,
            dictionaries: List[Dict],
            normalizer: Optional[TermNormalizer] = None,
    ) -> AnalysisResult:
        """Улучшенный анализ высказывания с учетом морфологии и терминов"""
        correction = normalizer.apply(utterance.text) if normalizer else None
        analysis_text = correction.corrected_text if correction else utterance.text
        terms_signature = normalizer.signature if normalizer else ""
        cache_key = (
            f"{utterance.speaker}_{analysis_text}_"
            f"{hash(str(dictionaries))}_{hash(terms_signature)}"
        )

        if cache_key in self.analysis_cache:
            self.cache_hits += 1
            return self.analysis_cache[cache_key]

        self.cache_misses += 1
        result = AnalysisResult()
        if correction:
            result.corrected_text = correction.corrected_text
            result.corrections = [
                ConversationCorrection(**item.model_dump()) for item in correction.corrections
            ]

        # Предварительная обработка словарей, если не сделана
        if not self.preprocessed_dictionaries:
            self.preprocess_dictionaries(dictionaries)

        # Анализ для каждого словаря
        for dictionary in dictionaries:
            dict_type = dictionary["type"]
            if ((dict_type == DictionaryType.CLIENT and utterance.speaker != "client")
                    or (dict_type == DictionaryType.OPERATOR and utterance.speaker != "operator")):
                continue

            matched = []
            for phrase in dictionary["phrases"]:
                # Для коротких фраз (1-2 слова) используем более строгий порог
                phrase_word_count = len(phrase.split())
                threshold = 0.95 if phrase_word_count <= 2 else 0.9

                found, match_type, positions = self.enhanced_analyzer.is_phrase_in_text(
                    phrase, analysis_text, threshold
                )

                if found:
                    # ДЛЯ ПОДСВЕТКИ: добавляем только точные и нормализованные совпадения
                    # contextual оставляем только для анализа, но не для визуализации
                    if match_type in ["exact", "normalized"]:
                        # Дополнительная проверка: убедимся, что это действительно полное совпадение
                        valid_match = True
                        for start_pos, end_pos in positions:
                            found_text = analysis_text[start_pos:end_pos]
                            # Проверяем, что найденный текст соответствует фразе
                            if match_type == "exact":
                                if found_text.lower() != phrase.lower():
                                    valid_match = False
                                    break
                            elif match_type == "normalized":
                                norm_phrase = self.enhanced_analyzer.morph.normalize_phrase(phrase)
                                norm_found = self.enhanced_analyzer.morph.normalize_phrase(found_text)
                                if norm_found != norm_phrase:
                                    valid_match = False
                                    break

                        if valid_match:
                            matched.append(phrase)
                            for start_pos, end_pos in positions:
                                original_start, original_end = (
                                    correction.map_span(start_pos, end_pos)
                                    if correction else (start_pos, end_pos)
                                )
                                result.highlights.append(
                                    ConversationHighlight(
                                        phrase=phrase,
                                        start_pos=original_start,
                                        end_pos=original_end,
                                        dictionary_name=dictionary["name"],
                                        dictionary_id=dictionary["id"],
                                        dictionary_color=dictionary["color"],
                                        dictionary_type=dictionary["type"],
                                        match_type=match_type
                                    )
                                )

                    # ДЛЯ АНАЛИЗА: contextual тоже считаем найденным, но не подсвечиваем
                    elif match_type == "contextual":
                        matched.append(phrase)
                        # Не добавляем в highlights, только в matched_phrases для анализа

            if matched:
                result.matched_phrases[dictionary["id"]] = matched

        # Создаем текст с подсветками (позиции уже переведены в оригинал)
        if result.highlights:
            result.text_with_highlights = self.enhanced_analyzer.add_highlights_to_text(
                utterance.text, result.highlights
            )
        else:
            result.text_with_highlights = utterance.text

        # Сохраняем в кэш
        self.analysis_cache[cache_key] = result
        if len(self.analysis_cache) > 1000:
            self.analysis_cache.clear()

        return result

    # Остальные методы остаются без изменений
    def analyze_conversation_batch(
            self,
            conversation: List[Dict | Utterance],
            dictionaries: List[Dict],
            normalizer: Optional[TermNormalizer] = None,
    ) -> Dict[str, AnalysisResult]:
        """Пакетный анализ разговора"""
        results = {}

        for utterance_dict in conversation:
            utterance = Utterance(**utterance_dict) if isinstance(utterance_dict, dict) else utterance_dict
            results[f"{utterance.speaker}_{utterance.start_time}"] = self.analyze_utterance(
                utterance, dictionaries, normalizer
            )

        logger.info(
            f"Cache stats: hits={self.cache_hits}, misses={self.cache_misses}, ratio={self.cache_hits / (self.cache_hits + self.cache_misses) if self.cache_hits + self.cache_misses > 0 else 0:.2f}")

        return results

    def get_conversation_with_highlights(
            self,
            conversation: List[Dict | Utterance],
            dictionaries: List[Dict],
            recording_id: int,
            normalizer: Optional[TermNormalizer] = None,
    ) -> List[ConversationModel]:
        """Быстрое получение разговора с подсветками"""
        analyzed = self.analyze_conversation_batch(conversation, dictionaries, normalizer)
        result = []

        for utterance_dict in conversation:
            utterance = Utterance(**utterance_dict) if isinstance(utterance_dict, dict) else utterance_dict
            key = f"{utterance.speaker}_{utterance.start_time}"
            analysis = analyzed[key]

            result.append(ConversationModel(
                recording_id=recording_id,
                speaker=utterance.speaker,
                text=utterance.text,
                text_with_highlights=analysis.text_with_highlights,
                start_time=utterance.start_time,
                end_time=utterance.end_time,
                analysis=ConversationAnalysis(
                    matched_phrases=analysis.matched_phrases,
                    highlights=analysis.highlights,
                    corrections=analysis.corrections,
                    corrected_text=analysis.corrected_text,
                )
            ))

        return result

    def clear_cache(self):
        """Очистка кэша"""
        self.analysis_cache.clear()
        self.enhanced_analyzer.morph.normalize_word.cache_clear()