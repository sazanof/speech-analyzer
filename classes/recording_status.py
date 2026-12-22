# classes/recording_status.py
"""Единый источник статусов записи для UI.

Ключи статусов не переводятся на бэкенде: фронтенд подставляет подпись
из `ru.json`, поэтому здесь только машиночитаемые значения.
"""
from classes.settings import settings
from entities.enums.recording_task_status import RecordingTaskStatus

# Приоритет разбора: обычная очередь — 0, ручной переанализ — выше.
REANALYSIS_PRIORITY = 10


def derive_speech_status(
        recognize_status: int,
        analysis_status: int,
        analysis_priority: int = 0
) -> str:
    """Возвращает короткий статус пайплайна для UI."""
    if (
            recognize_status == RecordingTaskStatus.FAILED.value
            or analysis_status == RecordingTaskStatus.FAILED.value
    ):
        return "failed"

    if recognize_status == RecordingTaskStatus.NEW.value:
        return "new"

    if recognize_status == RecordingTaskStatus.PENDING.value:
        return "recognizing"

    # Распознавание завершено
    is_reanalysis = (analysis_priority or 0) > 0

    if analysis_status == RecordingTaskStatus.NEW.value:
        return "reanalyze_pending" if is_reanalysis else "transcribed"

    if analysis_status == RecordingTaskStatus.PENDING.value:
        return "reanalyzing" if is_reanalysis else "analyzing"

    if analysis_status == RecordingTaskStatus.FINISHED.value:
        return "ready"

    return "unknown"


def recording_status_payload(recording) -> dict:
    """Сериализует статус записи для API и фронтенда."""
    requested_at = getattr(recording, "analysis_requested_at", None)
    priority = getattr(recording, "analysis_priority", 0) or 0
    next_attempt_at = getattr(recording, "recognize_next_attempt_at", None)
    status = derive_speech_status(
        recording.recognize_status,
        recording.analysis_status,
        priority,
    )
    return {
        "recording_id": recording.id,
        "status": status,
        "recognize_status": recording.recognize_status,
        "analysis_status": recording.analysis_status,
        "priority": priority,
        "reanalysis": priority > 0,
        "requested_at": requested_at.isoformat() if requested_at else None,
        "attempts": int(getattr(recording, "recognize_attempts", 0) or 0),
        "max_attempts": settings.RECOGNIZE_MAX_ATTEMPTS,
        "next_attempt_at": next_attempt_at.isoformat() if next_attempt_at else None,
        "error": getattr(recording, "recognize_error", None),
    }
