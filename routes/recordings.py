from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import update
from sqlmodel import select

from classes.recording_status import recording_status_payload
from database.database import write_session
from entities.enums.recording_task_status import RecordingTaskStatus
from entities.recording_entity import RecordingEntity
from models.recording_models import RecordingPost
from models.success_response import SuccessResponse

recordings = APIRouter(
    prefix='/recordings',
    tags=['recordings']
)


class RecordingStatusesRequest(BaseModel):
    ids: list[int] = []


@recordings.post('/statuses')
def get_recording_statuses(
        payload: RecordingStatusesRequest
):
    """Пакетные статусы записей: используются списком звонков в calls-web."""
    ids = [int(item) for item in payload.ids if item]
    if not ids:
        return SuccessResponse(data={})
    with write_session() as sess:
        records = sess.exec(
            select(RecordingEntity).where(RecordingEntity.id.in_(ids))
        ).all()
        return SuccessResponse(
            data={str(record.id): recording_status_payload(record) for record in records}
        )


@recordings.get('/{record_id}/status')
def get_recording_status(
        record_id: int
):
    with write_session() as sess:
        record = sess.get(RecordingEntity, record_id)
        if not record:
            return SuccessResponse(success=False, data={"reason": "not_found"})
        return SuccessResponse(data=recording_status_payload(record))


@recordings.get('/{record_id}')
def get_recording(
        record_id: int
):
    with write_session() as sess:
        record = sess.get(RecordingEntity, record_id)
        if not record:
            return SuccessResponse(success=False)
        else:
            return SuccessResponse(data=record)


@recordings.post('')
def add_recording(
        model: RecordingPost
):
    with write_session() as sess:
        existing: RecordingEntity|None = sess.exec(
            select(RecordingEntity).where(RecordingEntity.path == model.path)
        ).first()
        if not existing:
            record = RecordingEntity(
                path=model.path,
                recognize_status=RecordingTaskStatus.NEW.value,
                analysis_status = RecordingTaskStatus.NEW.value,
            )
            sess.add(record)
            return SuccessResponse(
                data=record,
            )
        else:
            if (
                    existing.recognize_status == RecordingTaskStatus.FINISHED.value
                    and existing.analysis_status == RecordingTaskStatus.FINISHED.value
            ):
                existing.recognize_status = RecordingTaskStatus.NEW.value
                existing.analysis_status = RecordingTaskStatus.NEW.value
                sess.add(existing)
                return SuccessResponse(
                    data=existing
                )
        return SuccessResponse(
            success=False
        )


@recordings.post('/{record_id}/retry', response_model=SuccessResponse)
def retry_recording(record_id: int):
    """Ручной повтор распознавания для записи, упавшей с ошибкой."""
    with write_session() as sess:
        result = sess.execute(
            update(RecordingEntity)
            .where(
                RecordingEntity.id == record_id,
                RecordingEntity.recognize_status == RecordingTaskStatus.FAILED.value,
            )
            .values(
                recognize_status=RecordingTaskStatus.NEW.value,
                analysis_status=RecordingTaskStatus.NEW.value,
                recognize_attempts=0,
                recognize_next_attempt_at=None,
                recognize_error=None,
                analysis_priority=0,
                analysis_requested_at=None,
            )
        )
        if (result.rowcount or 0) > 0:
            record = sess.get(RecordingEntity, record_id)
            payload = recording_status_payload(record) if record else {}
            payload["queued"] = True
            payload["reason"] = None
            return SuccessResponse(data=payload)

        record = sess.get(RecordingEntity, record_id)
        if record is None:
            return SuccessResponse(
                success=False,
                data={"queued": False, "reason": "not_found"},
            )
        if record.recognize_status in (
                RecordingTaskStatus.NEW.value,
                RecordingTaskStatus.PENDING.value,
        ):
            reason = "already_pending"
        else:
            reason = "not_failed"
        payload = recording_status_payload(record)
        payload["queued"] = False
        payload["reason"] = reason
        return SuccessResponse(success=False, data=payload)

