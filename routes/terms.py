# routes/terms.py
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from sqlalchemy import update
from sqlmodel import select

from classes.term_normalizer import TermNormalizer
from database.database import write_session
from entities.enums.recording_task_status import RecordingTaskStatus
from entities.recording_entity import RecordingEntity
from entities.term_entity import (
    TermCorrection,
    TermCreate,
    TermEntity,
    TermPreviewRequest,
    TermPreviewResponse,
    TermRead,
    TermReanalyzeRequest,
    TermUpdate,
)
from models.success_response import SuccessResponse

terms = APIRouter(prefix="/terms", tags=["terms"])

MAX_ALIASES = 500
MAX_LENGTH = 200


def _clean_aliases(values: List[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values or []:
        alias = str(value).strip()
        if not alias:
            continue
        if len(alias) > MAX_LENGTH:
            raise HTTPException(
                status_code=400,
                detail=f"Слишком длинный вариант (максимум {MAX_LENGTH} символов)",
            )
        key = alias.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(alias)
    if len(result) > MAX_ALIASES:
        raise HTTPException(
            status_code=400,
            detail=f"Слишком много вариантов (максимум {MAX_ALIASES})",
        )
    return result


def _validate_terms(
        session,
        canonical: str,
        aliases: List[str],
        exclude_id: Optional[int] = None,
) -> None:
    canonical = (canonical or "").strip()
    if not canonical:
        raise HTTPException(status_code=400, detail="Канонический термин не может быть пустым")
    if len(canonical) > MAX_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Слишком длинный термин (максимум {MAX_LENGTH} символов)",
        )

    canonical_key = canonical.casefold()
    alias_keys = {alias.casefold() for alias in aliases}

    if canonical_key in alias_keys:
        raise HTTPException(
            status_code=400,
            detail="Вариант не может совпадать с каноническим термином",
        )

    existing: List[TermEntity] = session.exec(select(TermEntity)).all()
    for term in existing:
        if exclude_id is not None and term.id == exclude_id:
            continue
        if term.canonical.casefold() == canonical_key:
            raise HTTPException(
                status_code=400,
                detail=f"Термин «{term.canonical}» уже существует",
            )
        if term.canonical.casefold() in alias_keys:
            raise HTTPException(
                status_code=400,
                detail=f"Вариант совпадает с каноническим термином «{term.canonical}»",
            )
        occupied = {alias.casefold() for alias in (term.aliases or [])}
        duplicates = occupied & alias_keys
        if duplicates:
            alias = sorted(duplicates)[0]
            raise HTTPException(
                status_code=400,
                detail=f"Вариант «{alias}» уже привязан к термину «{term.canonical}»",
            )


@terms.get("", response_model=List[TermRead])
def read_terms():
    with write_session() as session:
        try:
            return session.exec(select(TermEntity).order_by(TermEntity.canonical)).all()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@terms.post("", response_model=TermRead)
def create_term(term: TermCreate):
    with write_session() as session:
        try:
            aliases = _clean_aliases(term.aliases)
            _validate_terms(session, term.canonical, aliases)
            db_term = TermEntity.model_validate({
                **term.model_dump(),
                "canonical": term.canonical.strip(),
                "aliases": aliases,
            })
            session.add(db_term)
            session.commit()
            session.refresh(db_term)
            return db_term
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@terms.patch("/{term_id}", response_model=TermRead)
def update_term(term_id: int, term: TermUpdate):
    with write_session() as session:
        try:
            db_term = session.get(TermEntity, term_id)
            if not db_term:
                raise HTTPException(status_code=404, detail="Term not found")

            data = term.model_dump(exclude_unset=True)
            canonical = data.get("canonical", db_term.canonical)
            aliases = _clean_aliases(data.get("aliases", db_term.aliases or []))
            _validate_terms(session, canonical, aliases, exclude_id=term_id)

            for key, value in data.items():
                if key == "aliases":
                    value = aliases
                elif key == "canonical":
                    value = value.strip()
                setattr(db_term, key, value)

            session.add(db_term)
            session.commit()
            session.refresh(db_term)
            return db_term
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@terms.delete("/{term_id}")
def delete_term(term_id: int):
    with write_session() as session:
        try:
            db_term = session.get(TermEntity, term_id)
            if not db_term:
                raise HTTPException(status_code=404, detail="Term not found")
            session.delete(db_term)
            session.commit()
            return SuccessResponse()
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@terms.post("/preview", response_model=TermPreviewResponse)
def preview_terms(payload: TermPreviewRequest):
    with write_session() as session:
        try:
            active_terms = session.exec(
                select(TermEntity).where(TermEntity.is_active == True)
            ).all()
            normalizer = TermNormalizer([{
                "canonical": term.canonical,
                "aliases": term.aliases,
                "auto_match": term.auto_match,
                "is_active": term.is_active,
            } for term in active_terms])
            result = normalizer.apply(payload.text)
            return TermPreviewResponse(
                text=result.text,
                corrected_text=result.corrected_text,
                corrections=[TermCorrection(**item.model_dump()) for item in result.corrections],
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@terms.post("/reanalyze", response_model=SuccessResponse)
def reanalyze_terms(payload: Optional[TermReanalyzeRequest] = None):
    """Помечает звонки на повторную разметку по словарям (без повторного ASR)."""
    recording_ids = payload.recording_ids if payload else None
    with write_session() as session:
        try:
            statement = update(RecordingEntity).where(
                RecordingEntity.recognize_status == RecordingTaskStatus.FINISHED.value,
                RecordingEntity.analysis_status.in_([
                    RecordingTaskStatus.PENDING.value,
                    RecordingTaskStatus.FINISHED.value,
                    RecordingTaskStatus.FAILED.value,
                ]),
            )
            if recording_ids:
                statement = statement.where(RecordingEntity.id.in_(recording_ids))
            result = session.execute(
                statement.values(analysis_status=RecordingTaskStatus.NEW.value)
            )
            return SuccessResponse(data={"updated": result.rowcount or 0})
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
