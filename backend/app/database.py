import time

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import settings
from .models import Base

_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(tentativas: int = 30, espera: float = 2.0) -> None:
    """Cria as tabelas. Tenta várias vezes porque o MySQL pode demorar a subir."""
    for i in range(tentativas):
        try:
            Base.metadata.create_all(engine)
            return
        except Exception:  # noqa: BLE001
            if i == tentativas - 1:
                raise
            time.sleep(espera)
