"""Database engine, session factory and request-scoped session dependency."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def build_session_factory(database_url: str) -> sessionmaker[Session]:
    """Create the engine, ensure the schema exists and return a session factory."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args)
    from app import models  # noqa: F401 - register models with the metadata

    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency yielding a session bound to the application's factory."""
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()
