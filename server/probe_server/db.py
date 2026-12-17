"""Storage: spans, datasets, experiments, and eval results.

SQLite for local dev, Postgres in Docker/production.
"""

from __future__ import annotations

import os

from sqlalchemy import JSON, BigInteger, Float, ForeignKey, Index, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL_RAW = os.getenv("DATABASE_URL", "sqlite:///./probe.db")


def normalize_database_url(url: str) -> str:
    """Ensure Postgres URLs from Render/Neon/Heroku use the psycopg v3 SQLAlchemy driver."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


DATABASE_URL = normalize_database_url(DATABASE_URL_RAW)
_is_sqlite = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30} if _is_sqlite else {},
    pool_pre_ping=not _is_sqlite,
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class SpanRow(Base):
    __tablename__ = "spans"

    span_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    parent_id: Mapped[str | None] = mapped_column(String(32))
    project: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(512))
    kind: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))
    error: Mapped[str | None] = mapped_column(Text)
    start_ms: Mapped[int] = mapped_column(BigInteger)
    end_ms: Mapped[int] = mapped_column(BigInteger)
    input: Mapped[object | None] = mapped_column(JSON)
    output: Mapped[object | None] = mapped_column(JSON)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (Index("ix_spans_project_start", "project", "start_ms"),)


class DatasetRow(Base):
    __tablename__ = "datasets"

    dataset_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    project: Mapped[str] = mapped_column(String(128), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    created_ms: Mapped[int] = mapped_column(BigInteger)


class DatasetItemRow(Base):
    __tablename__ = "dataset_items"

    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("datasets.dataset_id", ondelete="CASCADE"),
        index=True,
    )
    external_id: Mapped[str | None] = mapped_column(String(128))
    input: Mapped[object | None] = mapped_column(JSON)
    expected: Mapped[object | None] = mapped_column(JSON)
    item_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_ms: Mapped[int] = mapped_column(BigInteger)


class ExperimentRow(Base):
    __tablename__ = "experiments"

    experiment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("datasets.dataset_id", ondelete="CASCADE"),
        index=True,
    )
    project: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    experiment_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_ms: Mapped[int] = mapped_column(BigInteger)


class ExperimentResultRow(Base):
    __tablename__ = "experiment_results"

    result_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("experiments.experiment_id", ondelete="CASCADE"),
        index=True,
    )
    item_id: Mapped[str] = mapped_column(String(64), index=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), index=True)
    output: Mapped[object | None] = mapped_column(JSON)
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    latency_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    error: Mapped[str | None] = mapped_column(Text)
    created_ms: Mapped[int] = mapped_column(BigInteger)


def create_schema() -> None:
    if _is_sqlite:
        Base.metadata.create_all(engine)
        return
    # Serialize concurrent serverless cold-start DDL across PgBouncer poolers.
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(84729104)"))
        Base.metadata.create_all(bind=conn)
