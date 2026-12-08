import time

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True, pool_recycle=1800)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_db(timeout: int = 90) -> None:
    deadline = time.time() + timeout
    while True:
        try:
            with engine.connect():
                return
        except OperationalError:
            if time.time() > deadline:
                raise
            time.sleep(2)


def init_db() -> None:
    from . import models  # noqa: F401

    wait_for_db()
    Base.metadata.create_all(engine)


def now_epoch() -> int:
    return int(time.time())
