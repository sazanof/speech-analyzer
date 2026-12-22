from datetime import datetime

from fastapi import APIRouter
from sqlalchemy import update
from sqlmodel import select, asc

from classes.recording_status import (
    REANALYSIS_PRIORITY,
    recording_status_payload,
)
from database.database import write_session
from entities.conversation_entity import ConversationEntity
from entities.enums.recording_task_status import RecordingTaskStatus
from entities.recording_entity import RecordingEntity
from models.conversation_model import ConversationHighlight, ConversationModel, ConversationIdModel
from models.success_response import SuccessResponse
from threads.analyze_text_thread import enqueue_priority_task

conversations = APIRouter(
    prefix='/conversations',
    tags=['conversations']
)


@conversations.put('/{record_id}', response_model=SuccessResponse)
def analyze_conversation_force(
        record_id: int
):
    """Ставит диалог на переанализ с повышенным приоритетом.

    Обновление атомарное: строка меняется только если распознавание уже
    завершено и разбор не выполняется прямо сейчас. Иначе гонка с воркером
    могла бы затереть ручной запрос его результатом.
    """
    requested_at = datetime.now()
    queued = False
    payload: dict = {}

    with write_session() as sess:
        result = sess.execute(
            update(RecordingEntity)
            .where(
                RecordingEntity.id == record_id,
                RecordingEntity.recognize_status == RecordingTaskStatus.FINISHED.value,
                RecordingEntity.analysis_status.in_([
                    RecordingTaskStatus.NEW.value,
                    RecordingTaskStatus.FINISHED.value,
                    RecordingTaskStatus.FAILED.value,
                ]),
            )
            .values(
                analysis_status=RecordingTaskStatus.NEW.value,
                analysis_priority=REANALYSIS_PRIORITY,
                analysis_requested_at=requested_at,
            )
        )
        queued = (result.rowcount or 0) > 0
        if queued:
            recording = sess.get(RecordingEntity, record_id)
            if recording:
                payload = recording_status_payload(recording)
                payload["queued"] = True
                payload["reason"] = None

    if queued:
        # Не ждём очередного опроса БД (30 секунд) — сразу отдаём воркерам.
        enqueue_priority_task(record_id)
        return SuccessResponse(data=payload)

    reason = "not_found"
    with write_session() as sess:
        recording = sess.get(RecordingEntity, record_id)
        if recording is not None:
            if recording.recognize_status != RecordingTaskStatus.FINISHED.value:
                reason = "not_recognized"
            elif recording.analysis_status == RecordingTaskStatus.PENDING.value:
                reason = "already_pending"
            else:
                reason = "unavailable"
            payload = recording_status_payload(recording)
            payload["queued"] = False
            payload["reason"] = reason
            return SuccessResponse(success=False, data=payload)

    return SuccessResponse(
        success=False,
        data={"queued": False, "reason": reason},
    )


@conversations.get('/{record_id}', response_model=SuccessResponse)
def get_recording(
        record_id: int
):
    with write_session() as sess:
        conversations_orm: list[ConversationEntity] = sess.exec(
            select(ConversationEntity)
            .where(ConversationEntity.recording_id == record_id)
            .order_by(asc(ConversationEntity.id))
            .order_by(asc(ConversationEntity.start_time))
        ).all()
        if not conversations_orm:
            return SuccessResponse(success=False)
        else:
            return SuccessResponse(
                data=[
                    ConversationIdModel.model_validate(c.model_dump()) for c in conversations_orm
                ]
            )


@conversations.get('/{record_id}/dictionaries', response_model=SuccessResponse)
def get_conversation_dictionaries(
        record_id: int
):
    with write_session() as sess:
        conversations_orm: list[ConversationEntity] = sess.exec(
            select(ConversationEntity)
            .where(ConversationEntity.recording_id == record_id)
            .order_by(asc(ConversationEntity.id))
            .order_by(asc(ConversationEntity.start_time))
        ).all()
        conversation_dictionaries: list[ConversationHighlight] = []
        if not conversations_orm:
            return SuccessResponse(success=False)
        else:
            _all = [ConversationIdModel.model_validate(c.model_dump()) for c in conversations_orm]
            for conversation in _all:
                if len(conversation.analysis.highlights) > 0:
                    for h in conversation.analysis.highlights:
                        founded = False
                        for d in conversation_dictionaries:
                            if d.dictionary_id == h.dictionary_id:
                                founded = True
                        if not founded:
                           conversation_dictionaries.append(h)
            return SuccessResponse(data=conversation_dictionaries)