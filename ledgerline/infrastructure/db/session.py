"""Standalone SQLAlchemy session helpers for non-Flask contexts.

Inside an HTTP request the app uses Flask-SQLAlchemy's ``db.session``. Workers,
CLI jobs, and the LLM read-only connection sometimes need a session *outside*
an app context — those use these helpers.
"""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

_engines: dict[str, Engine] = {}


def get_engine(url: str, *, readonly: bool = False) -> Engine:
    key = f"{url}|ro={readonly}"
    if key not in _engines:
        _engines[key] = create_engine(
            url,
            pool_pre_ping=True,
            future=True,
            execution_options={"postgresql_readonly": True} if readonly else {},
        )
    return _engines[key]


def session_factory(url: str) -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(url), expire_on_commit=False, future=True)


def new_session(url: str) -> Session:
    return session_factory(url)()
