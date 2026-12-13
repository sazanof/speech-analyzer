from sqlmodel import create_engine, SQLModel, Session
from contextlib import contextmanager, AbstractContextManager
from classes.logger import Logger

from classes.settings import settings
from database.migrations import MigrationManager

# IMPORT MODELS #



class DatabaseManager:
    def __init__(self):
        self.engine = create_engine(
            str(settings.database_url),
            pool_pre_ping=True,
            pool_recycle=1800,
        )

        # Создаем таблицы только в dev/test режиме
        if MigrationManager.is_development():
            # self._create_tables()
            pass

    def _create_tables(self):
        """Создание таблиц (только для dev/test)"""
        try:
            SQLModel.metadata.create_all(self.engine)
            Logger.info("⏭️ Таблицы созданы (режим разработки)")
        except Exception as e:
            Logger.err(f"⏭️ Ошибка при создании таблиц: {e}")
            raise

    @contextmanager
    def write_session(self, expire_on_commit: bool = False) -> AbstractContextManager[Session]:
        # Раньше здесь был цикл "ретраев", который не переисполнял тело with:
        # при OperationalError исключение проглатывалось, а изменения терялись.
        # Честный ретрай требует повторного выполнения операции на уровне вызывающего кода.
        session = Session(self.engine, expire_on_commit=expire_on_commit)
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


db_manager = DatabaseManager()
write_session = db_manager.write_session
