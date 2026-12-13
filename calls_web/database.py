from contextlib import contextmanager

from sqlmodel import Session, SQLModel, create_engine

from calls_web.settings import settings

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)


def create_db_and_tables() -> None:
    from calls_web.models import CALLS_TABLES

    # Only calls-web tables, even when the merged app has speech models in the same metadata.
    SQLModel.metadata.create_all(engine, tables=CALLS_TABLES)


def get_session():
    with Session(engine) as session:
        yield session


@contextmanager
def session_scope():
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
