from collections.abc import Iterator

from sqlalchemy.orm import Session


def get_db() -> Iterator[Session]:
    # Load database settings only when a database-backed endpoint needs a session.
    from app.core.database import SessionLocal

    with SessionLocal() as session:
        yield session
