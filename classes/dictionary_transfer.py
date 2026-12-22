# classes/dictionary_transfer.py
from typing import Iterable

from sqlmodel import Session, select

from entities.dictionary_entity import DictionaryEntity


def clean_phrases(values) -> list[str]:
    """Убирает пустые фразы и дубли без учёта регистра, сохраняя порядок."""
    result: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        phrase = str(value).strip()
        if not phrase:
            continue
        key = phrase.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(phrase)
    return result


def dictionary_to_payload(dictionary: DictionaryEntity) -> dict:
    """Данные словаря для переноса: без id, ключ переноса — name."""
    return {
        "name": dictionary.name,
        "type": dictionary.type or "both",
        "phrases": list(dictionary.phrases or []),
        "description": dictionary.description,
        "color": dictionary.color or "#CCCCCC",
        "problem_score": dictionary.problem_score,
    }


def export_dictionaries(session: Session) -> list[dict]:
    dictionaries = session.exec(
        select(DictionaryEntity).order_by(DictionaryEntity.name)
    ).all()
    return [dictionary_to_payload(dictionary) for dictionary in dictionaries]


def import_dictionaries(session: Session, items: Iterable[dict]) -> dict:
    """Upsert словарей по имени: совпавшее название перезаписывает содержимое."""
    existing: dict[str, DictionaryEntity] = {}
    for dictionary in session.exec(
        select(DictionaryEntity).order_by(DictionaryEntity.id)
    ).all():
        existing.setdefault(dictionary.name, dictionary)

    created = 0
    updated = 0
    total = 0

    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Каждый элемент импорта должен быть объектом JSON")
        total += 1
        name = str(item.get("name") or "").strip()
        if not name:
            raise ValueError("Название словаря не может быть пустым")
        values = {
            "name": name,
            "type": item.get("type") or "both",
            "phrases": clean_phrases(item.get("phrases")),
            "description": item.get("description"),
            "color": item.get("color") or "#CCCCCC",
            "problem_score": item.get("problem_score"),
        }
        dictionary = existing.get(name)
        if dictionary is None:
            dictionary = DictionaryEntity(**values)
            session.add(dictionary)
            existing[name] = dictionary
            created += 1
        else:
            for key, value in values.items():
                setattr(dictionary, key, value)
            session.add(dictionary)
            updated += 1

    session.flush()
    return {"created": created, "updated": updated, "total": total}
