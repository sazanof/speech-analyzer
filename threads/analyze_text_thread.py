# services/task_processor.py
import itertools
from threading import Thread, RLock
from queue import PriorityQueue
from typing import Optional, List
from datetime import datetime

import httpx
from sqlalchemy import delete
from sqlmodel import select, col

from classes.logger import Logger
from classes.recording_status import REANALYSIS_PRIORITY
from classes.settings import settings
from classes.worker_logging import worker_log
from database.database import write_session
from entities.conversation_entity import ConversationEntity
from models.recognizer_models import Utterance
from entities.dictionary_entity import DictionaryEntity
from entities.recording_entity import RecordingEntity
from entities.term_entity import TermEntity
from entities.enums.recording_task_status import RecordingTaskStatus
from classes.text_analyzer import TextAnalyzer
from classes.term_normalizer import TermNormalizer


class TaskProcessor:
    def __init__(self, max_workers: int = 4):
        self.max_workers = max_workers
        # PriorityQueue: меньший ключ обрабатывается первым, ручной переанализ
        # получает отрицательный приоритет и обгоняет обычную очередь.
        self.task_queue = PriorityQueue()
        self.task_sequence = itertools.count()
        self.workers = []
        # RLock: fetch_new_tasks вызывается под lock и сам добавляет задачи
        self.lock = RLock()
        self.analyzer = TextAnalyzer()
        self.is_running = True
        self.current_tasks: dict[int, datetime] = {}
        self.queued_tasks: set[int] = set()
        self.processed_count = 0
        self.failed_count = 0
        self.last_error: Optional[str] = None
        self.last_activity: Optional[datetime] = None
        self.started_at: datetime = datetime.now()

        for i in range(max_workers):
            worker = Thread(target=self._worker, daemon=True, name=f"Worker-{i}")
            worker.start()
            self.workers.append(worker)

    def _worker(self):
        while self.is_running:
            task = None
            try:
                _priority, _sequence, task = self.task_queue.get()
                if task is None:
                    break
                with self.lock:
                    self.queued_tasks.discard(task)
                    self.current_tasks[task] = datetime.now()
                self._process_task(task)
            except Exception as e:
                with self.lock:
                    self.failed_count += 1
                    self.last_error = str(e)
                worker_log("analyze", f"Error in worker: {e}", "warn")
            finally:
                if task is not None:
                    with self.lock:
                        self.current_tasks.pop(task, None)
                        self.last_activity = datetime.now()
                    self.task_queue.task_done()

    def _process_task(self, recording_id: int):
        with write_session() as session:
            recording: Optional[RecordingEntity] = None

            try:
                recording = session.get(RecordingEntity, recording_id)
                if not recording:
                    worker_log("analyze", f"Recording {recording_id} not found", "warn")
                    return

                if recording.analysis_status != RecordingTaskStatus.NEW.value:
                    worker_log(
                        "analyze",
                        f"Recording {recording_id} has status {recording.analysis_status}, skipping",
                        "debug",
                    )
                    return

                # Обновляем статус
                recording.analysis_status = RecordingTaskStatus.PENDING.value
                recording.analysis_start = datetime.now()
                session.add(recording)
                session.commit()
                session.refresh(recording)

                # Получаем словари из БД
                dictionaries: List[DictionaryEntity] = session.exec(select(DictionaryEntity)).all()
                dict_data = [{
                    "id": dict.id,
                    "name": dict.name,
                    "color": dict.color,
                    "type": dict.type,
                    "phrases": dict.phrases,
                } for dict in dictionaries]

                # Термины: приводим искажённые слова ASR к канону до разметки
                terms: List[TermEntity] = session.exec(
                    select(TermEntity).where(TermEntity.is_active == True)
                ).all()
                normalizer = TermNormalizer(
                    [{
                        "canonical": term.canonical,
                        "aliases": term.aliases,
                        "auto_match": term.auto_match,
                        "is_active": term.is_active,
                    } for term in terms],
                    morph=self.analyzer.enhanced_analyzer.morph,
                )

                # Анализируем разговор
                if recording.conversation:
                    # Преобразуем conversation в список Utterance
                    utterances: List[Utterance] = []
                    for item in recording.conversation:
                        utterance = Utterance(
                            speaker=item["speaker"],
                            text=item["text"],
                            start_time=item["start_time"],
                            end_time=item["end_time"]
                        )
                        utterances.append(utterance)

                    analysis_results = self.analyzer.analyze_conversation_batch(
                        utterances, dict_data, normalizer
                    )

                    worker_log("analyze", f"Analysis results for recording {recording_id}")
                    for key, res in analysis_results.items():
                        if res.matched_phrases:
                            pass
                            # print(res.model_dump_json(indent=2))
                    conversation_with_highlights = self.analyzer.get_conversation_with_highlights(
                        utterances,
                        dict_data,
                        recording_id=recording.id,
                        normalizer=normalizer,
                    )
                    # Здесь можно сохранить результаты анализа в БД
                    # Например, добавить поле analysis_results в RecordingEntity
                    # recording.analysis_results = analysis_results.model_dump()

                    # TODO Clear all conversation results before
                    session.exec(
                        delete(ConversationEntity).where(col(ConversationEntity.recording_id) == recording.id)
                    )

                    for utterance_with_highlights in conversation_with_highlights:
                        conversation = ConversationEntity(**utterance_with_highlights.model_dump())
                        session.add(conversation)
                        # print(
                        #     f'[{utterance_with_highlights.start_time}] speaker: {utterance_with_highlights.speaker}, text: {utterance_with_highlights.text_with_highlights}')

                # Обновляем статус после завершения
                recording.analysis_status = RecordingTaskStatus.FINISHED.value
                recording.analysis_end = datetime.now()
                recording.analysis_priority = 0
                recording.analysis_requested_at = None
                session.add(recording)
                session.commit()
                with self.lock:
                    self.processed_count += 1

                worker_log("analyze", f"Recording {recording_id} analysis finished")
                self._notify_calls_web(recording_id)

            except Exception as e:
                with self.lock:
                    self.failed_count += 1
                    self.last_error = str(e)
                worker_log("analyze", f"Error processing recording {recording_id}: {e}", "warn")
                # В случае ошибки помечаем запись как FAILED
                if recording:
                    recording.analysis_status = RecordingTaskStatus.FAILED.value
                    recording.analysis_end = datetime.now()
                    session.add(recording)
                    session.commit()

    @staticmethod
    def _notify_calls_web(recording_id: int) -> None:
        """Tell calls-web that conversation/tags are ready (no polling needed)."""
        if not settings.CALLS_WEB_URL:
            return
        url = f"{settings.CALLS_WEB_URL.rstrip('/')}/internal/speech/recording-ready"
        headers = {}
        if settings.CALLS_WEB_TOKEN:
            headers["X-Internal-Token"] = settings.CALLS_WEB_TOKEN
        try:
            with httpx.Client(timeout=settings.CALLS_WEB_TIMEOUT) as client:
                client.post(url, json={"recording_id": recording_id}, headers=headers)
        except Exception as exc:
            Logger.warn(f"Cannot notify calls-web about recording {recording_id}: {exc}")

    def status(self) -> dict:
        with self.lock:
            active = list(self.current_tasks.keys())
        return {
            "available": True,
            "running": self.is_running,
            "queue": self.task_queue.qsize(),
            "queued_tasks": len(self.queued_tasks),
            "active": len(active),
            "active_tasks": active,
            "max_workers": self.max_workers,
            "processed": self.processed_count,
            "failed": self.failed_count,
            "last_error": self.last_error,
            "last_activity": self.last_activity.isoformat() if self.last_activity else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
        }

    def add_task(self, recording_id: int, priority: int = 0) -> bool:
        """Добавляет задачу в очередь, не дублируя уже стоящие в ней.

        priority > 0 — задача с приоритетом (ручной переанализ).
        """
        with self.lock:
            if recording_id in self.queued_tasks or recording_id in self.current_tasks:
                return False
            self.queued_tasks.add(recording_id)
        self.task_queue.put((-priority, next(self.task_sequence), recording_id))
        return True

    def fetch_new_tasks(self):
        with write_session() as session:
            try:
                recordings = session.exec(
                    select(RecordingEntity)
                    .where(RecordingEntity.recognize_status == RecordingTaskStatus.FINISHED.value)
                    .where(RecordingEntity.analysis_status == RecordingTaskStatus.NEW.value)
                    # Ручной переанализ (analysis_priority > 0) идёт вне очереди.
                    .order_by(RecordingEntity.analysis_priority.desc())
                    .order_by(RecordingEntity.created.asc())
                    .limit(self.max_workers * 2)  # Берем в 2 раза больше задач, чем воркеров
                ).all()

                for recording in recordings:
                    self.add_task(
                        recording.id,
                        priority=recording.analysis_priority or 0,
                    )
            except Exception as e:
                Logger.err(f"Error fetching new tasks: {e}")

    def start_fetcher(self, interval: int = 30):
        def fetcher():
            while self.is_running:
                try:
                    with self.lock:
                        if self.task_queue.qsize() < self.max_workers:
                            self.fetch_new_tasks()
                except Exception as e:
                    Logger.err(f"Error in fetcher: {e}")

                import time
                time.sleep(interval)

        fetcher_thread = Thread(target=fetcher, daemon=True, name="TaskFetcher")
        fetcher_thread.start()

    def shutdown(self):
        self.is_running = False
        for _ in range(self.max_workers):
            self.task_queue.put((0, next(self.task_sequence), None))

        for worker in self.workers:
            worker.join()


# Активный процессор регистрируется в main.py. Через этот холдер роуты могут
# поставить задачу в очередь сразу, не дожидаясь опроса БД (до 30 секунд).
_processor: Optional[TaskProcessor] = None


def set_task_processor(processor: Optional[TaskProcessor]) -> None:
    global _processor
    _processor = processor


def enqueue_priority_task(recording_id: int) -> bool:
    """Ставит переанализ в очередь немедленно и с приоритетом.

    False — процессор не запущен (задачу всё равно заберёт фетчер из БД).
    """
    processor = _processor
    if processor is None or not processor.is_running:
        return False
    return processor.add_task(recording_id, priority=REANALYSIS_PRIORITY)
