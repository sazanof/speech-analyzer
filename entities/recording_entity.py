from datetime import datetime

from sqlmodel import Field

from entities.enums.recording_task_status import RecordingTaskStatus
from entities.mixins.created_updated import TimeStampMixin
from entities.mixins.id_column import IdColumnMixin
from sqlalchemy import JSON, Text


class RecordingEntityBase:
    path: str = Field(
        nullable=False,
        index=True,
        unique=True,
    ),
    recognize_status: int = Field(
        default=RecordingTaskStatus.NEW.value,
        index=True
    )
    analysis_status: int = Field(
        default=RecordingTaskStatus.NEW.value,
        index=True
    )
    duration: float = Field(
        nullable=True
    )
    conversation: list[dict] | None = Field(
        sa_type=JSON,
        default=None,
        nullable=True
    )

    recognize_start: datetime | None = Field(nullable=True)
    recognize_end: datetime | None = Field(nullable=True)
    # Число выполненных попыток ASR, время следующей попытки и последняя ошибка.
    recognize_attempts: int = Field(default=0, nullable=False)
    recognize_next_attempt_at: datetime | None = Field(nullable=True)
    recognize_error: str | None = Field(default=None, nullable=True, sa_type=Text)

    analysis_start: datetime | None = Field(nullable=True)
    analysis_end: datetime | None = Field(nullable=True)

    # Приоритет разбора: 0 — обычная очередь, >0 — ручной переанализ.
    # Задача с приоритетом забирается воркером раньше остальных.
    analysis_priority: int = Field(
        default=0,
        index=True,
        nullable=False
    )
    analysis_requested_at: datetime | None = Field(nullable=True)

    # Хелпер-методы для удобства
    def get_recognize_status_enum(self) -> RecordingTaskStatus:
        return RecordingTaskStatus(self.recognize_status)

    def set_recognize_status_enum(self, status: RecordingTaskStatus):
        self.recognize_status = status.value

    def get_analysis_status_enum(self) -> RecordingTaskStatus:
        return RecordingTaskStatus(self.analysis_status)

    def set_analysis_status_enum(self, status: RecordingTaskStatus):
        self.analysis_status = status.value


class RecordingEntity(
    TimeStampMixin,
    RecordingEntityBase,
    IdColumnMixin,
    table=True
):
    __tablename__ = "recordings"
