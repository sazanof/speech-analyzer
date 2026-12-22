import time
from datetime import datetime
from queue import Queue
from threading import Event, Lock
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import or_
from sqlmodel import select, asc, col

from classes.conversation_analyzer import ConversationAnalyzer
from classes.daemon import Daemon
from classes.logger import Logger
from classes.recognition_retry import plan_recognition_retry
from classes.settings import settings
from classes.worker_logging import worker_log
from database.database import write_session
from entities.enums.recording_task_status import RecordingTaskStatus
from entities.recording_entity import RecordingEntity
from models.recording_models import RecordingGet


class RecognizeThread:
    def __init__(self, max_workers: int = 2):
        self.task_queue = Queue()
        self.current_tasks = {}  # Словарь для отслеживания выполняемых задач {task_id: task}
        self.shutdown_event = Event()
        self.watcher_thread: Optional[Daemon] = None
        self.worker_executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="RecognitionWorker"
        )
        self.lock = Lock()
        self.max_workers = max_workers
        self.processed_count = 0
        self.failed_count = 0
        self.last_error: Optional[str] = None
        self.last_activity: Optional[datetime] = None
        self.started_at: Optional[datetime] = None
        self.worker_thread: Optional[Daemon] = None

    def _watch(self):
        """Поток для поиска новых задач и добавления их в очередь"""
        while not self.shutdown_event.is_set():
            try:
                self._fetch_new_tasks()
                time.sleep(10)
            except Exception as e:
                worker_log("recognize", f"Error in watcher thread: {e} {type(e)}", "warn")
                time.sleep(30)

    def _fetch_new_tasks(self):
        """Поиск новых задач в базе данных"""
        # Проверяем, есть ли свободные воркеры
        with self.lock:
            if len(self.current_tasks) >= self.max_workers:
                return  # Не берем новые задачи, если все воркеры заняты

        with write_session() as session:
            with self.lock:
                current_task_ids = list(self.current_tasks.keys())

            # Берем ровно столько задач, сколько свободных воркеров
            free_workers = self.max_workers - len(self.current_tasks)
            if free_workers <= 0:
                return

            now = datetime.now()
            new_tasks = session.exec(
                select(RecordingEntity)
                .where(
                    RecordingEntity.recognize_status == RecordingTaskStatus.NEW.value,
                    or_(
                        RecordingEntity.recognize_next_attempt_at.is_(None),
                        RecordingEntity.recognize_next_attempt_at <= now,
                    ),
                    col(RecordingEntity.id).not_in(current_task_ids) if current_task_ids else True
                )
                .order_by(asc(RecordingEntity.created))
                .limit(free_workers)  # Берем только на свободные воркеры
            ).all()

            for task in new_tasks:
                self._add_task_to_queue(task)

    def _add_task_to_queue(self, db_record: RecordingEntity):
        """Добавляет задачу в очередь"""
        task = RecordingGet.model_validate(db_record.model_dump())
        self.task_queue.put(task)
        worker_log("recognize", f"Added task to queue: {task.id}, path: {task.path}", "debug")

    def _process_task(self, task: RecordingGet):
        """Обработка задачи распознавания"""
        try:
            # Добавляем задачу в список выполняемых
            with self.lock:
                self.current_tasks[task.id] = task

            # Помечаем задачу как PENDING
            with write_session() as session:
                db_record = session.get(RecordingEntity, task.id)
                if not db_record:
                    Logger.err(f"Task not found in DB: {task.id}")
                    return

                if db_record.recognize_status != RecordingTaskStatus.NEW.value:
                    worker_log("recognize", f"Task {task.id} already in progress, skipping", "debug")
                    return

                db_record.recognize_status = RecordingTaskStatus.PENDING.value
                db_record.recognize_start = datetime.now()
                db_record.recognize_attempts = (db_record.recognize_attempts or 0) + 1
                db_record.recognize_next_attempt_at = None
                db_record.recognize_error = None
                # Новый проход ASR делает прежний ручной переанализ неактуальным.
                db_record.analysis_priority = 0
                db_record.analysis_requested_at = None
                session.add(db_record)
                session.commit()

            worker_log("recognize", f"Starting recognition for task: {task.id}")

            # Выполняем распознавание
            analyzer = ConversationAnalyzer()
            try:
                analysis = analyzer.analyze(task.path)
            finally:
                analyzer.cleanup_temp_files()

            with write_session() as session:
                # Обновляем запись после завершения обработки
                db_record = session.get(RecordingEntity, task.id)
                if db_record:
                    db_record.duration = analysis.duration
                    db_record.conversation = [u.model_dump() for u in analysis.utterances]
                    db_record.recognize_end = datetime.now()
                    db_record.recognize_status = RecordingTaskStatus.FINISHED.value
                    db_record.recognize_attempts = 0
                    db_record.recognize_next_attempt_at = None
                    db_record.recognize_error = None
                    db_record.analysis_status = RecordingTaskStatus.NEW.value
                    session.add(db_record)
                    session.commit()

            with self.lock:
                self.processed_count += 1
                self.last_activity = datetime.now()
            worker_log("recognize", f"Task {task.id} recognition finished")

        except Exception as e:
            with self.lock:
                self.failed_count += 1
                self.last_error = str(e)
                self.last_activity = datetime.now()
            worker_log("recognize", f"Error processing task {task.id}: {e}", "warn")
            self._mark_task_failed_or_schedule_retry(task.id, e)
        finally:
            # Удаляем задачу из списка выполняемых
            with self.lock:
                if task.id in self.current_tasks:
                    del self.current_tasks[task.id]

    def _worker_loop(self):
        """Основной цикл обработки задач"""
        while not self.shutdown_event.is_set():
            try:
                if not self.task_queue.empty():
                    task = self.task_queue.get(timeout=2)
                    if task:
                        # Запускаем обработку в отдельном потоке
                        self.worker_executor.submit(self._process_task, task)
                else:
                    time.sleep(1)  # Короткая пауза если очередь пуста
            except Exception as e:
                Logger.err(f"Error in worker loop: {str(e)}")
                time.sleep(5)

    def _mark_task_failed_or_schedule_retry(self, task_id: int, error: BaseException):
        """Помечает задачу FAILED или планирует повтор при временной ошибке."""
        attempts = 0
        retry_at = None
        with write_session() as session:
            db_record = session.get(RecordingEntity, task_id)
            if not db_record:
                worker_log("recognize", f"Task {task_id} not found for failure update", "warn")
                return
            attempts = db_record.recognize_attempts or 0
            retry_at = plan_recognition_retry(attempts, error)
            db_record.recognize_end = datetime.now()
            db_record.recognize_error = str(error)
            if retry_at is not None:
                db_record.recognize_status = RecordingTaskStatus.NEW.value
                db_record.recognize_next_attempt_at = retry_at
            else:
                db_record.recognize_status = RecordingTaskStatus.FAILED.value
                db_record.recognize_next_attempt_at = None
            session.add(db_record)
            session.commit()

        if retry_at is not None:
            worker_log(
                "recognize",
                f"Task {task_id} attempt {attempts}/{settings.RECOGNIZE_MAX_ATTEMPTS} "
                f"failed, next attempt at {retry_at.isoformat(timespec='seconds')}",
                "warn",
            )
        else:
            worker_log(
                "recognize",
                f"Task {task_id} marked as failed after {attempts} attempt(s)",
                "warn",
            )

    def start(self):
        """Запуск потоков"""
        self.started_at = datetime.now()
        self.watcher_thread = Daemon(self._watch)
        self.worker_thread = Daemon(self._worker_loop)
        worker_log("recognize", f"Recognition threads started with {self.max_workers} workers")

    def stop(self):
        """Остановка потоков"""
        self.shutdown_event.set()

        # Останавливаем executor
        self.worker_executor.shutdown(wait=False, cancel_futures=True)

        if self.watcher_thread:
            self.watcher_thread.thread.join(timeout=5)
        if self.worker_thread:
            self.worker_thread.thread.join(timeout=5)

        worker_log("recognize", "Recognition threads stopped")

    def is_processing(self) -> bool:
        """Проверка, выполняется ли обработка задачи"""
        with self.lock:
            return len(self.current_tasks) > 0

    def get_active_tasks_count(self) -> int:
        """Возвращает количество активных задач"""
        with self.lock:
            return len(self.current_tasks)

    def get_queue_size(self) -> int:
        """Возвращает размер очереди задач"""
        return self.task_queue.qsize()

    def status(self) -> dict:
        with self.lock:
            active = list(self.current_tasks.keys())
        watcher = self.watcher_thread.thread if self.watcher_thread else None
        return {
            "available": True,
            "running": bool(watcher and watcher.is_alive() and not self.shutdown_event.is_set()),
            "queue": self.task_queue.qsize(),
            "active": len(active),
            "active_tasks": active,
            "max_workers": self.max_workers,
            "processed": self.processed_count,
            "failed": self.failed_count,
            "last_error": self.last_error,
            "last_activity": self.last_activity.isoformat() if self.last_activity else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
        }


# Создаем экземпляр с 4 рабочими потоками
recognize_thread = RecognizeThread(max_workers=4)