# classes/term_normalizer.py
"""Приведение искажённых ASR-слов к каноническим терминам.

Пользователь заводит термин («Мосгортур») и список вариантов, которые
распознаёт Whisper («мозгадур», «мускуртур», ...). Перед разметкой по
словарям текст прогоняется через этот нормализатор: варианты заменяются
каноном, а позиции замен запоминаются, чтобы подсветка в интерфейсе
указывала на исходные слова.
"""
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from rapidfuzz import fuzz

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_VOWELS = set("аеёиоуыэюя")
_VOICE = str.maketrans({
    "б": "п", "в": "ф", "г": "к", "д": "т", "ж": "ш",
    "з": "с", "ц": "с", "ч": "ш", "щ": "ш", "й": "и",
})

PHONETIC_THRESHOLD = 85.0
MIN_PHONETIC_LENGTH = 5


def _fold(value: str) -> str:
    return value.casefold().replace("ё", "е")


def phonetic_key(value: str) -> str:
    """Согласный скелет слова с слиянием звонких/глухих.

    «Мосгортур» -> «мскртр», «мозгадур» -> «мсктр», «мускуртур» -> «мскртр».
    """
    text = _fold(value).translate(_VOICE)
    consonants = "".join(ch for ch in text if ch.isalpha() and ch not in _VOWELS)
    result = []
    for char in consonants:
        if not result or result[-1] != char:
            result.append(char)
    return "".join(result)


def _token_key(tokens: Sequence[str]) -> str:
    return " ".join(_fold(token) for token in tokens)


@dataclass
class Correction:
    alias: str
    canonical: str
    start_pos: int
    end_pos: int
    match_type: str

    def model_dump(self) -> Dict[str, str | int]:
        return {
            "alias": self.alias,
            "canonical": self.canonical,
            "start_pos": self.start_pos,
            "end_pos": self.end_pos,
            "match_type": self.match_type,
        }


@dataclass
class CorrectionResult:
    text: str
    corrected_text: str
    corrections: List[Correction] = field(default_factory=list)
    _position_map: List[int] = field(default_factory=list, repr=False)

    def map_span(self, start: int, end: int) -> Tuple[int, int]:
        """Переводит позиции в исправленном тексте в позиции оригинала."""
        if not self._position_map:
            return start, end
        last = len(self._position_map) - 1
        start = min(max(start, 0), last)
        end = min(max(end, 0), last)
        return self._position_map[start], self._position_map[end]


class TermNormalizer:
    """Ищет варианты терминов и заменяет их каноном.

    Порядок: точное совпадение варианта -> нормализованная форма (pymorphy3)
    -> фонетический автоподбор для одиночных незнакомых слов.
    """

    def __init__(self, terms: Iterable[dict], morph=None):
        if morph is None:
            # Ленивый импорт, чтобы не было цикла text_analyzer <-> term_normalizer.
            from classes.text_analyzer import EnhancedMorphAnalyzer

            morph = EnhancedMorphAnalyzer()
        self.morph = morph
        self.exact_map: Dict[str, dict] = {}
        self.normalized_map: Dict[str, dict] = {}
        self.auto_terms: List[dict] = []
        self.max_tokens = 1
        self.signature = ""
        self._known_cache: Dict[str, bool] = {}
        self._load(terms)

    def _load(self, terms: Iterable[dict]) -> None:
        signature_parts = []
        for term in terms:
            if isinstance(term, dict):
                canonical = term.get("canonical")
                aliases = term.get("aliases") or []
                auto_match = bool(term.get("auto_match", True))
                is_active = bool(term.get("is_active", True))
            else:
                canonical = term.canonical
                aliases = term.aliases or []
                auto_match = bool(term.auto_match)
                is_active = bool(term.is_active)

            if not canonical or not is_active:
                continue

            canonical = canonical.strip()
            if not canonical:
                continue

            signature_parts.append(f"{canonical}|{auto_match}|{','.join(aliases)}")
            if auto_match:
                self.auto_terms.append({
                    "canonical": canonical,
                    "key": phonetic_key(canonical),
                })

            for alias in aliases:
                alias = str(alias).strip()
                if not alias:
                    continue
                tokens = _WORD_RE.findall(alias)
                if not tokens:
                    continue
                self.max_tokens = max(self.max_tokens, len(tokens))
                self.exact_map.setdefault(_token_key(tokens), {
                    "canonical": canonical,
                    "alias": alias,
                    "match_type": "exact",
                })
                normalized_tokens = [self.morph.normalize_word(_fold(token)) for token in tokens]
                self.normalized_map.setdefault(_token_key(normalized_tokens), {
                    "canonical": canonical,
                    "alias": alias,
                    "match_type": "normalized",
                })

        self.max_tokens = min(self.max_tokens, 6)
        self.signature = "|".join(sorted(signature_parts))

    @staticmethod
    def _case_for_surface(surface: str, canonical: str) -> str:
        # Не трогаем аббревиатуры вроде «HTTP» и «ФАС».
        if not surface or not canonical:
            return canonical
        rest_has_upper = any(char.isupper() for char in canonical[1:])
        if surface[0].islower() and canonical[0].isupper() and not rest_has_upper:
            return canonical[0].lower() + canonical[1:]
        return canonical

    def _match_auto(self, token: str) -> Optional[dict]:
        """Фонетический подбор для одиночного незнакомого слова."""
        if len(token) < MIN_PHONETIC_LENGTH or not self.auto_terms:
            return None

        folded = _fold(token)
        known = self._known_cache.get(folded)
        if known is None:
            known = self.morph.morph.parse(folded)[0].is_known
            self._known_cache[folded] = known
        if known:
            return None

        token_key = phonetic_key(token)
        if len(token_key) < 3:
            return None

        best = None
        best_ratio = 0.0
        for term in self.auto_terms:
            term_key = term["key"]
            if not term_key or token_key[0] != term_key[0]:
                continue
            ratio = fuzz.ratio(token_key, term_key)
            if ratio >= PHONETIC_THRESHOLD and ratio > best_ratio:
                best_ratio = ratio
                best = {
                    "canonical": term["canonical"],
                    "alias": token,
                    "match_type": "phonetic",
                }
        return best

    def apply(self, text: str) -> CorrectionResult:
        if not text:
            return CorrectionResult(text=text or "", corrected_text=text or "")

        tokens = [(match.start(), match.end(), match.group()) for match in _WORD_RE.finditer(text)]
        if not tokens:
            return CorrectionResult(text=text, corrected_text=text)

        parts: List[str] = []
        segments: List[Tuple[int, int, int, int, bool]] = []
        corrections: List[Correction] = []
        corrected_length = 0
        cursor = 0
        index = 0

        def emit_plain(start: int, end: int) -> None:
            nonlocal corrected_length
            if end <= start:
                return
            segments.append((
                corrected_length,
                corrected_length + (end - start),
                start,
                end,
                False,
            ))
            parts.append(text[start:end])
            corrected_length += end - start

        def emit_correction(start: int, end: int, match: dict) -> None:
            nonlocal corrected_length
            surface = text[start:end]
            canonical = self._case_for_surface(surface, match["canonical"])
            if _fold(surface) == _fold(canonical):
                emit_plain(start, end)
                return
            # «Мосгортура»/«Мосгортуре» — уже правильные формы, не ломаем падеж.
            if (self.morph.normalize_phrase(surface)
                    == self.morph.normalize_phrase(canonical)):
                emit_plain(start, end)
                return
            segments.append((corrected_length, corrected_length + len(canonical), start, end, True))
            parts.append(canonical)
            corrected_length += len(canonical)
            corrections.append(Correction(
                alias=surface,
                canonical=match["canonical"],
                start_pos=start,
                end_pos=end,
                match_type=match["match_type"],
            ))

        while index < len(tokens):
            match = None
            matched_tokens = 0
            start = end = 0

            max_count = min(self.max_tokens, len(tokens) - index)
            for count in range(max_count, 0, -1):
                span = tokens[index:index + count]
                start, end = span[0][0], span[-1][1]
                token_words = [item[2] for item in span]
                exact_key = _token_key(token_words)
                match = self.exact_map.get(exact_key)
                if match is None:
                    normalized_key = _token_key([
                        self.morph.normalize_word(_fold(word)) for word in token_words
                    ])
                    match = self.normalized_map.get(normalized_key)
                if match is not None:
                    matched_tokens = count
                    break

            if match is None and index < len(tokens):
                start, end, word = tokens[index]
                match = self._match_auto(word)
                matched_tokens = 1

            if match is not None:
                emit_plain(cursor, start)
                emit_correction(start, end, match)
                cursor = end
                index += matched_tokens
            else:
                index += 1

        emit_plain(cursor, len(text))
        corrected_text = "".join(parts)
        position_map = self._build_position_map(segments, len(corrected_text))
        return CorrectionResult(
            text=text,
            corrected_text=corrected_text,
            corrections=corrections,
            _position_map=position_map,
        )

    @staticmethod
    def _build_position_map(
            segments: List[Tuple[int, int, int, int, bool]],
            corrected_length: int,
    ) -> List[int]:
        position_map = [0] * (corrected_length + 1)
        for corrected_start, corrected_end, original_start, original_end, replaced in segments:
            if replaced:
                for offset in range(corrected_start, corrected_end):
                    position_map[offset] = original_start
                position_map[corrected_end] = original_end
            else:
                for offset in range(corrected_start, corrected_end + 1):
                    position_map[offset] = original_start + (offset - corrected_start)
        return position_map
